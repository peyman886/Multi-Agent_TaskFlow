# local-models

Is the newer Qwen3.5-9B (llama.cpp, grammar-constrained JSON) a better crew model than Qwen3-8B (Ollama) on an 8 GB laptop GPU, and is it fast enough?


| arm | runs | solve rate (95% CI) | pass@k issues | L1 | L2 | L3 | L4 | median tokens | cost $ | median s |
|---|---|---|---|---|---|---|---|---|---|---|
| team@local-qwen35-9b | 21 | 0.57 (0.37–0.76) | 5/7 | 1.00 | 0.95 | 0.81 | 0.57 | 78093 | 0.0000 | 261.2 |

Level matrix (levels per repetition, 4 = hidden tests pass):

| arm | #1 | #2 | #3 | #4 | #5 | #6 | #7 |
|---|---|---|---|---|---|---|---|
| team@local-qwen35-9b | 2,4,2 | 4,4,4 | 3,3,3 | 1,4,4 | 4,4,4 | 4,4,4 | 3,2,3 |
