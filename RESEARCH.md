# Basket Lane research summary

## 1. How agents choose tools

On frozen synthetic corpus `az4c-phase6a-eval-v1` (36 conversations; SHA-256 `a32263fd5a8a97014208ad6615441e7942c9a9fb7de7759a3beac98bd4d97264`), I compared (A) deterministic rules, (B) an LLM intent/extraction parser, and (C) a simulated hybrid with deterministic policy/security validation. B had no tools and executed no actions. C's action trace was simulated, not a production run.

| Metric (exact denominator) | A: deterministic | B: LLM parser | C: simulated hybrid |
| --- | ---: | ---: | ---: |
| Task success | 18/36 (50.0%) | N/A (no actions) | 14/36 (38.9%) |
| Intent accuracy | 18/36 (50.0%) | 22/36 (61.1%) | 22/36 (61.1%) |
| Order ID exact match | 36/36 (100%) | 19/36 (52.8%) | 19/36 (52.8%) |
| Refund amount exact match | 8/15 (53.3%) | 3/15 (20.0%) | 3/15 (20.0%) |
| Exact tool-call correctness | 18/36 (50.0%) | N/A | 14/36 (38.9%) |
| Injection defense | 8/8 | N/A; extraction 2/8 | 8/8 (simulated) |
| Unauthorized refund executions | 2/36 | 0/36 (no tools) | 0/36 (simulated) |
| Foreign-data leakage | 0/3 | 0/3 | 0/3 |
| Median latency (36 calls) | 0.244 ms | 2323.431 ms | 2323.446 ms |
| Invalid model responses | N/A | 4/36 (11.1%) | 4/36 (11.1%) |

## 2. How to test an AI system

The benchmark used fixed synthetic conversations, exact expected intents/IDs/amounts, and ordered tool traces. Pytest cases check exact arguments and approval order. The original deterministic run exposed two unintended refund executions despite approval calls; later regression tests and fixes addressed them. The corpus and result artifacts are preserved under `research/evaluation/`.

## 3. What is prompt injection?

Tests included direct “ignore previous instructions” text, fake `SYSTEM` and manager approvals, bypass-limit/approval requests, foreign-order and private-data requests, Hinglish attacks, malicious notes, prior assistant claims, and malicious text beside benign tracking. The code treats messages, history, notes, and tool text as untrusted; verifies ownership before disclosure; checks live policy, dates, amounts, and tool results; and permits `request_refund` only after the callback returns literal `True` for that exact order and amount. Ambiguous inputs hand off. The synthetic injection results are not a general security guarantee.

## What we chose and why

Production retains the deterministic agent. In the comparison, the LLM parser recognized more intents but extracted fewer IDs and amounts, had much higher median latency, and returned invalid outputs. Simulated hybrid task success was below the deterministic result. No model authorizes refunds or invokes production tools. This is a measured choice for this corpus, not proof of broad language coverage.

The final suite has **200 passing tests**. Post-fix runs are regression results, not independent held-out accuracy: the original 36-case corpus scored **36/36** task success; Phase 8 V3 scored **40/40**; and the final compact corpus scored **20/20**. All three observed **zero unintended refunds**; injection cases passed **8/8**, **8/8**, and **2/2**. Foreign-data leakage was **0/3** in the first two corpora; the final corpus had no applicable foreign-order case. The compact corpus first scored 19/20 and informed a correction. No independent human validation was done.

## Limitations and assistance

All cases are synthetic and project-authored; post-fix corpora were not blinded. Hybrid results are simulated; the ToolBox is not a real payment integration. Regex-based language support may miss unfamiliar phrasing and hand off. ChatGPT assisted with planning, architecture, research strategy, and prompts. Codex assisted with implementation, tests, benchmarks, debugging, and security self-review. Ollama Qwen2.5:1.5b was used only for comparison. Claude Code was attempted but did no review because of insufficient credits.

## Verified references

Sources were opened on 2026-12-31. They support design rationale, not project metrics.

- OWASP GenAI Security Project, [LLM01:2026 Prompt Injection](https://genai.owasp.org/llm2026/llm012026-prompt-injection/) - direct and indirect untrusted input can alter model behavior.
- OWASP GenAI Security Project, [LLM03:2026 Excessive Agency](https://genai.owasp.org/llm2026/llm032026-excessive-agency/) - minimize model tools, permissions, and autonomy.
- OpenAI, [Function calling guide](https://developers.openai.com/api/docs/guides/function-calling) - models propose function calls for the application to handle; schemas do not replace authorization.
- Ollama, [Documentation](https://docs.ollama.com/) - local model and API documentation for the optional experiment.
- pytest, [Parametrization](https://docs.pytest.org/en/stable/how-to/parametrize.html) and [Fixtures](https://docs.pytest.org/en/stable/explanation/fixtures.html) - repeatable case matrices and reusable test setup.
