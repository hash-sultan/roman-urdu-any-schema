# Stage 1: Setup and Scoring Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a tested program that marks any model's answers against the correct answers, before any model exists.

**Architecture:** One file knows the rules for field lists and answers (`src/schema.py`). A second file compares answers, counts results and works out margins (`src/score.py`). Models never touch the scorer: they save their raw text to a file, and the scorer reads that file.

**Tech Stack:** Python 3.11 or newer, `jsonschema`, `pytest`. Nothing that needs a GPU.

**Spec:** [DESIGN.md](../../../DESIGN.md), mainly sections 5, 9, 10 and 12.

## Global Constraints

- Zero budget. Everything in this stage runs on an ordinary laptop.
- Field types are exactly `text`, `number`, `choice`, `list`.
- Statuses are exactly `complete`, `needs_info`, `not_a_request`.
- Main score: exact match, "meaning every field and the status are right".
- Claim an improvement "only if the margin on the difference excludes zero".
- Clinic, courier and salon must not appear in fixtures, tests or prompts. Examples here use food orders and phone repair, which are training types.

## Review Focus

These are situations DESIGN.md doesn't mention that could quietly give a wrong score. Each has a test in the task shown.

1. A model skips some messages. Scoring must stop with an error, not mark only the ones it answered. (Task 4)
2. A model's output is cut off halfway. It counts as wrong and scoring carries on. (Task 3)
3. A correct answer in our own test file breaks our rules. Scoring must stop and name the message. (Task 4)
4. A model writes `""` or `[]` instead of `null`. That counts as empty, not as an invented value. (Task 2)
5. A score has nothing to count, such as no missing fields in the set. Show `n/a`, not 0% or 100%. (Task 3)

---

## Decisions to approve

DESIGN.md leaves these open, and each one changes the scores. I've picked a default for each.

| # | Question | My default | Why |
|---|---|---|---|
| 1 | What does a `list` field look like? | Each item has its own small set of fields, such as `item` and `quantity`. Lists can't contain lists | "2 burger aur 1 pepsi" needs a name and a number for each product |
| 2 | What goes in `data` when a required field is unclear? | `null`, and its name goes in `missing` | A half-guess is still a guess. It also means `missing` always equals the empty required fields, so our labels can be checked by code |
| 3 | How exact must copied text be? | Ignore capitals, extra spaces and punctuation at the ends. Nothing else is forgiven | "gulshan block 5." is clearly the same answer as "Gulshan Block 5". But "kl" for "kal" means the model didn't copy |
| 4 | Does exact match include `missing` or the question's wording? | No. `missing` has its own scores, and the question's wording isn't scored | DESIGN.md defines exact match as fields plus status. There are many good ways to word a question |
| 5 | Is it "shaam" or "shaam ko"? | Leave out joining words such as "ko", "se" and "ke liye" | Your clinic example already does this. Without a fixed rule, correct answers would be marked wrong. It belongs in the labelling guide in stage 2 |

## Files to create

| File | Its one job |
|---|---|
| `requirements.txt` | The two libraries, with fixed versions |
| `pytest.ini` | Tells the tests where the code is |
| `src/schema.py` | The rules: what a valid field list and a valid answer look like |
| `src/score.py` | Compares answers, adds up scores, works out margins, prints the report |
| `tests/test_schema.py`, `tests/test_score.py` | The tests |
| `tests/fixtures/` | Two small field lists, four messages, and hand-made model outputs |

`schema.py` isn't in DESIGN.md's layout. I'm adding it because three later parts need the same rules: the scorer, the checker for generated messages (stage 4) and forced-valid JSON (stage 3). Three copies would drift apart.

**File formats.** Data files have one JSON object per line, so you can read them and see changes in Git.

```text
Correct answers:  {"id": "m1", "schema": "food_order", "message": "...", "accepted": [ANSWER, ...]}
Model outputs:    {"id": "m1", "output": "the exact text the model produced"}
ANSWER:           {"status", "data", "missing", "question"}
```

- `accepted` is a list because DESIGN.md allows two fair answers. Each is a whole answer, so a model can't mix half of one with half of another.
- We save the model's raw text, not just the score. If we fix a scoring bug later, we can re-mark without paying GPU time again.

---

### Task 1: Setup and the rule book

**In simple terms:** before marking an exam, agree on what counts as a filled-in answer sheet. This task creates the project and writes those rules as code.

**Files:**
- Create: `requirements.txt`, `pytest.ini`, `src/schema.py`, `tests/test_schema.py`, `tests/fixtures/schemas/food_order.json`, `tests/fixtures/schemas/repair.json`

**Interfaces (used by later tasks):**
- `load_schema(path: Path) -> dict`: reads a field list. Raises `ValueError` if it is badly written
- `answer_json_schema(schema: dict) -> dict`: turns a field list into a standard JSON Schema for a whole answer
- `shape_problems(schema: dict, answer: object) -> list[str]`: empty list means the shape is right
- `label_problems(schema: dict, message: str, answer: dict) -> list[str]`: stricter checks, for answers we write ourselves
- `clean_text(text: str) -> str`: the forgiveness rule from decision 3

**Why these choices**
- **`jsonschema` library:** JSON Schema is the standard way to describe the shape of JSON. The same description can later force models to produce valid JSON, so "valid" means one thing everywhere.
- **Two levels of checking:** a model's answer only needs the right shape, because wrong content is what we measure. Our own correct answers must also follow every rule in section 5, because a mistake there makes every score wrong.
- **Fixed library versions:** anyone can repeat our results later.

- [ ] **Step 1: Create the setup files**

`requirements.txt` holds `jsonschema==4.26.0` and `pytest==9.2.0`. `pytest.ini` sets `pythonpath = src` and `testpaths = tests`. Install inside a virtual environment named `.venv` (already ignored by Git).

`food_order.json`:
```json
{
  "items": {"type": "list", "required": true,
            "items": {"item": {"type": "text"}, "quantity": {"type": "number"}}},
  "address": {"type": "text", "required": true},
  "payment": {"type": "choice", "options": ["cash", "card"], "required": false}
}
```
`repair.json`:
```json
{
  "device": {"type": "text", "required": true},
  "problem": {"type": "text", "required": true},
  "budget": {"type": "number", "required": false},
  "phone": {"type": "text", "required": true}
}
```

- [ ] **Step 2: Write the failing tests.** `FOOD` and `REPAIR` are the two loaded field lists. `REPAIR_OK` is a correct answer to `REPAIR_MSG`, "mobile charge nahi ho raha, number 0300 0000000": device "mobile", problem "charge nahi ho raha", budget null, that phone, status `complete`, missing `[]`, question null. `change(answer, **fields)` copies an answer and replaces parts of it; `data` changes are merged.

```python
@pytest.mark.parametrize("bad", [
    {},                                                      # no fields
    {"a": {"type": "date", "required": True}},               # unknown type
    {"a": {"type": "text"}},                                 # required not stated
    {"a": {"type": "choice", "required": True}},             # no options
    {"a": {"type": "list", "required": True}},               # no item fields
    {"a": {"type": "list", "required": True,
           "items": {"b": {"type": "list", "items": {}}}}},  # list inside a list
])
def test_bad_field_lists_are_refused(tmp_path, bad):
    path = tmp_path / "bad.json"
    path.write_text(json.dumps(bad))
    with pytest.raises(ValueError):
        load_schema(path)

def test_good_shape_has_no_problems():
    assert shape_problems(REPAIR, REPAIR_OK) == []

@pytest.mark.parametrize("bad", [
    "just text",
    {"status": "complete"},                                  # parts missing
    change(REPAIR_OK, status="done"),                        # unknown status
    change(REPAIR_OK, data={"budget": "5000"}),              # number sent as text
    change(REPAIR_OK, data={"colour": "red"}),               # field we never asked for
    change(REPAIR_OK, missing=["colour"]),                   # unknown field name
])
def test_wrong_shapes_are_reported(bad):
    assert shape_problems(REPAIR, bad) != []

def test_optional_field_in_missing_is_a_mistake_not_a_broken_shape():
    answer = change(REPAIR_OK, missing=["budget"])
    assert shape_problems(REPAIR, answer) == []
    assert label_problems(REPAIR, REPAIR_MSG, answer) != []

def test_good_label_has_no_problems():
    assert label_problems(REPAIR, REPAIR_MSG, REPAIR_OK) == []

@pytest.mark.parametrize("bad", [
    change(REPAIR_OK, data={"device": "phone"}),             # not copied from the message
    change(REPAIR_OK, data={"phone": None}),                 # required, empty, but "complete"
    change(REPAIR_OK, data={"phone": None}, status="needs_info",
           missing=["phone"]),                               # asks no question
    change(REPAIR_OK, status="not_a_request"),               # but fields are filled
])
def test_labels_that_break_our_rules_are_reported(bad):
    assert label_problems(REPAIR, REPAIR_MSG, bad) != []

def test_clean_text():
    assert clean_text("  Gulshan   Block 5. ") == clean_text("gulshan block 5")
    assert clean_text("kl") != clean_text("kal")
```

- [ ] **Step 3: Run them and see them fail**

Run: `pytest tests/test_schema.py -q`. Expected: fails because `schema` doesn't exist yet. This proves the tests can fail.

- [ ] **Step 4: Write `src/schema.py`**

- In `answer_json_schema`, every value may also be `null`, every part and field must be present, and nothing extra is allowed. `missing` accepts any field name in the list, so we can catch a model that wrongly flags an optional field.
- `label_problems` starts with `shape_problems`, then checks: text values appear in the message (after `clean_text`, including text inside list items); `missing` equals the empty required fields; status is `needs_info` exactly when `missing` isn't empty; a question exists exactly when status is `needs_info`; `not_a_request` has all fields `null`, `missing` empty and no question.

- [ ] **Step 5: Run the tests again.** Same command. Expected: all pass.
- [ ] **Step 6: Commit** with message `Add project setup and answer rules`.

---

### Task 2: Compare one value

**In simple terms:** decide if one box on the answer sheet is right.

**Files:**
- Create: `src/score.py`, `tests/test_score.py`

**Interfaces:**
- Consumes: `clean_text`
- Produces: `same_value(field: dict, expected, actual) -> bool` and `is_empty(value) -> bool`

**Why these choices**
- **Text is compared by exact match, not by similarity.** Similarity scores need a cut-off, such as "80% alike is fine", and that number is hard to defend. A phone number with one wrong digit is 90% similar and useless.
- **Phone numbers are text.** As numbers they would lose the leading zero.
- **List order is ignored, but repeats count.** "2 burger, 1 pepsi" and "1 pepsi, 2 burger" are the same order. A list is right only if every item is right, because a shop can't use a half-right order.

- [ ] **Step 1: Write the failing tests**

```python
TEXT, NUMBER = {"type": "text"}, {"type": "number"}
ITEMS = FOOD["items"]
BURGERS, PEPSI = {"item": "zinger burger", "quantity": 2}, {"item": "pepsi", "quantity": 1}

@pytest.mark.parametrize("field, expected, actual, right", [
    (TEXT, "Gulshan Block 5", "gulshan  block 5.", True),
    (TEXT, "Gulshan Block 5", "Gulshan", False),
    (TEXT, "kal", "tomorrow", False),                        # translated
    (TEXT, "0300 0000000", "300 0000000", False),            # lost a digit
    (NUMBER, 250, 250.0, True),
    (NUMBER, 250, 2500, False),
    (NUMBER, 0, None, False),                                # zero is a real value
    (ITEMS, [BURGERS, PEPSI], [PEPSI, BURGERS], True),
    (ITEMS, [BURGERS, PEPSI], [BURGERS], False),
    (ITEMS, [BURGERS], [BURGERS, BURGERS], False),
    (ITEMS, [BURGERS], [{"item": "zinger burger", "quantity": 3}], False),
    (TEXT, None, None, True),
    (TEXT, None, "", True),
    (ITEMS, None, [], True),
    (TEXT, None, "null", False),                             # the word, not an empty value
])
def test_same_value(field, expected, actual, right):
    assert same_value(field, expected, actual) is right
```

- [ ] **Step 2: Run** `pytest tests/test_score.py -q`. Expected: fails because `score` doesn't exist.
- [ ] **Step 3: Write `is_empty` and `same_value`.** Empty means `None`, `[]`, or text that `clean_text` reduces to nothing. Compare lists by counting cleaned items with `collections.Counter`.
- [ ] **Step 4: Run again.** Expected: all pass.
- [ ] **Step 5: Commit** with message `Add value comparison`.

---

### Task 3: Mark one message, then add up the scores

**In simple terms:** mark one answer sheet, then work out the class results.

**Files:**
- Modify: `src/score.py`, `tests/test_score.py`
- Create: `tests/fixtures/gold.jsonl`, `tests/fixtures/mixed_outputs.jsonl`

**Interfaces:**
- Consumes: `shape_problems`, `same_value`, `is_empty`
- Produces:
  - `MessageScore`, a dataclass with `valid: bool`, `exact: bool`, `status_right: bool`, `field_right: dict[str, bool]`, `is_request: bool`, `should_be_empty: int`, `invented: int`, `missing_expected: int`, `missing_caught: int`, `missing_flagged_wrongly: int`
  - `score_message(schema: dict, accepted: list[dict], output: str) -> MessageScore`
  - `summarise(scores: list[MessageScore]) -> dict`, with each rate stored as `{"count": int, "total": int, "rate": float | None}`

**What each score means**

| Score | Plain question | Why it's needed |
|---|---|---|
| `exact_match` | Was the whole answer right? | Main score. It is what a business cares about |
| `field_accuracy`, `per_field` | How many boxes were right? | Shows near misses, and which field is hardest |
| `status_accuracy` | Did it know if the message was complete, incomplete or not a request? | Explains exact-match failures where the fields are right |
| `invented` | Of the boxes that should be empty, how many got filled? This includes boxes inside a list, such as a quantity the customer never gave | Goal 3: don't make things up |
| `invented_requests_only` | Same, without greetings and spam | A greeting adds several easy empty boxes, which would make the main figure look better than it is |
| `missing_caught` | Of the fields it should ask about, how many did it list? | Catches a model that never asks |
| `missing_flagged_wrongly` | Of the fields it asked about, how many didn't need asking? | Catches a model that always asks |
| `valid` | Could we read the output at all? | An unreadable answer is useless to an app |

**Why these choices**
- **Unreadable output counts as fully wrong.** It gets no credit for any field or status. It hasn't invented anything, so always read `invented` beside `valid`.
- **Two fair answers:** use the one the model matches exactly. If none, use the one with the most right fields, then the first listed. That is fair to every system and always gives the same result.

**The four hand-made messages.** Count the scores yourself before trusting the code.

| ID | Message | Correct answer | Pretend model output |
|---|---|---|---|
| m1 food | "2 zinger burger aur 1 pepsi, Gulshan Block 5 bhej dein, cash" | All 3 fields, `complete` | Right, but items swapped and "gulshan block 5." |
| m2 repair | "Infinix ki screen toot gayi, 5 hazar tak ho jaye ga?" | device "Infinix", problem "screen toot gayi", budget 5000, phone null, `needs_info` | Invents phone "0300 0000000" and says `complete` |
| m3 repair | "mobile charge nahi ho raha, number 0300 0000000" | budget null, `complete` | Fields right, but says `needs_info` and lists optional `budget` as missing |
| m4 food | "assalam o alaikum bhai kya haal hai" | All null, `not_a_request` | Cut off: `{"status": "not_a_req` |

- [ ] **Step 1: Create the two fixture files** from the table, using the file formats above.
- [ ] **Step 2: Write the failing tests.** `mixed_scores()` scores the four messages. `pair(summary, name)` returns `(count, total)`. `score_repair(output)` marks an answer against `REPAIR_OK`.

```python
def test_totals_match_the_hand_count():
    s = summarise(mixed_scores())
    assert pair(s, "exact_match") == (1, 4)                  # only m1
    assert pair(s, "valid") == (3, 4)                        # m4 was cut off
    assert pair(s, "status_accuracy") == (1, 4)
    assert pair(s, "field_accuracy") == (10, 14)             # 3 + 3 + 4 + 0
    assert pair(s, "invented") == (1, 5)
    assert pair(s, "invented_requests_only") == (1, 2)
    assert pair(s, "missing_caught") == (0, 1)
    assert pair(s, "missing_flagged_wrongly") == (1, 1)

def test_always_answering_empty_invents_nothing_but_still_fails():
    empty = change(REPAIR_OK, data=dict.fromkeys(REPAIR), status="not_a_request")
    s = score_repair(json.dumps(empty))
    assert s.invented == 0 and not s.exact

def test_question_wording_is_not_scored():
    asked = change(REPAIR_OK, data={"phone": None}, status="needs_info",
                   missing=["phone"], question="Apna number bata dein?")
    other = change(asked, question="Phone number kya hai?")
    assert score_message(REPAIR, [asked], json.dumps(other)).exact

def test_either_fair_answer_is_accepted_but_not_a_mix():
    a = change(REPAIR_OK, data={"device": "mobile", "problem": "charge nahi ho raha"})
    b = change(REPAIR_OK, data={"device": "mobile charge", "problem": "nahi ho raha"})
    mix = change(REPAIR_OK, data={"device": "mobile charge", "problem": "charge nahi ho raha"})
    assert score_message(REPAIR, [a, b], json.dumps(b)).exact
    assert not score_message(REPAIR, [a, b], json.dumps(mix)).exact

def test_nothing_to_count_gives_none():
    s = summarise([score_repair(json.dumps(REPAIR_OK))])
    assert s["missing_caught"] == {"count": 0, "total": 0, "rate": None}
```

- [ ] **Step 3: Run** `pytest tests/test_score.py -q`. Expected: the new tests fail, Task 2's tests pass.
- [ ] **Step 4: Write `MessageScore`, `score_message` and `summarise`.**
- [ ] **Step 5: Run again.** Expected: all pass.
- [ ] **Step 6: Commit** with message `Add message scoring and totals`.

---

### Task 4: Margins and the report

**In simple terms:** 150 messages are a sample. Another 150 would give a slightly different score. This task says how different, and prints the final report.

**Files:**
- Modify: `src/score.py`, `tests/test_score.py`, `README.md`

**Interfaces:**
- Consumes: `load_schema`, `label_problems`, `score_message`, `summarise`
- Produces:
  - `score_margin(right: int, total: int) -> tuple[float, float]`
  - `difference_margin(ours: list[bool], other: list[bool], rounds: int = 10_000, seed: int = 0) -> tuple[float, float]`
  - `score_files(gold: Path, outputs: Path, schemas: Path) -> dict[str, MessageScore]`, keyed by message ID in test-file order. The field list for `"schema": "repair"` is `DIR/repair.json`
  - Command: `python src/score.py --gold FILE --outputs FILE --schemas DIR [--compare-to FILE] [--save FILE]`

**Why these choices**
- **One score uses a Wilson interval.** This is a standard formula for a percentage. The simpler textbook formula claims a margin of zero when a model gets 50 out of 50. Wilson says the true score could be as low as 93%.
- **Comparing two systems uses a paired bootstrap.** Both systems answered the same messages, so we compare them message by message. We then draw 150 messages at random from our 150, allowing repeats, and record the gap. After 10,000 draws, the middle 95% of gaps is the margin. If it doesn't include zero, the improvement is unlikely to be luck.
- **Pairing matters** because hard messages are hard for both systems. Comparing message by message removes that shared difficulty.
- **A fixed random seed** makes the same files always give the same margin.
- **Problems in the files stop the program.** Skipping a message silently would raise a score unfairly.

**What the margin doesn't cover:** luck in training, since we train each version once, and similar messages from the same writer. Say this in the write-up.

- [ ] **Step 1: Write the failing tests.** `run(gold, outputs)` writes rows to temporary files and calls `score_files`. `GOLD` and `MIXED` are the fixture rows. `MIXED_ARGS` is the command's arguments for the fixture files. Import the module as `import score`.

```python
def test_score_margin():
    assert score_margin(105, 150) == pytest.approx((0.622, 0.768), abs=0.001)
    assert score_margin(50, 50) == pytest.approx((0.929, 1.0), abs=0.001)

def test_clear_improvement_excludes_zero():
    low, high = difference_margin([True] * 105 + [False] * 45, [True] * 75 + [False] * 75)
    assert 0 < low < 0.20 < high

def test_tiny_improvement_includes_zero():
    ours  = [True] * 11 + [False] * 10 + [True] * 129
    other = [False] * 11 + [True] * 10 + [True] * 129
    low, high = difference_margin(ours, other)
    assert low < 0 < high

def test_same_files_give_the_same_margin():
    ours, other = [True, False] * 50, [False, True, True, False] * 25
    assert difference_margin(ours, other) == difference_margin(ours, other)

@pytest.mark.parametrize("outputs", [
    MIXED[:3],                                               # one message skipped
    MIXED + [MIXED[0]],                                      # one answered twice
    MIXED + [{"id": "m9", "output": "{}"}],                  # not in the test set
])
def test_outputs_must_match_the_test_set(outputs):
    with pytest.raises(ValueError, match="m1|m4|m9"):
        run(GOLD, outputs)

def test_a_wrong_label_stops_scoring_and_names_the_message():
    bad = copy.deepcopy(GOLD)
    bad[2]["accepted"][0]["data"]["device"] = "laptop"
    with pytest.raises(ValueError, match="m3"):
        run(bad, MIXED)

def test_command_prints_and_saves_the_report(tmp_path, capsys):
    saved = tmp_path / "report.json"
    score.main(MIXED_ARGS + ["--save", str(saved)])
    assert "1/4" in capsys.readouterr().out
    report = json.loads(saved.read_text())
    assert report["overall"]["exact_match"]["count"] == 1
    assert report["by_business"]["repair"]["exact_match"]["total"] == 2
```

- [ ] **Step 2: Run** `pytest tests/test_score.py -q`. Expected: the new tests fail, earlier ones pass.
- [ ] **Step 3: Write the margins, `score_files` and `main(argv: list[str] | None = None) -> None`.**

  - Wilson formula, with `p = right/total`, `n = total`, `z = 1.96`: centre `(p + z²/2n) / (1 + z²/n)`, half-width `z·√(p(1−p)/n + z²/4n²) / (1 + z²/n)`.
  - Bootstrap: take `ours − other` for each message (−1, 0 or 1), then resample with `random.Random(seed).choices`. The standard library is enough.
  - Report keys: `overall`, `by_business`, and `difference` when `--compare-to` is used. Show counts with percentages, such as `1/4 (25%)`, a margin on every exact match, and `n/a` when there was nothing to count.
  - Under the per-business results, print: `Small groups: treat these as hints.`

- [ ] **Step 4: Run everything:** `pytest -q`. Expected: all pass.
- [ ] **Step 5: Run the real command** and check it against the hand count in Task 3:

```bash
python src/score.py --gold tests/fixtures/gold.jsonl --outputs tests/fixtures/mixed_outputs.jsonl --schemas tests/fixtures/schemas
```

- [ ] **Step 6: Update `README.md`** with how to install, run the tests and run this command.
- [ ] **Step 7: Commit** with message `Add margins and scoring report`.

---

## Your part of stage 1

- [ ] Approve or change the five decisions above.
- [ ] Start asking at least five people to write messages. DESIGN.md calls this the main risk. Don't collect any yet: the instructions and permission wording come in stage 2.
- [ ] Count the four-message example by hand and explain each number aloud.

## Stage 1 is done when

- `pytest -q` passes, and the report matches your hand count.
- You can answer the questions below without notes.

## Left for later

- Real field lists, the labelling guide and test-file fingerprints: stage 2
- Running models, forced-valid JSON, speed and memory: stage 3
- Generating and checking training messages: stage 4
- GPU libraries: installed when first needed, so stage 1 stays quick to set up

## Interview questions this stage prepares you for

**Why build scoring before the model?** So I couldn't bend the rules to suit my results. It also gives every system the same exam.

**Why exact match when it's so strict?** A business needs the whole order right. Field accuracy alone is misleading, because many fields are meant to be empty and an all-empty answer still scores points.

**How do you know your scorer is right?** I counted a small example by hand, including wrong, cut-off and invented answers, and the tests check the code against my count.

**How do you know an improvement is real?** I compared both systems on the same messages and resampled 10,000 times. I only claim a gain if the margin excludes zero.

**What are the limits of that margin?** It covers which messages happened to be in the test. It doesn't cover training luck or several messages sharing one writer.

**Could your metric be cheated?** Any single one could. Always answering empty gives 0% invented values, and always asking catches every missing field. That's why I report them together, with exact match as the main score.
