# hybrid

Can the cheap, private local model do the easy roles without losing quality, and how much API cost does that save compared with the full-API team?


| arm | runs | solve rate (95% CI) | pass@k issues | L1 | L2 | L3 | L4 | median tokens | cost $ | median s |
|---|---|---|---|---|---|---|---|---|---|---|
| hybrid@avalai-deepseek-flash | 21 | 0.76 (0.55–0.89) | 7/7 | 1.00 | 1.00 | 0.90 | 0.76 | 96176 | 0.4197 | 204.6 |

Level matrix (levels per repetition, 4 = hidden tests pass):

| arm | #1 | #2 | #3 | #4 | #5 | #6 | #7 |
|---|---|---|---|---|---|---|---|
| hybrid@avalai-deepseek-flash | 2,2,4 | 4,4,4 | 3,4,3 | 4,4,4 | 4,4,4 | 4,4,4 | 3,4,4 |
