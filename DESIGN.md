# Roman Urdu extractor: design

Status: draft for your approval. Written 30 December 2026.

## 1. What we're building and why

One small open model that reads a customer message in Roman Urdu mixed with English, plus a list of the fields a business needs. It fills in those fields, or asks a short question when something is missing or unclear.

The model must work for **types of business it never saw in training**. That is the main claim of the project, and what separates it from existing work.

**Purpose:** a portfolio project for AI and ML engineer roles that shows data work, fine-tuning, careful testing and a working demo.

### Example

Fields for a clinic (a business type the model is never trained on):

```json
{
  "patient": {"type": "text", "required": true},
  "doctor": {"type": "text", "required": true},
  "day": {"type": "text", "required": true},
  "time": {"type": "text", "required": false},
  "phone": {"type": "text", "required": true}
}
```

Message:

> salam, kal shaam ko Dr Sana se appointment chahiye ammi ke liye

Output:

```json
{
  "status": "needs_info",
  "data": {
    "patient": "ammi",
    "doctor": "Dr Sana",
    "day": "kal",
    "time": "shaam",
    "phone": null
  },
  "missing": ["phone"],
  "question": "Apna phone number bata dein?"
}
```

## 2. Decisions so far

**You decided:**
- Zero budget
- Roman Urdu extraction that handles unseen business types
- Coding in Claude Code

**My proposals:** everything else in this document. Change anything you disagree with.

## 3. Approaches considered

| Approach | Trade-off | Decision |
|---|---|---|
| A. One model per business type | Simplest, but several projects already do it | Rejected |
| **B. One model that reads the field list at run time** | Needs more varied training data, but makes a stronger claim | **Chosen** |
| C. No training, only prompting and forced-valid JSON | Cheapest, but shows less skill | Kept as a baseline to beat |

## 4. Goals and limits

**Goals**
1. Raise accuracy on unseen business types compared with the same model untrained.
2. Show how close it gets to a much larger open model, and at what speed and memory use.
3. Avoid inventing values the customer never gave.
4. Publish the code, data, model, results and demo.

**Not in the first version**
- Urdu script, voice notes or images
- Multi-turn conversations, prices, stock or payments
- Connecting to real WhatsApp accounts

**What would make this a failure even if it runs**
- A test set that looks like the training data
- Results only on familiar business types
- Claims you can't explain in an interview

## 5. Input and output rules

**Field types:** `text`, `number`, `choice` (from a given list) and `list` (repeated items, such as products in an order).

| Situation | Rule |
|---|---|
| Text value | Copy it as written in the message. Don't translate or correct it |
| Day or time | Copy it as written ("kal", "shaam"). Turning it into a date is the app's job |
| Number | Convert to digits: "dhai sau" is 250, "derh" is 1.5, "15 hazar" is 15000 |
| Choice | Return the matching option from the list |
| Not mentioned | Return `null`. Never guess |
| Customer changes their mind | Use the final version |

**Status** is one of:
- `complete`: every required field is filled
- `needs_info`: a required field is missing or unclear. List it in `missing` and ask one question
- `not_a_request`: a greeting, spam or unrelated message. All fields are `null`

A missing optional field never triggers a question.

## 6. Business types

This split is the heart of the experiment.

| Use | Types |
|---|---|
| Training (6) | Food orders, phone and appliance repair, tailoring, grocery, shop ledger, online clothing |
| Development (1, unseen) | Home services such as plumbers and electricians |
| Final test (3, unseen) | Clinic, courier, salon |

The development type is for making choices while building. **The three final test types stay untouched until the end.** Tuning against them would undo the main claim.

Each unseen type has two field lists with different names and different required fields. The final test therefore covers six field lists the model has never seen, not three.

## 7. Data

### Test data: written by people, before any training

| Set | Messages | Purpose |
|---|---|---|
| Development, unseen type | 60 | Everyday decisions |
| Test A: familiar types | 100 | Does it work at all? |
| **Test B: unseen types** | **150 (50 each)** | **Main result** |
| Test C: hard cases | 50 | Changed minds, missing details, heavy typos, unrelated messages. Half familiar types, half unseen |

In the other three sets, about 25% of messages miss a required detail and 10% aren't requests.

- Ask at least five people to write messages, so the test isn't only your own style.
- Give writers a situation, not a sample message, so they don't copy its wording.
- Ask a second person to label 50 of them separately. Report how often you agree.
- Where two answers are both fair, record both as accepted.
- Save a fingerprint (hash) of the test files in Git before training starts.
- Keep Tests A, B and C off GitHub until they are locked, because the repository is public.
- Nobody writes more than 60 messages. The project owner writes development messages only.
- If a label turns out to be wrong after locking, fix it, log it in `data/CHANGES.md`, and re-score every system.
- The labelling rules are in `data/LABELLING.md`.

### Training data: about 6,000 generated messages

1. Write three or more field lists for each training type, with different names, order and required fields. This teaches the model to read the list rather than memorise it.
2. Generate the correct answer first, using code.
3. Have a large open model write a natural message for that answer.
4. Automatically reject messages where a value is missing or changed.
5. Read 200 by hand. If more than 5% are wrong, fix the generator and repeat.
6. Remove anything too similar to a test message.

Include about 25% with missing details and 10% unrelated messages.

### Privacy
- Get clear permission from everyone who contributes, including permission to publish under CC BY 4.0. Adults only.
- Never publish a contributor's name. Messages are marked with a code, such as `w3`.
- Use invented names, numbers and addresses.
- For the clinic, use invented situations only. Never collect real patient messages.
- Don't send contributed messages to free AI services that may use them for training.

## 8. Models

| Role | First choice | Reason |
|---|---|---|
| Model to train | Qwen3-1.7B | Munshi and the tailor project use it, so comparisons are fairer |
| Second training run | Qwen3.5-2B | Checks whether a newer base helps. Only if time allows |
| Large model for comparison | Qwen3.5-27B, compressed to 4-bit (16.7 GB) | Fits across Kaggle's two GPUs, using 17.7 GB in a trial on 31 December 2026. The official 4-bit version is 30.3 GB, too big to leave room for working |
| Message writer | A large Gemma 4 model | A different family from the comparison model, so neither has an unfair link to the data |

All were listed as Apache 2.0 when checked. Confirm on each official model page before use, because the published model depends on it.

**Running models:** llama.cpp runs all five systems, so differences come from the models and not the software. Training still uses Transformers, so a trained model needs one extra conversion step. The small models run at 8-bit and the large one at 4-bit. The exact files and versions are in `src/predict.py`.

**Prompt:** we try at most three versions of the instructions on the development set, and log each one in `results/stage3/prompts.md`. All five systems then use the winner. Models don't think aloud and always pick their most likely answer, so results can be repeated.

**Training method:** LoRA, with learning applied only to the answer and not the prompt. Save progress regularly so a stopped Kaggle session loses little.

## 9. Testing

**Main score:** exact match on Test B, meaning every field and the status are right.

**Other scores**
- Accuracy per field
- **Invented values:** how often a field that should be empty gets filled
- Missing fields: how many it catches, and how many it flags wrongly
- Valid JSON rate
- Seconds per message and memory used, on the same machine

**Systems to compare**

| System | What it tells us |
|---|---|
| Small model, untrained | Starting point |
| Small model, untrained, with examples in the prompt | Whether training was needed |
| Small model trained on **one** field list per type | Whether varied lists matter |
| **Small model trained on varied field lists** | Our model |
| Large model, untrained, with the same examples | The target to approach |

The examples come from training business types only. All five use forced-valid JSON, so the comparison is about understanding and not formatting. The question to the customer can be at most 150 characters: in a trial, the untrained small model got stuck repeating one word and lost its whole reply. The two trained versions use the same number of training messages.

Existing projects are compared only on the business type each was built for. Testing them on others would be unfair.

**How sure can we be?** With 150 messages, a score near 70% has a margin of roughly plus or minus 7 points. Report that margin. Claim an improvement only if the margin on the difference excludes zero. With 50 messages per type the margin is about 13 points, so treat per-type results as hints.

### Targets (proposals, not predictions)
- At least 20 points better than the untrained small model on Test B
- Within 10 points of the large model on Test B
- Invented values in at most 5% of fields that should be empty

If a target is missed, publish the result anyway with an analysis of why.

## 10. Stages

Each stage ends with something you can show. I've left out dates because I don't know your weekly hours.

| Stage | Done when |
|---|---|
| 1. Setup and scoring | Scoring code passes its tests on hand-made right and wrong answers |
| 2. Test data | 360 messages written, labelled and locked |
| 3. Starting scores | Untrained small and large models scored on the development set |
| 4. Small trial | Trained on 500 messages and scored on the development set |
| 5. Full training | Both trained versions finished |
| 6. Final test | All five systems run once on Tests A, B and C |
| 7. Release | Model, data, demo, video and write-up published |

**Decision points**

With only 60 development messages these are warnings, not proof: a score of 70% could really be anywhere from 57% to 80%.
- **After stage 3:** if the untrained small model is already within 5 points of the large one, the task is too easy. Make the messages and field lists harder.
- **After stage 3:** if the large model scores below 50%, check the labels and rules before blaming the models.
- **After stage 4:** if there is no improvement on the development set, fix the data before spending more GPU time.

## 11. Demo

A simple page where a visitor:
1. Picks a business type **or types their own field list**
2. Enters a message
3. Sees the trained and untrained models side by side

Letting people invent their own business is the strongest moment of the demo.

Free hosting is unreliable, so also publish a short video and a small version that runs on a laptop. Shrinking the model can cost accuracy (it did for the tailor project), so score the small version too.

## 12. Project layout

```text
roman-urdu-extractor/
  README.md
  DESIGN.md             this file
  schemas/              field lists: train, dev, test
  data/                 messages and answers, plus test fingerprints
  src/
    generate.py         makes training messages
    validate.py         rejects bad ones
    train.py            LoRA training
    prompt.py           the instructions and examples every model gets
    predict.py          runs any model
    score.py            all scores and margins
    report.py           compares the systems and lists their mistakes
  notebooks/kaggle.ipynb   thin wrapper that calls src/
  demo/app.py
  tests/
  results/              saved outputs from every run
```

**Tools:** Python, llama.cpp to run models (it also forces valid JSON), Hugging Face Transformers, PEFT and TRL to train them, pytest and Gradio.

**Who does what**
- **Claude Code:** code, tests, scoring and documentation
- **Kaggle:** anything that needs a GPU
- **You:** collect and label test messages, approve decisions, read the model's mistakes, and be able to explain every choice

## 13. Existing work

| Project | What it does | Why ours differs |
|---|---|---|
| [parchi](https://github.com/hassaanop-commits/parchi) | Orders to structured data, asks for missing details | Built for cash-on-delivery orders |
| [Repair ticket extractor](https://github.com/Waheediqbal-developer/roman-urdu-ticket-extractor) | Repair messages to JSON, trained on Kaggle | Repair shops only |
| [Munshi](https://huggingface.co/wadeedkhan1/munshi-qwen3-1.7b-gguf) | Shop ledger entries. 68% on 50 real messages | Ledger entries only |
| [Tailor work orders](https://github.com/junaiddshaukat/finetune-anywhere/pull/4) | 29/30 on familiar messages, 18/30 on unfamiliar ones | Tailoring only. Shows the gap we target |
| [GenSIE 2026 paper](https://ceur-ws.org/Vol-4273/GenSIE2026_paper5.pdf) | Unseen field lists with small models | Spanish. A useful source of methods |
| [RUTool](https://github.com/amarabdulrehman/Roman-Urdu-Benchmark) | Tests AI actions on Roman Urdu requests | A benchmark, had no results when checked. The link gave "not found" on 30 December 2026 |
| [Daakiya](https://github.com/mufeezhanif/daakiya) | Courier bookings. 71.4% on 28 human-written messages | Courier orders only. We can compare on courier |
| [Roman Urdu tool caller](https://huggingface.co/bilalnadeem614/roman-urdu-tool-caller-gguf) | Commands to six fixed tools. 21 to 27 out of 40 across three training runs | None of its tools were held back as unseen |

No Roman Urdu project handling unseen field lists was found, but the search wasn't exhaustive. Searched again on 30 December 2026, before stage 2, with the same result. **Search once more before release.**

## 14. Main risks

| Risk | Response |
|---|---|
| Not enough people to write messages | Start asking in stage 1. Cut Test A before Test B |
| Generated messages sound unnatural | Compare them with the development messages and fix the prompt |
| Model learns business types, not field lists | Use varied lists, and measure it with the one-list version |
| Someone publishes this first | Release the test set early, once it's locked |
| One training run is lucky | Train the main model three times if GPU time allows, and report the spread |
| Kaggle limits change | Save progress often and keep the training script independent of Kaggle |

## 15. CV line

> Built a small Roman Urdu extraction model that handles business types it never saw in training, raising exact-match accuracy from X% to Y% on a human-written test set, at Z times less memory than a 27B model.

Fill in X, Y and Z only from saved results.

## 16. Still open

1. Your Python and model-training experience
2. Hours per week, and any deadline
3. Your computer's memory and graphics card
4. How many people could help write messages

These change the pace and the amount of explanation, not the design.
