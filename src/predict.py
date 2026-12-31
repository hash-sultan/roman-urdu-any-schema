"""Runs one system on a set of messages and saves exactly what it said.

    python src/predict.py small --gold data/dev.jsonl --folder results/stage3

Each reply is saved as soon as it's written. If the run stops, the same command
carries on from there. Nothing is marked here: score.py does that.
"""

import argparse
import hashlib
import json
import re
import subprocess
import sys
import time
from collections.abc import Callable
from dataclasses import dataclass
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path

from cards import ROOT
from prompt import build_messages, load_examples, prompt_id
from schema import QUESTION_LETTERS, answer_json_schema, find_schema
from score import read_rows


@dataclass(frozen=True)
class System:
    """One of the systems we compare."""

    repo: str       # where the model file is on Hugging Face
    file: str
    revision: str   # an exact version, so nobody can swap the file later
    examples: bool  # does the prompt include the worked examples?


_SMALL = ("Qwen/Qwen3-1.7B-GGUF", "Qwen3-1.7B-Q8_0.gguf", "90862c4b9d2787eaed51d12237eafdfe7c5f6077")
_LARGE = ("unsloth/Qwen3.5-27B-GGUF", "Qwen3.5-27B-Q4_K_M.gguf", "3221f178a6b842d04f1fb42f1c413534adcc0a6a")

SYSTEMS = {
    "small": System(*_SMALL, examples=False),
    "small_examples": System(*_SMALL, examples=True),
    "large_examples": System(*_LARGE, examples=True),
}

PROMPT_AND_REPLY_TOKENS = 4096
REPLY_TOKENS = 600
WARM_UP = "salam"  # the first message is always slower, so we don't time it


# ---------- Running a model ----------

class Model:
    """A model file, loaded and ready. This is the only code that uses llama.cpp."""

    def __init__(self, system: System, need_gpu: bool):
        import jinja2.sandbox
        import llama_cpp
        from huggingface_hub import hf_hub_download

        if need_gpu and not llama_cpp.llama_supports_gpu_offload():
            raise ValueError("llama-cpp-python was built without graphics card support")
        path = hf_hub_download(system.repo, system.file, revision=system.revision)
        used_before = sum(card["used_mb"] for card in graphics_cards())
        self._tool = llama_cpp
        self._llama = llama_cpp.Llama(
            path, n_gpu_layers=-1, n_ctx=PROMPT_AND_REPLY_TOKENS, seed=0, verbose=False)
        cards = graphics_cards() if llama_cpp.llama_supports_gpu_offload() else []
        self.memory_mb = sum(card["used_mb"] for card in cards) - used_before if cards else None
        if need_gpu:
            check_on_cards(self.memory_mb, Path(path).stat().st_size)

        # Every chat model has its own way of marking who is speaking. The model
        # file includes a template for it.
        environment = jinja2.sandbox.ImmutableSandboxedEnvironment(trim_blocks=True, lstrip_blocks=True)
        self._template = environment.from_string(self._llama.metadata["tokenizer.chat_template"])

    def reply(self, turns: list[dict], shape: dict) -> str:
        """The model's reply, forced to fit the shape. The same input gives the same reply."""
        prompt = self._template.render(
            messages=turns, add_generation_prompt=True, enable_thinking=False)
        tokens = self._llama.tokenize(prompt.encode("utf-8"), add_bos=False, special=True)
        self._llama.reset()  # nothing carries over from the message before
        result = self._llama.create_completion(
            tokens, max_tokens=REPLY_TOKENS, temperature=0,
            grammar=self._tool.LlamaGrammar.from_json_schema(json.dumps(shape), verbose=False))
        return result["choices"][0]["text"]


def graphics_cards() -> list[dict]:
    """The NVIDIA cards in this computer, and how much of their memory is in use."""
    command = ["nvidia-smi", "--query-gpu=name,memory.used", "--format=csv,noheader,nounits"]
    try:
        lines = subprocess.run(command, capture_output=True, text=True, check=True).stdout.splitlines()
    except (OSError, subprocess.CalledProcessError):
        return []
    parts = [line.rsplit(",", 1) for line in lines if line.strip()]
    return [{"name": name.strip(), "used_mb": int(used)} for name, used in parts]


def cards_in_use() -> list[str]:
    """The cards our models run on. Empty means the processor does the work.

    Having a card isn't enough: the usual install of llama.cpp can't use it.
    """
    try:
        import llama_cpp
    except ImportError:
        return []
    if not llama_cpp.llama_supports_gpu_offload():
        return []
    return [card["name"] for card in graphics_cards()] or ["unknown graphics card"]


def check_on_cards(used_mb: int, file_bytes: int) -> None:
    """Stop if the model isn't really on the cards. Its speed would mean nothing."""
    if used_mb < 0.8 * file_bytes / 1_000_000:
        raise ValueError(f"the cards use only {used_mb} MB for a {file_bytes / 1_000_000:.0f} MB "
                         "model, so part of it is running on the processor")


# ---------- Saving a run ----------

def run(
    load: Callable[[], Model], name: str, gold: Path, folder: Path, schemas: Path, root: Path
) -> None:
    """Get a reply to every message. Loads the model only if there is work left."""
    system = SYSTEMS[name]
    rows = read_rows(gold, needs={"schema": str, "message": str})
    _refuse_final_tests(gold, rows)
    examples = load_examples(root / "data" / "examples.jsonl", root / "schemas") if system.examples else []
    forms = {row["schema"]: find_schema(schemas, row["schema"]) for row in rows.values()}

    settings = {
        "system": name,
        "repo": system.repo,
        "file": system.file,
        "revision": system.revision,
        "tool": _tool_version(),
        "instructions": prompt_id([], root / "schemas"),
        "prompt": prompt_id(examples, root / "schemas"),
        "messages": messages_id(gold, schemas),
        "limits": [PROMPT_AND_REPLY_TOKENS, REPLY_TOKENS, QUESTION_LETTERS],
        "cards": cards_in_use(),
    }
    notes_file, outputs = folder / f"{name}.run.json", folder / f"{name}.jsonl"
    done = _finished_ids(outputs)
    commits = _check_same_settings(notes_file, settings) if done else []
    left = [id for id in rows if id not in done]
    if not left:
        print(f"{name}: all {len(rows)} replies are already saved")
        return

    def ask(form: dict, message: str) -> str:
        return model.reply(build_messages(form, message, examples, root / "schemas"), answer_json_schema(form))

    model = load()
    ask(forms[rows[left[0]]["schema"]], WARM_UP)
    folder.mkdir(parents=True, exist_ok=True)
    if _commit(root) not in commits:
        commits.append(_commit(root))
    notes = {**settings, "memory_mb": model.memory_mb, "commits": commits}
    notes_file.write_text(json.dumps(notes, indent=2) + "\n", encoding="utf-8")
    with outputs.open("a", encoding="utf-8", newline="\n") as file:
        for number, id in enumerate(left, start=len(done) + 1):
            started = time.perf_counter()
            output = ask(forms[rows[id]["schema"]], rows[id]["message"])
            seconds = round(time.perf_counter() - started, 3)
            file.write(json.dumps({"id": id, "output": output, "seconds": seconds}, ensure_ascii=False) + "\n")
            file.flush()
            print(f"{name}: {number} of {len(rows)}, {seconds:.1f} seconds", flush=True)


def _refuse_final_tests(gold: Path, rows: dict) -> None:
    if gold.name.startswith("test_") or any(re.fullmatch(r"[abc]-\d{3}", id) for id in rows):
        raise ValueError(f"{gold}: Tests A, B and C are run once, in stage 6")


def _finished_ids(outputs: Path) -> set[str]:
    """Which replies are saved already? A half-written last line is removed."""
    if not outputs.exists():
        return set()
    text = outputs.read_text(encoding="utf-8")
    whole = text[: text.rfind("\n") + 1]
    if whole != text:
        outputs.write_text(whole, encoding="utf-8", newline="\n")
    return set(read_rows(outputs, needs={"output": str}))


def _check_same_settings(notes_file: Path, settings: dict) -> list[str]:
    """Refuse to mix two kinds of run. Returns the code versions used so far."""
    notes = json.loads(notes_file.read_text(encoding="utf-8"))
    changed = [key for key, value in settings.items() if notes.get(key) != value]
    if changed:
        raise ValueError(f"{notes_file.parent} has replies made with different settings "
                         f"({', '.join(changed)}). Move them to another folder first")
    return notes["commits"]


def messages_id(gold: Path, schemas: Path) -> str:
    """A short code that changes if any message or field list changes.

    Labels aren't included, so correcting one doesn't mean running a model again.
    """
    rows = read_rows(gold, needs={"schema": str, "message": str})
    asked = [[id, row["message"], find_schema(schemas, row["schema"])] for id, row in rows.items()]
    return hashlib.sha256(json.dumps(asked).encode()).hexdigest()[:12]


def _tool_version() -> str:
    try:
        return "llama-cpp-python " + version("llama-cpp-python")
    except PackageNotFoundError:
        return "not installed"


def _commit(root: Path) -> str:
    """The version of our code, marked if some files had unsaved changes."""
    def git(*command: str) -> str:
        return subprocess.run(["git", *command], cwd=root, capture_output=True, text=True).stdout.strip()

    try:
        changed = git("status", "--porcelain", "--untracked-files=no")
        return (git("rev-parse", "HEAD") or "unknown") + (" with changes" if changed else "")
    except OSError:
        return "unknown"


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Run one system and save its replies.")
    parser.add_argument("system", choices=SYSTEMS)
    parser.add_argument("--gold", type=Path, required=True, help="the messages (.jsonl)")
    parser.add_argument("--folder", type=Path, required=True, help="where to save the replies")
    parser.add_argument("--schemas", type=Path, default=ROOT / "schemas", help="folder of field lists")
    parser.add_argument("--need-gpu", action="store_true", help="stop if the model isn't on a graphics card")
    args = parser.parse_args(argv)
    try:
        if args.need_gpu and not graphics_cards():
            raise ValueError("no graphics card found. On Kaggle, choose GPU T4 x2")
        run(lambda: Model(SYSTEMS[args.system], args.need_gpu),
            args.system, args.gold, args.folder, args.schemas, ROOT)
    except (ValueError, OSError) as error:
        sys.exit(f"Stopped. {error}")


if __name__ == "__main__":
    main()
