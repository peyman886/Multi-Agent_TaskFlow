# api-crew

Does the team structure still pay off when the model is strong, or does a single capable agent catch up?


| arm | runs | solve rate (95% CI) | pass@k issues | L1 | L2 | L3 | L4 | median tokens | cost $ | median s |
|---|---|---|---|---|---|---|---|---|---|---|
| team@avalai-deepseek-flash | 21 | 0.95 (0.77–0.99) | 7/7 | 1.00 | 1.00 | 1.00 | 0.95 | 108662 | 0.5642 | 130.4 |
| solo@avalai-deepseek-flash | 21 | 0.05 (0.01–0.23) | 1/7 | 0.05 | 0.05 | 0.05 | 0.05 | 197995 | 0.6756 | 51.2 |
| solo-wide@avalai-deepseek-flash | 21 | 0.90 (0.71–0.97) | 7/7 | 0.90 | 0.90 | 0.90 | 0.90 | 369824 | 0.9725 | 73.4 |

Level matrix (levels per repetition, 4 = hidden tests pass):

| arm | #1 | #2 | #3 | #4 | #5 | #6 | #7 |
|---|---|---|---|---|---|---|---|
| team@avalai-deepseek-flash | 4,4,4 | 4,4,4 | 3,4,4 | 4,4,4 | 4,4,4 | 4,4,4 | 4,4,4 |
| solo@avalai-deepseek-flash | 0,0,0 | 0,0,0 | 0,0,0 | 0,0,0 | 0,0,4 | 0,0,0 | 0,0,0 |
| solo-wide@avalai-deepseek-flash | 4,4,4 | 4,4,4 | 4,4,4 | 4,4,4 | 4,4,4 | 4,4,4 | 4,0,0 |
