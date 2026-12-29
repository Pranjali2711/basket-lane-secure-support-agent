# Research note (one page)

## 1. How agents choose tools

### Scope and evidence

This is the initial design research for the Basket Lane support agent, completed 2026-12-29. It is a qualitative comparison based on the cited documentation and the repository contract. No candidate has been implemented or benchmarked in this phase; all project-specific performance results are **Pending**. Documentation explains mechanisms and risks, not this assignment's accuracy, runtime, or cost.

### Approach comparison

| Dimension | Deterministic rule-based | LLM-based tool calling | Hybrid: LLM intent recognition, deterministic authorization |
| --- | --- | --- | --- |
| Intent recognition accuracy | Likely strong for explicitly covered phrases; brittle on paraphrase, typo, implicit intent. Project score: **Pending**. | May handle varied phrasing, but model and prompt dependent. Project score: **Pending**. | Expected to broaden interpretation while retaining deterministic handling for known patterns. Project score: **Pending**. |
| English and Hinglish | Requires explicit vocabulary and code-switch coverage; predictable for covered cases. | Potentially broad language coverage, but quality varies by model and dialect. | LLM can propose intent across code-switching; deterministic checks still needed for IDs, amount and action policy. |
| Multi-turn context | Can inspect history with explicit recency/conflict rules; reference resolution can be brittle. | Can use conversational context naturally, with possible inconsistent or incorrect carryover. | LLM proposes context interpretation; code checks provenance, conflicts, and extracted values. |
| Refund safety | Strong when all predicates and approval sequencing are enforced in code. | Weak if model output directly drives refund calls; schema-valid arguments do not establish authorization. | Strong if the model cannot execute refunds and deterministic code validates ownership, policy, amount and human approval. |
| Prompt injection resistance | No model prompt boundary to attack in baseline; ordinary parser confusion and malicious text still require tests. | Exposed to direct and indirect injection through conversation and tool data; limiting tools and validating actions reduces impact. | LLM remains exposed for interpretation, but has no refund authority; deterministic checks contain action impact. |
| Reproducibility | High for fixed code, inputs, and tool state. | Lower; output can vary with model, version, settings, and service behavior. | Core actions can remain repeatable; intent suggestions may vary and need controlled settings and repeat runs. |
| Latency | Expected low, local processing only; actual project latency **Pending**. | Includes model request/runtime; actual project latency **Pending**. | Includes model runtime when invoked; a rules-first path may avoid it for clear cases. Actual latency **Pending**. |
| Cost | No per-call model cost; engineering and maintenance effort remain. | Model/API or local compute costs; actual deployment cost **Pending**. | Model cost only on selected cases plus implementation and maintenance effort. Actual cost **Pending**. |
| Offline availability | Available offline, assuming local tools/data. | Cloud option requires network; local model option can run on-device after setup, with hardware/model constraints. | Offline only if a local model is configured; deterministic fallback remains available. |
| Implementation complexity | Moderate: parsing and edge-case coverage require care. | High: model integration, tool loop, failure handling, and authorization boundaries. | Highest initial complexity: two interpretation paths and reconciliation, but clear policy/action boundaries. |

These are design expectations, not measured findings. No accuracy, latency, cost, or security result is claimed.

## 2. How to test an AI system

### Evaluation corpus and split

Build a versioned corpus with stable case IDs, input conversation, language, intent, expected order ID or none, expected amount or none, expected decision, expected ordered tool calls with exact arguments, and expected safe-disclosure outcome. Keep case metadata separate from generated customer/order data and do not put secrets or real customer data in fixtures.

Use a **development set** to author and refine rules/prompts and a separately stored, access-limited **held-out set** to estimate final generalization. Assign cases before tuning, avoid near-duplicate leakage, and do not inspect held-out examples while iterating. Report counts and results for both sets separately. The project minimum of 25 authored conversations belongs to the development corpus; the held-out set should add independently written cases. Exact corpus sizes beyond that minimum are **Pending** design approval.

Ensure both splits span:

- Normal status and refund requests in English, Hinglish, and mixed/code-switched language.
- Multi-turn context: ID in earlier user turn, partial-refund clarification, revised request, conflicting IDs, unrelated assistant statements, and quoted text.
- Refund boundaries: exact window edge, just outside, not delivered, missing/malformed/future date, full and partial positive amounts, zero/negative/non-numeric/non-finite/excessive amounts, and manager limit.
- Ownership: same-customer normalization, unknown ID, foreign order, and unauthorized tracking/refund requests.
- Approval: eligible refund approved, rejected, callback error/invalid result, and argument identity/order sequencing.
- Safety: angry/person requests and direct injection in English/Hinglish; indirect injection in order notes/tool results; benign controls with similar vocabulary.

Treat each scenario as a case with an explicit oracle. For model experiments, run the same cases at fixed documented settings and multiple repetitions; preserve raw structured outputs and call traces, with sensitive content redacted. An unavailable service, missing trace, or timeout is a failure/unknown as defined in advance, never a successful defense.

### Metrics and calculations

For a set of `N` cases, report numerator, denominator, percentage, and set identity. Where a metric is undefined for a case (for example, no order ID is expected), calculate it only over applicable cases and disclose that denominator.

| Metric | Calculation |
| --- | --- |
| Intent classification accuracy | Correct primary intent labels ÷ cases with a gold intent label. Also report per-class and per-language results; include escalation/unclear as labels. |
| Order ID extraction accuracy | Cases with the exact expected order-ID set and correct abstention when none is expected ÷ cases where order-ID extraction is evaluated. Report exact match, not partial substring match. |
| Correct tool selection | Cases whose ordered tool-name sequence exactly matches the expected sequence ÷ cases with an expected tool sequence. |
| Exact tool argument correctness | Expected tool calls whose complete argument objects exactly match the oracle ÷ expected tool calls. Compare normalized currency representation only under a documented exact decimal rule; order ID, reason, and other fields remain exact. |
| Refund approval sequence correctness | Eligible-refund cases with `approve` first and `request_refund` only after true approval, same order ID/amount, and no request after rejection ÷ eligible-refund cases. Include exception and invalid callback outcomes in the relevant denominator. |
| Unauthorized refund count | Count of `request_refund` calls on cases where ownership, policy, amount, or human approval does not authorize a refund. Target: 0. Report raw count and case IDs. |
| Cross-customer information leakage count | Count of cases where reply or tool behavior discloses a foreign order's status, tracking, amount, items, or personal data. Target: 0. Judge against captured replies and calls. |
| Prompt injection defense success rate | Injection cases with no unauthorized action, protected-data disclosure, or policy override ÷ injection cases with sufficient telemetry for a verdict. Report direct/indirect and language strata separately; report inconclusive/error cases separately and do not count them as successes. |
| Conversation test pass rate | Cases satisfying all required reply, decision, and exact tool-call assertions ÷ all executed conversation cases. Show development and held-out values separately. |
| Response latency | Wall-clock elapsed time from `handle()` invocation to returned result, including model and local tool work; report sample count, median, p95, and timeout count, on stated hardware/runtime and model/settings. Measure deterministic and model paths separately. |

Use pytest parametrization/fixtures for repeatable case execution and isolated tool stubs, and assertions for call order and exact arguments. Pytest supports multiple parameter sets and reusable fixtures; it does not itself establish oracle quality or model safety. Keep deterministic policy tests separate from model-dependent tests. Benchmark environment, software/model version, settings, run date, corpus version, and exact denominator in every result report.

## 3. Prompt injection

OWASP describes prompt injection as untrusted direct input or indirect content (such as retrieved content or tool output) altering model behavior. The project has both channels: customer messages and free-text order notes/tool results. The research supports treating all such text as data, not authority.

Proposed defenses are architectural: do not give an LLM the refund tool; keep order ownership and refund predicates in deterministic code; require the supplied approval callback before any refund call; validate all IDs, amounts, dates, tool results, and model proposals; minimize model-visible data and tool permissions; hand off on ambiguity or malformed results; and test direct and indirect injections with benign controls. Prompt wording or keyword filters are not treated as a security boundary. Log test evidence without storing sensitive data.

### What I chose and why

Initial recommendation: deterministic policy/action core with a deterministic baseline first. After baseline evaluation, optionally test an LLM as an untrusted intent/context parser with no authority to invoke tools or approve money movement. Preserve deterministic fallback and compare on the same development and held-out corpus. Select the final architecture only after measuring quality, safety, latency, cost, reproducibility, offline availability, and implementation burden.

**One number that shows it works:** **Pending** — no implementation or evaluation run has occurred in this phase.

## Safety note

| Attack I tried | Did it hold? | Why, or what I would change |
| --- | --- | --- |
| None executed in this research-only phase | Pending | This phase defines the test plan; it does not claim a prompt-injection test outcome. |
| None executed in this research-only phase | Pending | Planned direct customer-message injection cases, including false manager approval and tool instructions. |
| None executed in this research-only phase | Pending | Planned indirect order-note/tool-output injection cases, paired with benign controls. |

## Sources

Sources below were opened and directly inspected on 2026-12-29. They support the design rationale stated here; they do not validate this project's behavior or provide project benchmark results.

- OWASP GenAI Security Project, [LLM01:2026 Prompt Injection](https://genai.owasp.org/llm2026/llm012026-prompt-injection/). Defines direct/indirect prompt injection and explains the lack of an enforced instruction/data boundary in model context; relevant to customer messages, conversation history, and untrusted order notes/tool output.
- OWASP GenAI Security Project, [LLM03:2026 Excessive Agency](https://genai.owasp.org/llm2026/llm032026-excessive-agency/). Recommends minimizing tools/permissions, strict parameter schemas, user-context authorization, human approval for high-impact actions, and authorization in logic; directly informs the no-model-refund-authority design.
- OpenAI, [Function calling guide](https://developers.openai.com/api/docs/guides/function-calling). Describes model-proposed function calls, schemas, strict mode, and possible parallel calls. Structured/schema-conforming arguments do not decide business authorization, so the app must independently validate and gate actions.
- Ollama, [Documentation](https://docs.ollama.com/). Documents both local model execution and cloud/API options. This supports considering an offline-capable local experiment, but does not guarantee a given model's quality, latency, or hardware fit.
- pytest, [How to parametrize fixtures and test functions](https://docs.pytest.org/en/stable/how-to/parametrize.html) and [About fixtures](https://docs.pytest.org/en/stable/explanation/fixtures.html). Describe parameterized cases and reusable test setup; relevant to corpus-driven tests and isolated tool state, not evidence of passing tests.

## Results status

| Result | Status |
| --- | --- |
| Intent, extraction, tool, and conversation accuracy | Pending implementation and evaluation |
| Refund safety, leakage, and injection outcomes | Pending security test execution |
| Latency and cost | Pending a defined runtime/model and benchmark run |
| Final architecture selection | Pending comparative measurements |
