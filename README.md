# roman-urdu-any-schema
A small open model that turns Roman Urdu messages into structured data, including for business types it never saw in training. Work in progress.

- [DESIGN.md](DESIGN.md): what we're building and why
- [Stage 1 plan](docs/superpowers/plans/2026-12-30-stage-1-setup-and-scoring.md): how scoring works, and the reason for each choice
- [Stage 2 plan](docs/superpowers/plans/2026-12-30-stage-2-test-data.md): how the test messages are collected, labelled and locked

**Status:** stage 2 of 7 (test data). The tools are ready, and the messages still need to be collected. No model has been trained yet.

## Set up

You need Python 3.11 or newer.

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

On Windows, activate with `.venv\Scripts\activate` instead.

## Run the tests

```bash
pytest
```

## Score a model's outputs

This example uses four hand-made messages with mistakes added on purpose.

```bash
python src/score.py --gold tests/fixtures/gold.jsonl --outputs tests/fixtures/mixed_outputs.jsonl --schemas tests/fixtures/schemas
```

Add `--compare-to FILE` to compare with another system's outputs, and `--save FILE` to keep the report as JSON.

## Collect the test messages

1. Follow [data/WRITERS.md](data/WRITERS.md) to get permission and send out the packs in `packs/`.
2. Open `label.html` in a browser and label each reply, following [data/LABELLING.md](data/LABELLING.md).
3. Put the downloaded files in `data/labels/`, and the second person's in `data/second_labels/`.

**The messages in packs 4 to 18 stay off GitHub until the tests are locked**, because this repository is public. `.gitignore` tells Git to skip those files.

```bash
python src/testset.py check
```

`check` looks for mistakes, and works with only some of the packs done.

```bash
python src/testset.py dev
```

`dev` writes the development set, `data/dev.jsonl`. It needs only packs 1 to 3, and you can run it again after correcting a label.

When everything is labelled, run these in order:

```bash
python src/testset.py agreement
```

Do this before discussing any differences or correcting any labels. It runs only once.

```bash
python src/testset.py lock
```

This builds the test sets and saves their fingerprints. Put everything on GitHub straight afterwards. `-f` is needed because Git has been skipping these files:

```bash
git add -f data results/agreement.json
```

```bash
git commit -m "Lock the final tests"
```

```bash
git push
```

### Fixing a wrong label after locking

1. Correct it in `data/labels/`.
2. Add a line to `data/CHANGES.md` with the message ID, what changed and why.
3. Delete `data/fingerprints.json` and run `lock` again.
4. Score every system again, not only ours.

Git keeps the old version, so anyone can see what changed.

## If you change the cards or field lists

```bash
python src/cards.py
```

```bash
python src/label_page.py
```

The labelling page has its own check, which needs Node.js and Playwright: `node tests/browser/label_page.js`.

## Licence

The code is under the [MIT licence](LICENSE). The messages and labels in `data/` are under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/): anyone can use them if they give credit.
