# roman-urdu-any-schema
A small open model that turns Roman Urdu messages into structured data, including for business types it never saw in training. Work in progress.

- [DESIGN.md](DESIGN.md): what we're building and why
- [Stage 1 plan](docs/superpowers/plans/2026-12-30-stage-1-setup-and-scoring.md): how scoring works, and the reason for each choice
- [Stage 2 plan](docs/superpowers/plans/2026-12-30-stage-2-test-data.md): how the test messages are collected, labelled and locked
- [Stage 3 plan](docs/superpowers/plans/2026-12-30-stage-3-starting-scores.md): how untrained models are measured, and why that comes first

**Status:** stage 3 of 7 (starting scores). The tools for stages 2 and 3 are ready. The test messages still need to be collected, and no model has been scored or trained yet.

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

## Run the models

This measures how well untrained models do. It uses Kaggle's free graphics cards.

1. On [Kaggle](https://www.kaggle.com), create a notebook and import `notebooks/kaggle.ipynb`.
2. In its settings, choose **GPU T4 x2** and turn the internet on.
3. Run everything up to and including section 4. That's a trial on four hand-made messages, and shows whether the large model fits.
4. Once `data/dev.jsonl` is on GitHub, run the whole notebook.
5. Download `stage3.zip` and unzip it in this folder, so the files land in `results/stage3/`.
6. Read every mistake in `results/stage3/mistakes.md`. Sort each one: wrong label, unclear rule, or model error.
7. Add the scores to `results/stage3/prompts.md`.

To try the small model on your own computer, without a graphics card:

```bash
pip install -r requirements-model.txt
```

```bash
python src/predict.py small --gold tests/fixtures/gold.jsonl --schemas tests/fixtures/schemas --folder trial
```

```bash
python src/report.py trial --gold tests/fixtures/gold.jsonl --schemas tests/fixtures/schemas
```

The first command may need a C++ compiler, and the second downloads a 1.8 GB model. If a run stops, repeat the same command and it carries on.

### Changing the prompt

We allow three versions at most.

1. Move the old files from `results/stage3/` into `results/stage3/try-1/`, except `prompts.md`. A run refuses to mix two prompts.
2. Edit `INSTRUCTIONS` in `src/prompt.py`.
3. Run `pytest`. It fails and shows the new prompt's code. Add a line with that code to `results/stage3/prompts.md`.
4. **Put all of this on GitHub.** Kaggle gets the code from there, so without this step it would run the old prompt again.
5. Start a new Kaggle session and run the whole notebook.
6. Check that the results page shows the new code at the top.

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
