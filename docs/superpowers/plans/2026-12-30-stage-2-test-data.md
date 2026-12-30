# Stage 2: Test Data Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Collect 360 messages written by real people, label them carefully, and lock them before any training starts.

**Architecture:** Writers get cards describing a situation and reply on WhatsApp. You paste each reply into a labelling page that runs in your browser and saves a file. A Python program checks those files, builds the test sets and records their fingerprints.

**Tech Stack:** Python 3.11 or newer, the stage 1 code, and one plain HTML page. No new libraries.

**Spec:** [DESIGN.md](../../../DESIGN.md), mainly sections 5, 6, 7 and 14.

## Global Constraints

- Sizes: development 60, Test A 100, Test B 150 (50 per type), Test C 50.
- At least five people write the messages.
- Give writers "a situation, not a sample message".
- "Use invented names, numbers and addresses." Clinic situations are always invented.
- "Don't send contributed messages to free AI services that may use them for training."
- A second person labels at least 50 messages separately.
- Clinic, courier and salon never appear in prompts, training data or examples.
- If there aren't enough writers, "Cut Test A before Test B".

## Review Focus

1. A writer skips a number or splits a message over two lines. The page must stop, not match messages to the wrong cards. (Task 3)
2. The browser closes halfway through labelling. The work must still be there. (Task 3)
3. A writer uses a real phone number. The build must stop and name the message. (Task 4)
4. A pack is half labelled, or the wrong file is used. The build must stop. (Task 4)
5. Someone edits a locked file, or Windows changes its line endings. The first must fail a test. The second must not happen. (Task 4)

---

## What the new search found

DESIGN.md asks for another search before this stage. I searched the web, Hugging Face and GitHub on 30 December 2026. I found no Roman Urdu project that handles field lists it wasn't trained on, but the search wasn't exhaustive.

| Project | What matters to us |
|---|---|
| [Daakiya](https://github.com/mufeezhanif/daakiya) | New to our list. Courier bookings from Roman Urdu, same base model. 71.4% on 28 human-written messages. We can compare on courier only |
| [Roman Urdu tool caller](https://huggingface.co/bilalnadeem614/roman-urdu-tool-caller-gguf) | New to our list. Six fixed tools, none held back as unseen. Three training runs scored between 21 and 27 out of 40 |
| RUTool | The link in DESIGN.md now gives "not found" |

The tool caller's spread is a warning for stage 5: one training run can be lucky. I suggest three runs of our main model if GPU time allows.

## Decisions to approve

| # | Question | My default | Why |
|---|---|---|---|
| 1 | How many field lists per unseen type? | Two, with 25 messages each in Test B | "Tested on six unseen field lists" is much stronger than three, and nobody writes any extra messages |
| 2 | Which types does Test C use? | Half familiar, half unseen | DESIGN.md doesn't say. This shows if hard cases are harder on unseen types |
| 3 | What mix goes in the other sets? | About 25% missing a required detail and 10% not a request | Without these, we couldn't measure invented values or missing fields. DESIGN.md uses the same mix for training |
| 4 | Who writes what? | Packs of 20 cards, at most 3 packs per person. You write development messages only | No single style dominates, and the final tests don't sound like you |
| 5 | How is the data shared? | Under CC BY 4.0: anyone may use it with credit. Adult writers only, shown as `w1`, `w2` | Writers must know this before they agree, so we can't choose it later |
| 6 | When do Tests A, B and C go on GitHub? | Only when locked | Your repository is public. Claude Code also shouldn't read them while helping to build the training data |
| 7 | What if we find a wrong label after locking? | Fix it, log it in `data/CHANGES.md`, and re-score every system | Hiding a known mistake is wrong, and so is fixing only the ones that hurt our model |

## The field lists

`*` means required. Each list becomes one file, such as `schemas/test/clinic_1.json`.

| File | Fields |
|---|---|
| `train/food_order_1` | items* list (item text, quantity number), address* text, phone* text, payment choice (cash, card, online) |
| `train/repair_1` | device* text, problem* text, phone* text, budget number, handover choice (home pickup, shop drop-off) |
| `train/tailoring_1` | garment* text, work* text, ready_by* text, quantity number, name text |
| `train/grocery_1` | items* list (product text, amount number, unit choice: kg, gram, litre, packet, dozen, piece), address* text, delivery_time text |
| `train/ledger_1` | customer* text, amount* number, entry* choice (credit given, payment received), date text |
| `train/clothing_1` | items* list (product text, size choice: small, medium, large, extra large, colour text, quantity number), address* text, phone* text |
| `dev/home_services_1` | service* choice (plumber, electrician, carpenter, AC technician), problem* text, address* text, phone* text, when text |
| `dev/home_services_2` | work_needed* text, area* text, preferred_day* text, budget number, urgent choice (yes, no) |
| `test/clinic_1` | patient* text, doctor* text, day* text, time text, phone* text (the DESIGN.md example) |
| `test/clinic_2` | patient_name* text, age* number, symptoms* text, visit_type choice (first visit, follow-up), preferred_day text |
| `test/courier_1` | pickup* text, drop_off* text, parcel* text, receiver_phone* text, weight_kg number |
| `test/courier_2` | shipments* list (contents text, quantity number), destination_city* text, sender_name* text, speed choice (same day, overnight, standard), cash_to_collect number |
| `test/salon_1` | services* list (service text, people number), day* text, time* text, name* text |
| `test/salon_2` | service* text, customer_type* choice (woman, man, child), date* text, stylist text, budget number, at_home choice (yes, no) |

Two lists for one type use different names and different required fields. A model must read the list, not guess from the business. The training types get more lists in stage 4.

## How many cards of each kind

| Set | Field lists | Complete | Missing a detail | Not a request | Total | Packs |
|---|---|---|---|---|---|---|
| Development | 30 per list | 38 | 16 | 6 | 60 | 1–3 |
| Test B | 25 per list | 96 | 36 | 18 | 150 | 4–13, mixed with C |
| Test A | 17, 17, 17, 17, 16, 16 | 66 | 24 | 10 | 100 | 14–18 |

Test C's 50 cards are 13 changed minds, 13 missing details, 12 heavy typos and 12 unrelated messages. 25 use training types and 25 use final test types.

These are what the cards ask for. The true answer always comes from what the writer actually wrote.

---

### Task 1: Field lists, and a scorer that can use them

**In simple terms:** write the forms each business would use, and fix two things the scorer can't do yet.

**Files:**
- Create: the 14 files above, `tests/test_field_lists.py`, `CLAUDE.md`
- Modify: `src/schema.py`, `src/score.py`, `tests/test_schema.py`, `tests/test_score.py`, `DESIGN.md`

**Interfaces:**
- Produces:
  - `find_schema(folder: Path, name: str) -> dict`: looks in the folder and its subfolders. Raises `ValueError` if there isn't exactly one match
  - `business_of(schema_name: str) -> str` in `score.py`: `"clinic_1"` gives `"clinic"`

**Why these choices**
- **Searching subfolders:** Test C mixes training and test types, which sit in different folders. The stage 1 scorer reads one folder, so it couldn't score Test C at all.
- **Grouping by business:** without this, "50 messages per clinic" would show as two separate groups of 25.
- **`CLAUDE.md`:** Claude Code reads this file in every session. It says: don't open the files for Tests A, B or C, only run the scoring program on them.

- [ ] **Step 1: Write the failing tests**

```python
def test_field_lists_are_found_in_subfolders(tmp_path):
    (tmp_path / "test").mkdir()
    (tmp_path / "test" / "x_1.json").write_text(json.dumps(REPAIR))
    assert find_schema(tmp_path, "x_1") == REPAIR
    with pytest.raises(ValueError, match="x_2"):
        find_schema(tmp_path, "x_2")
    (tmp_path / "x_1.json").write_text(json.dumps(REPAIR))   # now there are two
    with pytest.raises(ValueError, match="x_1"):
        find_schema(tmp_path, "x_1")

def test_a_broken_field_list_is_named(tmp_path):
    (tmp_path / "x_1.json").write_text("{oops")
    with pytest.raises(ValueError, match="x_1.json"):
        load_schema(tmp_path / "x_1.json")

@pytest.mark.parametrize("name, business", [
    ("clinic_1", "clinic"), ("home_services_2", "home_services"), ("food_order", "food_order"),
])
def test_business_of(name, business):
    assert business_of(name) == business

def test_every_project_field_list_loads():
    lists = {p.stem: load_schema(p) for p in Path("schemas").rglob("*.json")}
    assert len(lists) >= 14                                  # stage 4 adds more
    test_types = {f["type"] for p in Path("schemas/test").glob("*.json")
                  for f in load_schema(p).values()}
    assert test_types == {"text", "number", "choice", "list"}
```

- [ ] **Step 2: Run** `pytest -q`. Expected: the new tests fail, the old 98 pass.
- [ ] **Step 3: Write the field lists and the two functions.** `score_files` uses `find_schema`. `build_report` groups by `business_of`.
- [ ] **Step 4: Update DESIGN.md.** Add the two new projects and the RUTool note to section 13, and the seven approved decisions to sections 6, 7 and 14.
- [ ] **Step 5: Run** `pytest -q`. Expected: all pass. **Commit** with message `Add field lists and find them by name`.

---

### Task 2: Cards and the writer's kit

**In simple terms:** tell people what they need, not what to say.

**Files:**
- Create: `data/cards.csv`, `src/cards.py`, `tests/test_cards.py`, `data/WRITERS.md`, `packs/pack-01.txt` to `packs/pack-18.txt`

**Interfaces:**
- Produces:
  - `Card`, a dataclass: `id: str`, `set: str`, `pack: int`, `schema: str`, `kind: str`, `situation: str`
  - `load_cards(path: Path) -> list[Card]`. Raises `ValueError` on a repeated ID, an unknown set or kind, or a pack without exactly 20 cards
  - `pack_text(cards: list[Card], pack: int) -> str`
  - Command: `python src/cards.py` writes the pack files
- `set` is `dev`, `a`, `b` or `c`. IDs look like `b-012`. `kind` is `complete`, `missing_details`, `unrelated`, `changed_mind` or `typos`.

**Example card** (a training type): "Your phone, a Samsung A14, stopped charging last night. You want it picked up from home. Your number is 0301 0000417. You forget to ask about the price."

**Why these choices**
- **Cards are in English.** If they were in Roman Urdu, writers would copy our spelling. Translating forces them to use their own.
- **Cards supply every name, number and address**, all invented. Writers never need to share their own. Every phone number contains `0000`, so a program can spot a real one.
- **Replies come through WhatsApp**, typed on a phone. That gives real typing habits and typos.
- **Claude writes the cards and you check them.** Claude will know the facts on the cards, but not how people worded them. Say this in the write-up.

- [ ] **Step 1: Write the failing tests**

```python
CARDS = load_cards(Path("data/cards.csv"))

def test_card_counts_match_the_plan():
    kinds = Counter((c.set, c.kind) for c in CARDS)
    assert kinds == {
        ("dev", "complete"): 38, ("dev", "missing_details"): 16, ("dev", "unrelated"): 6,
        ("b", "complete"): 96, ("b", "missing_details"): 36, ("b", "unrelated"): 18,
        ("a", "complete"): 66, ("a", "missing_details"): 24, ("a", "unrelated"): 10,
        ("c", "changed_mind"): 13, ("c", "missing_details"): 13, ("c", "typos"): 12,
        ("c", "unrelated"): 12,
    }

def test_field_lists_are_shared_out_as_planned():
    per_list = Counter(c.schema for c in CARDS if c.set == "b")
    assert len(per_list) == 6 and set(per_list.values()) == {25}
    assert set(Counter(c.schema for c in CARDS if c.set == "dev").values()) == {30}
    familiar = [c for c in CARDS if c.set == "c" and Path(f"schemas/train/{c.schema}.json").exists()]
    assert len(familiar) == 25

def test_sets_go_in_the_planned_packs():
    assert {c.pack for c in CARDS if c.set == "dev"} == {1, 2, 3}
    assert {c.pack for c in CARDS if c.set in "bc"} == set(range(4, 14))
    assert {c.pack for c in CARDS if c.set == "a"} == set(range(14, 19))

def test_every_phone_number_on_a_card_is_invented():
    for card in CARDS:
        for digits in re.findall(r"\d{4} \d{7}", card.situation):
            assert "0000" in digits, card.id

def test_no_situation_is_used_twice():
    assert len({c.situation for c in CARDS}) == 360

def test_a_pack_hides_what_we_are_testing():
    text = pack_text(CARDS, 4)
    assert "20." in text and "21." not in text
    assert not any(word in text for word in ("missing_details", "clinic_1", "b-0"))
```

- [ ] **Step 2: Run** `pytest tests/test_cards.py -q`. Expected: fails because `cards` doesn't exist.
- [ ] **Step 3: Write `src/cards.py` and the 360 cards.** Shuffle B and C together with a fixed seed, so each pack mixes businesses and kinds.
- [ ] **Step 4: Write `data/WRITERS.md`** with the exact text below, plus a Roman Urdu version of the permission for you to correct.
- [ ] **Step 5: Run the tests**, write the packs, and **commit** with message `Add situation cards and writer instructions`.

**Permission text (writers must reply "I agree" before they get a pack):**

> I'm building a free, public project that teaches a small AI model to understand Roman Urdu messages. I'd like you to write some pretend customer messages.
>
> - Your messages will be published online under a CC BY 4.0 licence. Anyone can use them, including to train AI.
> - Your name won't be published. Your messages will be marked with a code, such as w3.
> - It's voluntary and unpaid. You can stop at any time.
> - You can ask me to remove your messages until I publish them. After that, copies may exist that I can't remove.
> - You must be 18 or older.
>
> If you're happy with this, reply "I agree".

**Instructions for writers:**

> - Read each situation and write the message you'd send that business on WhatsApp. Use your normal Roman Urdu, mixed with English if that's what you do.
> - Reply with the number, a full stop, then your message: `1. your message`
> - Use only the made-up names, numbers and addresses on the card. Never use real ones.
> - If the card says you forgot something, leave it out.
> - Don't fix your typing. Don't use ChatGPT or any other AI.

---

### Task 3: Labelling guide and labelling page

**In simple terms:** decide the correct answer for each message, by the same rules every time.

**Files:**
- Create: `data/LABELLING.md`, `src/label_page.py`, `src/label_page.html` (template), `label.html` (the page you open), `tests/test_label_page.py`, `tests/browser/label_page.js`

**Interfaces:**
- Consumes: `load_cards`, `find_schema`
- Produces:
  - `build_page(cards: list[Card], schemas: Path) -> str`
  - Label files named `pack-07.json`:

```json
{"pack": 7, "writer": "w3", "messages": [
  {"id": "b-012", "message": "...", "answers": [{"is_request": true, "data": {"...": "..."}}]}
]}
```

**How you use the page:** double-click `label.html`, choose a pack, enter the writer's code, and paste the whole WhatsApp reply. The page splits it into 20 messages. For each one it shows the message and that business's empty form. Then you download the file.

**Why these choices**
- **A web page, not JSON or a spreadsheet.** Typing JSON by hand 360 times invites mistakes. Spreadsheets remove the first zero from phone numbers. A second labeller can also use a page without installing anything.
- **It works offline.** The messages never leave your computer.
- **You fill in only the fields.** Status and `missing` follow from which required fields are empty, so code works them out and can't disagree with you.
- **The page hides the card.** Otherwise you'd label what the writer was told, not what they wrote.

**Rules for `data/LABELLING.md`**

| Situation | Rule |
|---|---|
| Where the answer comes from | Only the message. If it isn't there, leave the field empty |
| Which words to copy | The shortest part that still says it fully. Drop "ko", "se", "ke liye", "mein" and "par" at the ends. Keep titles: "Dr Sana" |
| Day and time | If the list has both fields, split them: "kal" and "shaam". If it has one, keep them together: "kal shaam" |
| Numbers | Use digits: "derh" is 1.5. If the field names a unit, convert to it: "500 gram" in `weight_kg` is 0.5 |
| A range for a budget, such as "budget 5 ya 6 hazar" | Add two fair answers, 5000 and 6000. A rough budget is still useful, so empty is wrong |
| A range for any other number, such as "2 ya 3 burger" | Leave it empty. The meaning is clear, but the business needs one exact figure |
| Two options in a text field, such as "kal ya parson" for a day | Copy the whole phrase, because a text field can hold both |
| No quantity, such as "burger bhej dein" | Empty. "ek burger" is 1 |
| Vague words, such as "wohi address" or "mujhe" for a name | Unclear, so leave it empty |
| A choice that matches no option | Leave it empty |
| Customer changes their mind | Use the final version |
| A question about a job they want, such as "screen change ka kitna?" | It's a request |
| A general question, such as "kab tak khule hain?" | Not a request |
| Two fair answers | Add both. Use this only if two careful people could disagree, not because you're unsure of the rule |

- [ ] **Step 1: Write the failing Python tests**

```python
def test_the_page_is_up_to_date():
    assert Path("label.html").read_text(encoding="utf-8") == build_page(CARDS, Path("schemas"))

def test_the_page_works_offline_and_hides_the_card():
    page = build_page(CARDS, Path("schemas"))
    assert "http://" not in page and "https://" not in page
    assert CARDS[0].situation not in page and "missing_details" not in page
```

- [ ] **Step 2: Write the failing browser check** in `tests/browser/label_page.js` with Playwright. It isn't part of `pytest`, so you don't need a browser tool installed. It must confirm:
  - A reply numbered 1 to 20 gives 20 messages, and an extra line without a number joins the message above it.
  - A reply missing number 7 is refused, and the page names 7.
  - Text that isn't in the message shows a warning beside the field.
  - After reloading halfway, every entered value is still there.
  - A downloaded file can be opened again and continued.
  - Phone "0300 0000417" keeps its first zero in the file, and empty fields are `null`.
  - Download is blocked until every message is marked as done.
- [ ] **Step 3: Run both.** Expected: fail because the page doesn't exist.
- [ ] **Step 4: Write the guide, the template and `build_page`.** The page saves to the browser's storage after every change.
- [ ] **Step 5: Run both again.** Expected: pass. Check it at phone width too. **Commit** with message `Add labelling guide and page`.

---

### Task 4: Build, compare and lock

**In simple terms:** check every label file, join them into the test sets, then seal them.

**Files:**
- Create: `src/testset.py`, `tests/test_testset.py`, `.gitattributes`
- Modify: `README.md`

**Interfaces:**
- Consumes: `load_cards`, `find_schema`, `label_problems`, `score_message`, `score_margin`
- Produces:
  - `complete_answer(schema: dict, data: dict, is_request: bool) -> dict`: adds status, `missing` and a simple question
  - `read_labels(path: Path, cards: list[Card], schemas: Path) -> list[dict]`: rows in the stage 1 format, plus `writer` and `kind`. Raises `ValueError`
  - `agreement(first: list[dict], second: list[dict], schemas: Path) -> dict`: `{"count", "total", "rate", "margin"}`
  - `lock(root: Path) -> None` and `changed_files(root: Path) -> list[str]`
  - Commands: `python src/testset.py build`, `agreement` and `lock`
- Files: labels in `data/labels/`, the second person's in `data/second_labels/`. Output is `data/dev.jsonl`, `data/test_a.jsonl`, `data/test_b.jsonl`, `data/test_c.jsonl` and `data/fingerprints.json`.

**Why these choices**
- **A fingerprint (SHA-256) is a short code worked out from a file.** Change one letter and the code changes. Saving it in Git before training proves the test wasn't adjusted later.
- **Field lists are fingerprinted too.** Changing a test field list changes the test.
- **Agreement uses our own scorer.** We mark the second person's answers against yours, as if they were a model. This also estimates the ceiling: if two careful people agree 90% of the time, a model at 88% is doing very well.
- **Agreement is measured before you discuss differences.** Afterwards, fix real mistakes, or accept both answers if both are fair.
- **The question text is a simple template**, because it isn't scored. The write-up must say so.

- [ ] **Step 1: Write the failing tests.** `pack(...)` writes a valid 20-message label file for invented training-type cards, with changes passed in. `FOOD` and `REPAIR` come from stage 1.

```python
def test_status_and_missing_are_worked_out():
    data = {"device": "mobile", "problem": None, "budget": None, "phone": None}
    answer = complete_answer(REPAIR, data, is_request=True)
    assert answer["status"] == "needs_info"
    assert answer["missing"] == ["problem", "phone"]         # not budget, which is optional
    assert answer["question"]
    assert complete_answer(REPAIR, dict.fromkeys(REPAIR), is_request=False) == {
        "status": "not_a_request", "data": dict.fromkeys(REPAIR), "missing": [], "question": None}

@pytest.mark.parametrize("change, named", [
    ({"drop_last": True}, "a-020"),                          # half labelled
    ({"pack": 99}, "99"),                                    # no such pack
    ({"writer": "Ali"}, "writer"),                           # a name, not a code
    ({"message": "mera number 0321 4567890 hai"}, "a-001.*phone number"),  # looks real
    ({"message": "mera number +92 321 4567890"}, "a-001.*phone number"),
    ({"device": "laptop"}, "a-001"),                         # not in the message
    ({"repeat_message": True}, "a-002"),                     # same request twice
])
def test_bad_label_files_are_refused(tmp_path, change, named):
    with pytest.raises(ValueError, match=named):
        read_labels(pack(tmp_path, **change), PACK_CARDS, SCHEMAS)

def test_agreement_counts_whole_answers():
    second = copy.deepcopy(FIRST)                            # 20 rows
    second[0]["accepted"][0]["data"]["device"] = "phone"
    result = agreement(FIRST, second, SCHEMAS)
    assert (result["count"], result["total"]) == (19, 20)

def test_locking_notices_any_change(locked_project):
    assert changed_files(locked_project) == []
    path = locked_project / "data" / "test_b.jsonl"
    path.write_bytes(path.read_bytes() + b" ")
    assert changed_files(locked_project) == ["data/test_b.jsonl"]

def test_locking_needs_five_writers_and_happens_once(locked_project, four_writer_project):
    with pytest.raises(ValueError, match="five"):
        lock(four_writer_project)
    with pytest.raises(ValueError, match="already locked"):
        lock(locked_project)

def test_the_real_test_sets_are_unchanged():
    if not Path("data/fingerprints.json").exists():
        pytest.skip("not locked yet")
    assert changed_files(Path(".")) == []
```

- [ ] **Step 2: Run** `pytest tests/test_testset.py -q`. Expected: fails because `testset` doesn't exist.
- [ ] **Step 3: Write `src/testset.py`.**
  - A number with 10 or more digits, ignoring spaces and dashes, must contain `0000`.
  - `build` needs every development, B and C pack. Test A may be short, and `build` prints how many messages it has.
  - `agreement` saves `results/agreement.json` and refuses to overwrite it. Otherwise, running it again after you correct labels would show a falsely high number.
  - `build` refuses a writer with more than 3 packs. `lock` refuses fewer than five writers across the final test sets.
  - `lock` covers `test_a`, `test_b`, `test_c` and everything in `schemas/test/`, plus the six training field lists that Tests A and C use.
  - `.gitattributes` turns off line-ending changes for `data/` and `schemas/`.
- [ ] **Step 4: Run** `pytest -q`. Expected: all pass, one skipped.
- [ ] **Step 5: Update `README.md`** and **commit** with message `Add test set building, agreement and locking`.

---

## Your part: collecting and labelling

Do these in order, after Tasks 1 to 4.

- [ ] **1. Check the cards.** Read all 18 packs. Fix anything that sounds wrong for Pakistan.
- [ ] **2. Try it with one pack.** Send pack 1 to one person and label it. If the cards or rules confuse either of you, we fix them now, while it's cheap.
- [ ] **3. Collect the rest.** Send packs 2 to 13 first, then 14 to 18. If you run out of people, Test A is the one that shrinks.
- [ ] **4. Keep names private.** Record who is `w1` or `w2`, and their "I agree" replies, somewhere private. Never put them in this repository.
- [ ] **5. Label every pack.** Back up the downloaded files somewhere private. Don't upload packs 4 to 18 to GitHub yet.
- [ ] **6. Get a second labeller.** Give them `label.html`, the labelling guide, and the replies for packs 6, 11 and 16. That's 60 messages. They must not see your answers. If Test A was cut, use pack 9 instead of 16.
- [ ] **7. Measure agreement, then discuss the differences** and correct your labels.
- [ ] **8. Build and lock.** Upload all the files together and commit them with their fingerprints.

## Stage 2 is done when

- `build` and `lock` finish without errors, and `pytest -q` passes with nothing skipped.
- Agreement between the two labellers is saved in `results/agreement.json`.
- At least five people wrote the final test messages.
- 360 messages are locked, or at least 260 if Test A had to be cut.

## Left for later

- More field lists for the training types, and removing training messages too similar to the test: stage 4
- Scores for each kind of hard case in Test C: stage 6. The `kind` is saved now so this is possible

## Interview questions this stage prepares you for

**Why not generate the test with AI?** The training messages are generated. A generated test would share their style, so a high score might only show that the model learned the generator's habits.

**How do you know the test wasn't adjusted to help your model?** Its fingerprints were in Git before training. If any locked file changes, a test fails.

**How reliable are your labels?** A second person labelled 60 messages without seeing mine. I report how often our whole answers matched.

**Why not use Cohen's kappa for agreement?** Kappa corrects for lucky guesses between a few fixed labels. Most of our fields are free text, where matching by luck is very unlikely.

**Did the AI assistant see the test?** It wrote the situations, so it knew the facts. It didn't write the messages, and the final test messages were kept away from it while the training data was built.

**What are the test's weak points?** There are only three unseen business types, the writers are people I know, and they were acting out situations. Real customers may write differently.
