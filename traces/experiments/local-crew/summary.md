# local-crew

On a small local model, does splitting the work into specialised roles (and giving them the code graph) solve more issues than one agent with every tool — and what does it cost in tokens and time?


| arm | runs | solve rate (95% CI) | pass@k issues | L1 | L2 | L3 | L4 | median tokens | cost $ | median s |
|---|---|---|---|---|---|---|---|---|---|---|
| team@local-qwen3-8b | 16 | 0.56 (0.33–0.77) | 4/7 | 1.00 | 0.75 | 0.69 | 0.56 | 57032 | 0.0000 | 173.7 |
| team-nograph@local-qwen3-8b | 16 | 0.38 (0.18–0.61) | 3/7 | 1.00 | 0.88 | 0.50 | 0.38 | 46054 | 0.0000 | 216.6 |
| solo@local-qwen3-8b | 16 | 0.12 (0.04–0.36) | 1/7 | 0.75 | 0.75 | 0.44 | 0.12 | 79105 | 0.0000 | 88.4 |

Level matrix (levels per repetition, 4 = hidden tests pass):

| arm | #1 | #2 | #3 | #4 | #5 | #6 | #7 |
|---|---|---|---|---|---|---|---|
| team@local-qwen3-8b | 4,3,4 | 4,4,4 | 1,3 | 4,4 | 4,4 | 1,1 | 1,2 |
| team-nograph@local-qwen3-8b | 4,4,2 | 4,4,4 | 1,1 | 4,2 | 3,3 | 2,2 | 2,2 |
| solo@local-qwen3-8b | 4,2,4 | 2,2,3 | 3,2 | 0,2 | 0,0 | 3,0 | 3,3 |
