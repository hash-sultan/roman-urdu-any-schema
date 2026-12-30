import copy
import json
import re
import shutil
import subprocess

import pytest

import testset
from cards import Card, load_cards
from helpers import FIXTURES, REPAIR, ROOT
from score import score_files
from testset import agreement, build, build_dev, changed_files, complete_answer, lock, read_labels

SCHEMAS = FIXTURES / "schemas"
PACK_CARDS = [
    Card(id=f"a-{n:03}", set="a", pack=1, schema="repair", kind="complete", situation=f"Card {n}")
    for n in range(1, 21)
]

OTHER_PACK = [Card(id="b-001", set="b", pack=2, schema="repair", kind="complete", situation="x")]


def save_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value), encoding="utf-8")
    return path


def pack(folder, message=None, device="mobile", drop_last=False, repeat_message=False, **changes):
    """A label file for PACK_CARDS. The changes apply to the first message."""
    messages = [
        {
            "id": card.id,
            "message": f"mobile charge nahi ho raha, number 0300 0000{n:03}",
            "answers": [{"is_request": True, "data": {
                "device": "mobile", "problem": "charge nahi ho raha",
                "budget": None, "phone": f"0300 0000{n:03}",
            }}],
        }
        for n, card in enumerate(PACK_CARDS, start=1)
    ]
    first = messages[0]
    first["answers"][0]["data"]["device"] = device
    if message is not None:
        first["message"] = message
        first["answers"] = [{"is_request": False, "data": dict.fromkeys(REPAIR)}]
    if repeat_message:
        messages[1] = {**first, "id": "a-002"}
    if drop_last:
        messages.pop()
    file = {"pack": 1, "writer": "w3", "labeller": "first", "messages": messages, **changes}
    return save_json(folder / "pack-01.json", file)


def test_status_and_missing_are_worked_out():
    data = {"device": "mobile", "problem": None, "budget": None, "phone": None}
    answer = complete_answer(REPAIR, data, is_request=True)
    assert answer["status"] == "needs_info"
    assert answer["missing"] == ["problem", "phone"]         # not budget, which is optional
    assert answer["question"]
    assert complete_answer(REPAIR, dict.fromkeys(REPAIR), is_request=False) == {
        "status": "not_a_request", "data": dict.fromkeys(REPAIR), "missing": [], "question": None}


def test_a_good_label_file_becomes_test_rows(tmp_path):
    rows = read_labels(pack(tmp_path), PACK_CARDS, SCHEMAS)
    assert len(rows) == 20
    assert {key: rows[0][key] for key in ("id", "schema", "kind", "writer")} == {
        "id": "a-001", "schema": "repair", "kind": "complete", "writer": "w3"}
    assert rows[0]["accepted"][0]["status"] == "complete"


@pytest.mark.parametrize("message", [
    "mera number 0332 0000236 hai",
    "+92 332 0000236",
    "0332-000-0236",
    "0332 000236",                                           # typed one zero too few
    "order 15000 ka tha, 2 ya 3 din pehle",
    "25/12/2026 10:30 baje, 1500 rupay",
    "0300 0000417 ya 0345 0000622",
])
def test_invented_numbers_are_allowed(tmp_path, message):
    assert len(read_labels(pack(tmp_path, message=message), PACK_CARDS, SCHEMAS)) == 20


@pytest.mark.parametrize("change, named", [
    ({"drop_last": True}, "a-020"),                          # half labelled
    ({"pack": 99}, "99"),                                    # no such pack
    ({"pack": 2}, "pack 2.*pack-02.json"),                   # file name and contents disagree
    ({"writer": "Ali"}, "writer"),                           # a name, not a code
    ({"writer": "w03"}, "writer"),                           # w3 written a second way
    ({"labeller": "second"}, "second"),                      # the other person's file
    ({"message": "mera number 0321 4567890 hai"}, "a-001.*phone number"),
    ({"message": "mera number +92 321 4567890"}, "a-001.*phone number"),
    ({"message": "0321-4567890"}, "a-001.*phone number"),
    ({"message": "0300 0000417 ya 0321 4567890"}, "a-001.*phone number"),
    ({"message": "0321.4567890"}, "a-001.*phone number"),
    ({"message": "(0321) 4567890"}, "a-001.*phone number"),
    ({"message": "0321/4567890"}, "a-001.*phone number"),
    ({"message": "+92 (321) 4567890"}, "a-001.*phone number"),
    ({"message": "+44 7911 123456"}, "a-001.*phone number"),
    ({"message": "0300 0000417 ya ghar ka 042 35761234"}, "a-001.*phone number"),
    ({"message": "0300 0000417, CNIC 35202-1234567-1"}, "a-001.*phone number"),
    ({"message": " "}, "a-001.*empty"),
    ({"device": "laptop"}, "a-001.*laptop"),                 # not in the message
    ({"repeat_message": True}, "a-002.*a-001"),              # same request twice
    ({"messages": []}, "a-001"),
    ({"messages": None}, "finished"),
])
def test_bad_label_files_are_refused(tmp_path, change, named):
    with pytest.raises(ValueError, match=named):
        read_labels(pack(tmp_path, **change), PACK_CARDS + OTHER_PACK, SCHEMAS)


def test_a_backup_is_refused_with_a_reason(tmp_path):
    path = save_json(tmp_path / "pack-01-backup.json", {"backup": {}})
    with pytest.raises(ValueError, match="finished"):
        read_labels(path, PACK_CARDS, SCHEMAS)


def test_a_damaged_file_is_named(tmp_path):
    path = tmp_path / "pack-01.json"
    path.write_text('{"pack": 1, "mess')
    with pytest.raises(ValueError, match="pack-01.json"):
        read_labels(path, PACK_CARDS, SCHEMAS)


def test_agreement_counts_whole_answers(tmp_path):
    first = read_labels(pack(tmp_path), PACK_CARDS, SCHEMAS)
    second = copy.deepcopy(first)
    second[0]["accepted"][0]["data"]["device"] = "phone"
    result = agreement(first, second, SCHEMAS)
    assert (result["count"], result["total"]) == (19, 20)
    assert result["differ"] == ["a-001"]


def test_labellers_agree_if_they_share_any_fair_answer(tmp_path):
    first = read_labels(pack(tmp_path), PACK_CARDS, SCHEMAS)
    second = copy.deepcopy(first)
    other = copy.deepcopy(second[0]["accepted"][0])
    other["data"]["device"] = "mobile charge"
    second[0]["accepted"].insert(0, other)
    assert agreement(first, second, SCHEMAS)["count"] == 20


def test_agreement_needs_the_same_messages(tmp_path):
    first = read_labels(pack(tmp_path), PACK_CARDS, SCHEMAS)
    second = copy.deepcopy(first)
    second[4]["message"] += " jaldi"
    with pytest.raises(ValueError, match="a-005"):
        agreement(first, second, SCHEMAS)


# The tests below use the real cards, with made-up replies that aren't requests.

CARDS = load_cards(ROOT / "data" / "cards.csv")


def label_file(number, writer="w1", labeller="first"):
    cards = [card for card in CARDS if card.pack == number]
    return {"pack": number, "writer": writer, "labeller": labeller, "messages": [
        {"id": card.id, "message": f"salam {card.id}", "answers": [
            {"is_request": False, "data": dict.fromkeys(testset.find_schema(ROOT / "schemas", card.schema))}
        ]}
        for card in cards
    ]}


def project(folder, packs=range(1, 19), writers=6, compared=True):
    shutil.copytree(ROOT / "schemas", folder / "schemas")
    (folder / "data").mkdir()
    shutil.copy(ROOT / "data" / "cards.csv", folder / "data")
    for number in packs:
        save_json(folder / "data" / "labels" / f"pack-{number:02}.json",
                  label_file(number, writer=f"w{number % writers + 1}"))
    if compared:
        save_json(folder / "results" / "agreement.json", {"count": 60})
    return folder


def count_rows(path):
    return len(path.read_text(encoding="utf-8").splitlines())


def test_build_writes_sets_the_scorer_can_read(tmp_path):
    folder = project(tmp_path)
    assert build(folder) == {"dev": 60, "a": 100, "b": 150, "c": 50}
    assert count_rows(folder / "data" / "test_b.jsonl") == 150
    outputs = folder / "outputs.jsonl"
    ids = [card.id for card in CARDS if card.set == "c"]
    outputs.write_text("\n".join(json.dumps({"id": id, "output": ""}) for id in ids))
    assert len(score_files(folder / "data" / "test_c.jsonl", outputs, folder / "schemas")) == 50


def test_test_a_may_be_cut_but_test_b_may_not(tmp_path):
    folder = project(tmp_path, packs=range(1, 15))
    assert build(folder)["a"] == 20
    (folder / "data" / "labels" / "pack-09.json").unlink()
    with pytest.raises(ValueError, match="9"):
        build(folder)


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


def test_the_development_set_can_be_corrected_after_locking(tmp_path):
    folder = project(tmp_path)
    lock(folder)
    assert build_dev(folder) == 60
    assert changed_files(folder) == []


def test_dev_command(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(testset, "ROOT", project(tmp_path, packs=[1, 2, 3], compared=False))
    testset.main(["dev"])
    assert "60 messages" in capsys.readouterr().out


def test_nobody_writes_more_than_three_packs(tmp_path):
    folder = project(tmp_path, writers=4)                    # 18 packs between 4 people
    with pytest.raises(ValueError, match=r"w\d wrote \d packs.*3"):
        build(folder)


def test_the_same_request_in_two_packs_is_refused(tmp_path):
    folder = project(tmp_path)
    for number in (15, 16):
        path = folder / "data" / "labels" / f"pack-{number}.json"
        file = json.loads(path.read_text())
        file["messages"][0]["message"] = "bhai kuch chahiye"
        file["messages"][0]["answers"][0]["is_request"] = True
        save_json(path, file)
    with pytest.raises(ValueError, match="same message"):
        build(folder)


def test_locking_notices_any_change(tmp_path):
    folder = project(tmp_path)
    lock(folder)
    assert changed_files(folder) == []
    path = folder / "data" / "test_b.jsonl"
    path.write_bytes(path.read_bytes() + b" ")
    assert changed_files(folder) == ["data/test_b.jsonl"]
    (folder / "schemas" / "test" / "clinic_1.json").unlink()
    (folder / "schemas" / "train" / "ledger_1.json").write_text("{}")
    assert changed_files(folder) == [
        "data/test_b.jsonl", "schemas/test/clinic_1.json", "schemas/train/ledger_1.json"]


def test_nothing_can_be_rebuilt_after_locking(tmp_path):
    folder = project(tmp_path)
    lock(folder)
    for command in (build, lock):
        with pytest.raises(ValueError, match="already locked"):
            command(folder)


def test_locking_needs_five_writers_of_the_final_tests(tmp_path):
    folder = project(tmp_path, packs=range(1, 14), writers=6)
    for number in range(4, 14):                              # packs 4 to 13 from four people
        save_json(folder / "data" / "labels" / f"pack-{number:02}.json",
                  label_file(number, writer=f"w{number % 4 + 10}"))
    with pytest.raises(ValueError, match="five"):
        lock(folder)
    assert not (folder / "data" / "fingerprints.json").exists()


def test_locking_needs_the_agreement_first(tmp_path):
    folder = project(tmp_path, compared=False)
    with pytest.raises(ValueError, match="agreement"):
        lock(folder)
    assert not (folder / "data" / "fingerprints.json").exists()


@pytest.mark.parametrize("name", ["pack-07 (1).json", "pack-07-backup.json", "pack-7.json"])
def test_a_second_copy_of_a_pack_is_refused(tmp_path, monkeypatch, name):
    folder = project(tmp_path)                               # a corrected copy must not be ignored
    save_json(folder / "data" / "labels" / name, label_file(7))
    monkeypatch.setattr(testset, "ROOT", folder)
    for command in ("check", "build", "lock"):
        with pytest.raises(SystemExit, match=re.escape(name)):
            testset.main([command])


def test_final_tests_stay_off_github_until_locked():
    if not (ROOT / ".git").exists():
        pytest.skip("not a Git checkout")

    def git(*command):
        return subprocess.run(["git", *command], cwd=ROOT, capture_output=True, text=True).stdout.split()

    private = ["data/labels/pack-04.json", "data/labels/pack-18.json", "pack-07 (1).json",
               "data/second_labels/pack-06-second.json",
               "data/test_a.jsonl", "data/test_b.jsonl", "data/test_c.jsonl"]
    for path in private:
        assert git("check-ignore", "--no-index", path), path
    assert not git("check-ignore", "--no-index", "data/labels/pack-01.json", "data/dev.jsonl",
                   "data/fingerprints.json", "results/agreement.json")
    if not (ROOT / "data" / "fingerprints.json").exists():
        assert git("ls-files", "data/labels/pack-0[4-9]*", "data/labels/pack-1*",
                   "data/second_labels", "data/test_*") == []


def test_agreement_command_saves_once(tmp_path, monkeypatch, capsys):
    folder = project(tmp_path, compared=False)
    monkeypatch.setattr(testset, "ROOT", folder)
    second = folder / "data" / "second_labels"
    for number in (6, 11):
        save_json(second / f"pack-{number:02}-second.json",
                  label_file(number, writer=f"w{number % 6 + 1}", labeller="second"))
    with pytest.raises(SystemExit, match="50"):              # only 40 messages so far
        testset.main(["agreement"])
    save_json(second / "pack-16-second.json",
              label_file(16, writer="w5", labeller="second"))
    testset.main(["agreement"])
    assert "60/60" in capsys.readouterr().out
    assert json.loads((folder / "results" / "agreement.json").read_text())["count"] == 60
    with pytest.raises(SystemExit, match="already"):         # never overwritten after corrections
        testset.main(["agreement"])


def test_check_command_works_on_the_first_pack_alone(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(testset, "ROOT", project(tmp_path, packs=[1]))
    testset.main(["check"])
    assert "Pack 1: 20 messages are fine" in capsys.readouterr().out


def test_the_real_test_sets_are_unchanged():
    if not (ROOT / "data" / "fingerprints.json").exists():
        pytest.skip("not locked yet")
    assert changed_files(ROOT) == []
