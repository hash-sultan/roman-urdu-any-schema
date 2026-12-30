# Working on this project

Read [DESIGN.md](DESIGN.md) first. The plan for each stage is in `docs/superpowers/plans/`.

The owner is learning and must be able to defend every choice in interviews. Explain choices in simple terms.

## Keep the final tests untouched

The main claim is that the model works on business types it never saw. These rules protect it:

- Don't open, print or search `data/test_a.jsonl`, `data/test_b.jsonl` or `data/test_c.jsonl`, or the label files for packs 4 to 18. Only run `src/score.py` and `src/testset.py` on them.
- Never use clinic, courier or salon in a prompt, in training data or in an example. This includes the clinic example in DESIGN.md.
- Use the development set for every choice made while building.
- Don't change a file listed in `data/fingerprints.json`. To fix a wrong label, follow the rule in section 7 of DESIGN.md.

## Privacy

This repository is public. Never add a contributor's name, contact details or permission reply.

## Tests

Run `pytest` before every commit.
