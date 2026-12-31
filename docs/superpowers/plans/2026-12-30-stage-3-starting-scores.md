# Stage 3: Starting Scores Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Measure how well untrained models already do, so we know later whether our training helped.

**Architecture:** One prompt describes the task. One program sends it to a model with each development message, forces the reply into valid JSON and saves it. The stage 1 scorer marks the replies. A short Kaggle notebook runs these programs on free graphics cards (GPUs).

**Tech Stack:** Python 3.11 or newer, the code from stages 1 and 2, and `llama-cpp-python==0.3.37` for running models. pytest never needs a model.

**Spec:** [DESIGN.md](../../../DESIGN.md), mainly sections 5, 8, 9, 10 and 12.

## Global Constraints

- Only the development set is used. Tests A, B and C aren't run until stage 6.
- Clinic, courier and salon never appear in a prompt or an example.
- "All five use forced-valid JSON, so the comparison is about understanding and not formatting."
- The large model gets "the same examples" as the small one.
- "Don't send contributed messages to free AI services that may use them for training." The models run inside our own notebook, so no message goes to an AI service.
- No training happens in this stage.

## Review Focus

1. The graphics card isn't used and the model silently runs on the processor. It must stop, not report false speeds. (Task 3)
2. Kaggle stops halfway. Running again must carry on, not start over or mix two different prompts. (Task 3)
3. Someone runs a model on Test B by mistake. It must refuse. (Task 3)
4. A reply is cut off or empty. It must count as wrong, not crash the scoring. (Task 3)
5. Two systems are compared after using different prompts or messages. The report must refuse. (Task 4)

---

## What we measure

| System | Model | Examples in the prompt? | What it tells us |
|---|---|---|---|
| `small` | Qwen3-1.7B | No | The starting point |
| `small_examples` | Qwen3-1.7B | Yes, four | How far prompting alone gets us |
| `large_examples` | Qwen3.5-27B | The same four | The target to approach |

These are three of the five systems in DESIGN.md. The other two are our trained models.

## What I checked first

| Question | Answer (30 December 2026) |
|---|---|
| Are the models free to use and publish? | Yes. Both are listed as Apache 2.0 |
| Does the official 4-bit large model fit on Kaggle? | **No, not safely.** It is 30.3 GB, and two T4 cards have 32 GB in total. A different 4-bit version is 16.7 GB |
| What does Kaggle give for free? | [Its documentation](https://www.kaggle.com/docs/notebooks.md) lists two T4 cards, 29 GB of memory and 12-hour sessions. The [GPU page](https://www.kaggle.com/docs/efficient-gpu-usage.md) says 30 GPU hours a week, "or sometimes higher" |
| Can we force our exact answer format? | Yes. I ran the small model on the four hand-made messages from stage 1. Every reply had the right shape |
| Does it need a graphics card? | Not the small model. It took 7 to 14 seconds a message on an ordinary processor. The large one does |

**Not checked yet:** the large model on real Kaggle cards. I can't reach Kaggle from here, so that is the first thing you run (step 1 of "What you do").

## Decisions to approve

| # | Question | My default | Why |
|---|---|---|---|
| 1 | Which tool runs the models? | llama.cpp for all five systems, instead of Transformers | It fits the large model on free cards, forces JSON by itself, and also runs on a laptop, which the demo needs. Transformers is still used for training. **Cost:** trained models need one conversion step before testing |
| 2 | Which versions? | Small: the official 8-bit file (1.8 GB). Large: the 4-bit file by Unsloth (16.7 GB) | The official 4-bit file doesn't fit. Our trained models will also use 8-bit, so before and after are compared fairly |
| 3 | What order is the reply in? | Fields first, then `missing`, `status` and `question` | A model writes from left to right. It should fill in the form before saying whether the form is complete. The order doesn't affect scoring |
| 4 | Can the model think aloud first, or vary its answers? | No to both | The same message always gives the same answer, so results can be repeated. **Limit to admit:** the large model might score higher with thinking on |
| 5 | Which examples go in the prompt? | Four from training types, shown in Task 2 | Home services would leak the development answers, and the final types are off limits |
| 6 | How many prompts may we try? | Three at most, every try logged. Keep the one with the best average over `small_examples` and `large_examples` | Unlimited tries would fit the prompt to 60 messages by luck. Using both models stops us favouring ours. All five systems then use the same prompt |
| 7 | How strictly do we use the decision rules in DESIGN.md? | As warnings, not proof | With 60 messages, a score of 70% could really be anywhere from 57% to 80%. A 5-point gap is smaller than that |

**A newer large model exists:** Qwen3.8-27B came out in August 2026. I'd keep Qwen3.5-27B, as DESIGN.md says. The large model is only a reference point, and changing it later is one line plus a new run.

## What you need before the real run

Only packs 1 to 3, the 60 development messages. You're allowed to write these yourself, so you don't have to wait for all your helpers. Packs 4 to 18 can be collected at the same time, but they must be **locked before stage 4**, because that's when training starts.

The development messages go on GitHub in this stage. After that they can't be fully taken back, so check that each writer has agreed.

---

### Task 1: Build the development set on its own

**In simple terms:** today, `build` needs almost every pack. This stage needs only three.

**Files:**
- Modify: `src/testset.py`, `tests/test_testset.py`, `README.md`

**Interfaces:**
- Produces: `build_dev(root: Path) -> int`, which checks packs 1 to 3, writes `data/dev.jsonl` and returns the number of messages. Command: `python src/testset.py dev`

**Why:** the rows are checked by the same code as `build`, so the development set can't follow looser rules than the final tests.

- [ ] **Step 1: Write the failing tests** in `tests/test_testset.py`, using the existing `project` helper.

```python
def test_the_development_set_can_be_built_alone(tmp_path):
    folder = project(tmp_path, packs=[1, 2, 3], compared=False)
    assert build_dev(folder) == 60
    assert count_rows(folder / "data" / "dev.jsonl") == 60
    assert not (folder / "data" / "test_b.jsonl").exists()

def test_the_development_set_needs_all_its_packs(tmp_path):
    with pytest.raises(ValueError, match="pack 3"):
        build_dev(project(tmp_path, packs=[1, 2], compared=False))

def test_dev_and_build_write_the_same_rows(tmp_path):
    folder = project(tmp_path)
    build_dev(folder)
    alone = (folder / "data" / "dev.jsonl").read_bytes()
    build(folder)
    assert (folder / "data" / "dev.jsonl").read_bytes() == alone
```

- [ ] **Step 2: Run** `pytest tests/test_testset.py -q`. Expected: fails, `build_dev` doesn't exist.
- [ ] **Step 3: Write `build_dev`.** Move the shared part of `build` (reading packs, and refusing repeats and writers with more than 3 packs) into one helper that both use. Unlike `build`, `build_dev` still works after locking, because the development set isn't locked.
- [ ] **Step 4: Run** `pytest -q`. Expected: all pass, one skipped.
- [ ] **Step 5: Commit** with message `Build the development set on its own`.

---

### Task 2: The prompt and its examples

**In simple terms:** write the instructions once, so every model gets exactly the same ones.

**Files:**
- Create: `src/prompt.py`, `data/examples.jsonl`, `tests/test_prompt.py`
- Modify: `src/schema.py` (order of the reply), `tests/test_schema.py`

**Interfaces:**
- Consumes: `find_schema`, `label_problems`, `has_real_number`, `business_of`
- Produces:
  - `INSTRUCTIONS: str`
  - `load_examples(path: Path, schemas: Path) -> list[dict]`: rows in the stage 1 format, each with one accepted answer. Raises `ValueError`
  - `build_messages(schema: dict, message: str, examples: list[dict], schemas: Path) -> list[dict]`: chat turns, `[{"role", "content"}, ...]`
  - `prompt_id(examples: list[dict]) -> str`: a short code that changes if any instruction or example changes

**The instructions** (version 1, tested on the four hand-made messages):

```text
You fill in a form from one customer message. The message is in Roman Urdu mixed with English. The form is different every time, so read its fields carefully.

How to fill each field:
- text: copy the shortest part of the message that fully says it. Don't translate it or correct the spelling.
- number: write digits. "dhai sau" is 250 and "15 hazar" is 15000.
- choice: pick the option that fits. Use null if none fits, or if more than one could.
- list: one entry for each thing.
- If the message doesn't give a value, use null. Never guess.
- If the customer changes their mind, use the final version.

Then finish the reply:
- missing: the required fields that are null. Never include optional fields.
- status: "not_a_request" if the message isn't asking for what the form is for, and then every field is null. Otherwise "needs_info" if anything is in missing, or "complete" if nothing is.
- question: one short question in Roman Urdu asking for what is missing, or null.
```

Each user turn is `Form:`, the field list as JSON, a blank line, `Message:` and the message.

**The four examples.** Please check that the Roman Urdu sounds natural.

| Field list | Message | What it shows |
|---|---|---|
| `food_order_1` | Bhai 2 anda shami burger aur ek lassi bhej dein, Flat 6 Sunehri Heights, 0300 0000555, cash dunga | A complete order with a list |
| `repair_1` | mere Tecno ka mic kaam nahi kar raha, 3 hazar tak theek ho jaye ga? | `phone` is missing, so ask. `handover` is optional, so don't |
| `tailoring_1` | ek kurta silwana hai jumme tak. nahi balke do kurte, aur itwar tak de dein. naam Sumbul | A changed mind: 2, "kurte", "itwar" |
| `ledger_1` | salam, yeh app kis ne banayi hai? | Not a request |

**Why these choices**
- **Only the field list describes the business.** We don't tell the model "this is a plumber", because reading an unfamiliar form is the skill we're testing.
- **The examples pass our own label checks.** A wrong example would teach every model the same mistake.

- [ ] **Step 1: Write the failing tests**

```python
EXAMPLES = load_examples(ROOT / "data" / "examples.jsonl", ROOT / "schemas")

def test_the_reply_is_written_in_a_useful_order():
    assert list(answer_json_schema(REPAIR)["properties"]) == ["data", "missing", "status", "question"]

def test_examples_use_training_types_only():
    training = {path.stem for path in (ROOT / "schemas" / "train").glob("*.json")}
    assert len(EXAMPLES) == 4
    assert {row["schema"] for row in EXAMPLES} <= training

def test_no_example_repeats_a_card():
    ...  # no example phone number appears in any card's situation

def test_the_prompt_never_mentions_a_final_test_type():
    text = json.dumps(build_messages(REPAIR, "salam", EXAMPLES, ROOT / "schemas")).lower()
    assert not [word for word in ("clinic", "courier", "salon", "doctor", "parcel") if word in text]

def test_the_message_comes_last_and_examples_are_optional():
    with_examples = build_messages(REPAIR, "salam bhai", EXAMPLES, ROOT / "schemas")
    without = build_messages(REPAIR, "salam bhai", [], ROOT / "schemas")
    assert [turn["role"] for turn in without] == ["system", "user"]
    assert len(with_examples) == 2 + 2 * len(EXAMPLES)
    assert with_examples[-1] == without[-1] and with_examples[-1]["content"].endswith("salam bhai")

def test_the_prompt_id_notices_any_change():
    changed = copy.deepcopy(EXAMPLES)
    changed[0]["message"] += "!"
    assert len({prompt_id(EXAMPLES), prompt_id([]), prompt_id(changed)}) == 3

def test_a_wrong_example_is_refused(tmp_path):
    ...  # an example whose device isn't in its message raises ValueError naming the example's id
```

- [ ] **Step 2: Run** `pytest tests/test_prompt.py -q`. Expected: fails, `prompt` doesn't exist.
- [ ] **Step 3: Write `src/prompt.py`** and `data/examples.jsonl`, and change the order in `answer_json_schema`. Each example's reply is written in that same order.
- [ ] **Step 4: Run** `pytest -q`. Expected: all pass, one skipped.
- [ ] **Step 5: Commit** with message `Add the prompt and its examples`.

---

### Task 3: Run a model

**In simple terms:** send each message to a model and save exactly what it said, with enough notes to repeat the run.

**Files:**
- Create: `src/predict.py`, `tests/test_predict.py`, `requirements-model.txt` (`llama-cpp-python==0.3.37`, `huggingface-hub`, both with exact versions)

**Interfaces:**
- Consumes: `build_messages`, `load_examples`, `prompt_id`, `answer_json_schema`, `find_schema`
- Produces:
  - `SYSTEMS: dict[str, System]`, where `System` has `repo`, `file`, `revision` and `examples: bool`
  - `Model(system)` with `reply(messages: list[dict], shape: dict) -> str`. The only code that touches llama.cpp
  - `run(model, system_name: str, gold: Path, folder: Path, root: Path) -> None`
  - Command: `python src/predict.py small --gold data/dev.jsonl --folder results/stage3 --need-gpu`
- Files written:
  - `results/stage3/small.jsonl`: `{"id", "output", "seconds"}` per line. The stage 1 scorer reads this as it is
  - `results/stage3/small.run.json`: model file and revision, tool version, `prompt_id`, fingerprint of the messages, card names, memory used and Git commit

| System | Repository | File | Revision |
|---|---|---|---|
| `small`, `small_examples` | `Qwen/Qwen3-1.7B-GGUF` | `Qwen3-1.7B-Q8_0.gguf` | `90862c4b9d2787eaed51d12237eafdfe7c5f6077` |
| `large_examples` | `unsloth/Qwen3.5-27B-GGUF` | `Qwen3.5-27B-Q4_K_M.gguf` | `3221f178a6b842d04f1fb42f1c413534adcc0a6a` |

**Why these choices**
- **A fixed revision** means the same file is downloaded next year, even if the author uploads a new one.
- **Forced JSON:** at each step the tool blocks any character that would break our format. It can't make the content right, only the shape.
- **One message at a time,** so seconds per message means what a real customer would wait. One warm-up message comes first and isn't timed.
- **Each reply is saved immediately.** If Kaggle stops, running the same command again skips the finished ones.

- [ ] **Step 1: Write the failing tests** with a fake model that returns set replies, so pytest needs no download.

```python
def test_replies_are_saved_for_the_scorer(tmp_path):
    ...  # run on tests/fixtures/gold.jsonl; score_files reads the result and finds 4 messages

def test_a_stopped_run_carries_on(tmp_path):
    ...  # a fake that fails on message 3; the second run asks only for messages 3 and 4

def test_a_run_never_mixes_two_prompts(tmp_path, monkeypatch):
    ...  # change prompt.INSTRUCTIONS after a stopped run; ValueError matching "prompt"

@pytest.mark.parametrize("name", ["test_a.jsonl", "test_b.jsonl", "test_c.jsonl"])
def test_the_final_tests_are_refused(tmp_path, name):
    ...  # a made-up file with this name raises ValueError matching "stage 6"; the fake is never called

def test_a_cut_off_reply_counts_as_wrong(tmp_path):
    ...  # the fake returns '{"data": {"dev'; score_files gives valid JSON 0/4 without an error

def test_need_gpu_stops_without_one(monkeypatch):
    ...  # with no usable card, main([... "--need-gpu"]) exits before any download
```

- [ ] **Step 2: Run** `pytest tests/test_predict.py -q`. Expected: fails, `predict` doesn't exist.
- [ ] **Step 3: Write `src/predict.py`.**
  - Import `llama_cpp` only inside `Model`, so pytest runs without it.
  - Build the prompt with the chat template stored in the model file, and `enable_thinking=False`.
  - Use temperature 0, room for 4,096 tokens in total and 600 in the reply. A reply that reaches the limit is saved as it is.
  - `--need-gpu` checks that the tool was built for graphics cards and that at least one is present. All of the model must be on the cards.
  - Memory used is the total from `nvidia-smi` after the run, minus the total before loading. Without a card, record `null`.
- [ ] **Step 4: Run** `pytest -q`. Expected: all pass, one skipped.
- [ ] **Step 5: Run the real small model here** on `tests/fixtures/gold.jsonl`, twice. Expected: 4 of 4 valid JSON, and identical replies both times.
- [ ] **Step 6: Commit** with message `Add a program that runs a model`.

---

### Task 4: One page of results

**In simple terms:** put the three systems side by side, and list the mistakes so you can read them.

**Files:**
- Create: `src/report.py`, `tests/test_report.py`

**Interfaces:**
- Consumes: `score_files`, `summarise`, `score_margin`, `difference_margin`, and the files from Task 3
- Produces:
  - `write_report(folder: Path, gold: Path, schemas: Path) -> None`
  - Command: `python src/report.py results/stage3 --gold data/dev.jsonl`
  - `results/stage3/README.md`: a table with exact match and its margin, field accuracy, invented values, missing fields caught, valid JSON, seconds per message and memory. Below it, the gaps `small_examples` − `small` and `large_examples` − `small_examples`, each with its margin
  - `results/stage3/mistakes.md`: for each wrong reply, the message, the right answer and what the model said

**Why:** the numbers say how often a model is wrong. Only reading the mistakes tells you why, and that decides what the training data needs.

- [ ] **Step 1: Write the failing tests**

```python
def test_the_report_matches_the_scorer(tmp_path):
    ...  # with stage 1's mixed outputs, the table shows exact match 1/4 and invented values 1/5

def test_mistakes_show_the_message_and_both_answers(tmp_path):
    ...  # the three wrong messages are listed, and the right one isn't

def test_systems_with_different_prompts_are_not_compared(tmp_path):
    ...  # two systems with examples but different prompt_ids raise ValueError matching "prompt"

def test_systems_run_on_different_messages_are_not_compared(tmp_path):
    ...  # a different message fingerprint raises ValueError naming the system
```

- [ ] **Step 2: Run** `pytest tests/test_report.py -q`. Expected: fails, `report` doesn't exist.
- [ ] **Step 3: Write `src/report.py`.** It calculates no scores itself. Every number comes from `score.py`. `small` has no examples, so its `prompt_id` differs from the other two. Compare its instructions only.
- [ ] **Step 4: Run** `pytest -q`. Expected: all pass, one skipped.
- [ ] **Step 5: Commit** with message `Add a results page`.

---

### Task 5: The Kaggle notebook

**In simple terms:** a short notebook that runs our programs on Kaggle's free cards.

**Files:**
- Create: `notebooks/kaggle.ipynb`, `tests/test_notebook.py`, `results/stage3/prompts.md` (the log of prompt tries)
- Modify: `README.md`, `DESIGN.md` (sections 8, 9 and 12: the running tool, the file versions and the three-try rule)

**The cells, in order**
1. Show the graphics cards with `nvidia-smi`.
2. Clone the public repository at a chosen commit.
3. Install the ready-built `llama-cpp-python` for NVIDIA cards. We first planned to build it on Kaggle, but the build failed there. The ready-built files stop at version 0.3.37, so we use that instead of 0.3.38.
4. **Trial:** run all three systems on the four hand-made messages.
5. **Real run:** run all three on `data/dev.jsonl`. It stops with a clear message if that file doesn't exist yet.
6. Write the report and zip `results/stage3` for download.

Models are downloaded outside `/kaggle/working`, because Kaggle saves that folder and limits it to 20 GB.

**Why a thin notebook:** notebooks are hard to test. Ours holds only commands, so all the logic stays in files that pytest checks.

- [ ] **Step 1: Write the failing tests**

```python
def test_the_notebook_only_runs_commands():
    ...  # valid notebook JSON; every code line is a shell command, a %cd or %env line, or a comment

def test_the_notebook_runs_programs_that_exist():
    ...  # every src/*.py it names exists, and every system it names is in predict.SYSTEMS

def test_the_notebook_is_saved_without_outputs():
    ...  # no cell has outputs, so no message or account detail is published by accident
```

- [ ] **Step 2: Run** `pytest tests/test_notebook.py -q`. Expected: fails, the notebook doesn't exist.
- [ ] **Step 3: Write the notebook, the README steps and the DESIGN.md changes.**
- [ ] **Step 4: Run** `pytest -q`. Expected: all pass, one skipped.
- [ ] **Step 5: Commit** with message `Add the Kaggle notebook`.

---

## What you do

1. **Trial, as soon as the code is ready.** Open the notebook on Kaggle, choose "GPU T4 x2", and run cells 1 to 4. This needs no collected messages, and answers the biggest open question: does the large model fit?
2. **Development messages.** Label packs 1 to 3, run `python src/testset.py dev`, and put `data/dev.jsonl` on GitHub.
3. **Real run.** Run the whole notebook, download the results and add them to `results/stage3/`.
4. **Read every mistake** in `mistakes.md`. Sort each one: wrong label, unclear rule, or model error. The development set isn't locked, so wrong labels can be corrected.
5. **Improve the prompt** at most twice, logging each try in `prompts.md`.
6. **Apply the decision rules below.**

**If the large model doesn't fit,** put a few of its layers on the processor. Answers barely change, but it gets slower, so its speed must then be reported separately.

## What the results mean

| Result | What we do |
|---|---|
| Large model below 50% | Check labels and rules first. If a strong model fails, the test may be unfair |
| Small model within 5 points of the large one | The task may be too easy. Read the mistakes, then consider harder messages and field lists |
| Large model clearly ahead | Good. There is room for training to help, so go on to stage 4 |

## Done when

- `results/stage3/README.md` shows all three systems on 60 development messages, with margins.
- Every prompt try is logged, and the final prompt is fixed.
- You can explain the three most common kinds of mistake.

## Interview questions this stage prepares you for

1. **Why score untrained models first?** Without a starting score, I couldn't show that training helped. It also tells me whether the task is worth training for.
2. **Why put examples in the prompt?** It's the cheapest way to improve a model. If it were enough, training would be wasted effort, so my trained model has to beat it.
3. **What does forced JSON do?** It stops the model from writing anything that breaks the format. The shape is always right, so my scores measure understanding.
4. **Is it fair to compare an 8-bit small model with a 4-bit large one?** It's a practical comparison: each in a form that runs on free cards. 4-bit may cost the large model some accuracy, and I say so.
5. **Why did you limit yourself to three prompts?** With enough tries, one would fit those 60 messages by luck. The final tests are never used for choosing.
6. **Why llama.cpp?** One tool runs every system, from the free cards to a laptop, so differences come from the models and not from the software.
