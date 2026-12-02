# local-crew

On a small local model, does splitting the work into specialised roles (and giving them the code graph) solve more issues than one agent with every tool — and what does it cost in tokens and time?


| arm | runs | solve rate (95% CI) | pass@k issues | L1 | L2 | L3 | L4 | median tokens | cost $ | median s |
|---|---|---|---|---|---|---|---|---|---|---|
| team@local-qwen3-8b | 21 | 0.43 (0.24–0.63) | 4/7 | 1.00 | 0.76 | 0.62 | 0.43 | 58653 | 0.0000 | 204.9 |
| team-nograph@local-qwen3-8b | 21 | 0.33 (0.17–0.55) | 4/7 | 0.95 | 0.81 | 0.48 | 0.33 | 48345 | 0.0000 | 209.6 |
| solo@local-qwen3-8b | 21 | 0.10 (0.03–0.29) | 1/7 | 0.67 | 0.67 | 0.38 | 0.10 | 85184 | 0.0000 | 90.5 |

Level matrix (levels per repetition, 4 = hidden tests pass):

| arm | #1 | #2 | #3 | #4 | #5 | #6 | #7 |
|---|---|---|---|---|---|---|---|
| team@local-qwen3-8b | 4,3,4 | 4,4,4 | 1,3,3 | 4,4,2 | 4,4,3 | 1,1,1 | 1,2,2 |
| team-nograph@local-qwen3-8b | 4,4,2 | 4,4,4 | 1,1,3 | 4,2,0 | 3,3,4 | 2,2,2 | 2,2,1 |
| solo@local-qwen3-8b | 4,2,4 | 2,2,3 | 3,2,2 | 0,2,0 | 0,0,0 | 3,0,0 | 3,3,3 |
