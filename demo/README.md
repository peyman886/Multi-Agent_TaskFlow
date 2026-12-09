# Demo

Everything here is real output of PR Crew; nothing was staged for the demo.

## 1. Automation: a labelled GitHub issue becomes a pull request

1. [Issue #3](https://github.com/peyman886/Multi-Agent_TaskFlow/issues/3) holds the text of ISSUE-02 (the cache
   returns stale outputs when task params or upstream outputs change).
2. Adding the label `crew-fix` started the GitHub Action
   ([run 48212101735](https://github.com/peyman886/Multi-Agent_TaskFlow/actions/runs/48212101735)). The team ran
   on DeepSeek V4.1 Flash (AvalAI), and the job took 1 min 54 s.
3. The crew opened [PR #4](https://github.com/peyman886/Multi-Agent_TaskFlow/pull/4), labelled `pr-crew`, and
   commented on the issue: status `published`, 70,527 tokens, $0.016.
4. Scored afterwards by the oracle, the PR's diff passes the 3 hidden tests of ISSUE-02 (L4). Merging is left to
   a human.

## 2. A real PR after human approval, from the command line

[PR #2](https://github.com/peyman886/Multi-Agent_TaskFlow/pull/2) fixes GitHub issue #1 (ISSUE-01). The run
paused at LangGraph's `interrupt()`, showed the branch, title and diff stats, and pushed only after a human
answered "yes". It used the free OpenRouter model (Nemotron 3 Ultra) because the first AvalAI key did not work.
Our review of it: L4 and green CI, but the patch makes `default_retries` ineffective. The hidden tests do not
cover that case, which is why merging stays with a human.

## 3. One run in the terminal

[`cli-run-issue-02-haiku.txt`](cli-run-issue-02-haiku.txt) is the console output of one run on Claude Haiku 5.5:
7 LLM calls, 12 tool calls, 60 s, $0.0074, and the oracle's verdict (L4, hidden tests 3/3). Local paths are
replaced with `.`.

## 4. The dashboard

[`dashboard.gif`](dashboard.gif) walks through the static dashboard (`web/`): the overview with local and API
results, one experiment, one run's trace, and the Persian docs written for the oral exam. To run it yourself:

```bash
uv run crew web-data                               # export runs and experiments to web/data
cd web && pnpm install --frozen-lockfile && pnpm build && cd ..
python -m http.server 3100 -d web/out              # open http://localhost:3100
```

Every run is also in [`../traces/`](../traces) (trace, MCP audit log, patch, PR text, oracle result), and the
Phoenix spans are in `traces/phoenix_spans.jsonl.gz`.
