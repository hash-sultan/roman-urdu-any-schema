# Prompt tries

We allow at most three versions of the instructions in `src/prompt.py`. With more, one of them could fit the 60 development messages by luck. We keep the version with the best average exact match over `small_examples` and `large_examples`, and all five systems then use it.

| Try | Prompt instructions | What changed, and why | `small_examples` | `large_examples` | Average |
|---|---|---|---|---|---|
| 1 | `f4821f49c4aa` | First version | not run yet | not run yet | |

The code in the second column is shown at the top of the results page.
