# roman-urdu-any-schema
A small open model that turns Roman Urdu messages into structured data, including for business types it never saw in training. Work in progress.

- [DESIGN.md](DESIGN.md): what we're building and why
- [Stage 1 plan](docs/superpowers/plans/2026-12-30-stage-1-setup-and-scoring.md): how scoring works, and the reason for each choice

**Status:** stage 1 of 7 (setup and scoring). No model has been trained yet.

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
