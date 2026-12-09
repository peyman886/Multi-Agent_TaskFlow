# api-models

Which API model makes the best crew, and at what cost per solved issue? Does the 27B model of the same family as our local Qwen3.5-9B close the gap, i.e. how much of the local result is model size?


| arm | runs | solve rate (95% CI) | pass@k issues | L1 | L2 | L3 | L4 | median tokens | cost $ | median s |
|---|---|---|---|---|---|---|---|---|---|---|
| team@avalai-claude-haiku | 21 | 0.86 (0.65–0.95) | 7/7 | 0.86 | 0.86 | 0.86 | 0.86 | 57939 | 0.2610 | 69.1 |
| team@avalai-gpt-luna | 21 | 0.90 (0.71–0.97) | 7/7 | 1.00 | 1.00 | 0.90 | 0.90 | 58434 | 0.4035 | 85.0 |
| team@avalai-qwen35-27b | 21 | 0.90 (0.71–0.97) | 7/7 | 1.00 | 1.00 | 1.00 | 0.90 | 78113 | 0.7356 | 116.6 |

Level matrix (levels per repetition, 4 = hidden tests pass):

| arm | #1 | #2 | #3 | #4 | #5 | #6 | #7 |
|---|---|---|---|---|---|---|---|
| team@avalai-claude-haiku | 4,4,4 | 4,4,4 | 4,0,4 | 4,4,4 | 4,4,4 | 4,0,4 | 4,4,0 |
| team@avalai-gpt-luna | 2,2,4 | 4,4,4 | 4,4,4 | 4,4,4 | 4,4,4 | 4,4,4 | 4,4,4 |
| team@avalai-qwen35-27b | 4,4,4 | 4,4,4 | 3,4,3 | 4,4,4 | 4,4,4 | 4,4,4 | 4,4,4 |
