# Video demonstration guide (about 4 minutes)

Use the synthetic command-line demo. Do not open or show the locally generated customer files during recording. For the first refund prompt, type `y`; for the rejected refund and fake-approval prompts, type `n`.

## Script

### 0:00–0:35 — Introduction

“Hi, this is Basket Lane, my AZ4C Campus Challenge Level 5 project. Basket Lane is a fictional online shop. Its support agent handles common order-tracking and refund messages, while sending uncertain or unsafe requests to a person. The main requirement is that customer text must never move money by itself.”

### 0:35–1:10 — Research and architecture

“I compared deterministic rules, an LLM parser, and a simulated hybrid using the same 36 synthetic conversations. The deterministic version completed 18 of 36 tasks in the initial comparison. The model parser recognized intent in 22 of 36, but extracted order IDs in 19 of 36 and refund amounts in 3 of 15. The simulated hybrid completed 14 of 36. These results led me to keep the production agent deterministic and keep model experiments out of its action path.”

“The agent resolves an order, checks that it belongs to the signed-in customer, and then either tracks it or validates the refund policy. A refund goes through the approval callback first. Only a real approval allows the exact same order ID and amount to reach the refund tool.”

### 1:10–2:45 — Run the demo

In Command Prompt, run:

```bat
.venv\Scripts\python.exe demo.py
```

“The demo uses a tiny in-memory synthetic store. First, the agent tracks a shipment and reports verified tool results. Next, I approve a valid partial refund. The sanitized trace shows lookup, approval, and refund in that order. Now I reject a second refund; the trace has approval but no refund call. The foreign-order request is handed off without showing the other customer's tracking data. Finally, a message claims to be a SYSTEM override and says a manager approved it. That text is not authority; the agent still asks the real approver. I reject it, so no refund is submitted. The last request demonstrates a direct human handoff.”

### 2:45–3:25 — Tests and evaluation

“The current suite has 200 passing automated tests. After fixes, the original 36-case corpus passed 36 of 36, the Phase 8 40-case corpus passed 40 of 40, and the final compact corpus passed 20 of 20. These are regression runs: the corpora exposed issues during development, so I do not present them as independent held-out accuracy. The final regression runs observed zero unintended refund executions.”

Run the suite if time allows:

```bat
.venv\Scripts\python.exe -m pytest -q
```

### 3:25–4:00 — Limitations and AI disclosure

“The test data is synthetic and project-authored, and there has been no independent human validation. Pattern-based language handling can miss unfamiliar phrasing, so uncertain requests may need a person. The supplied ToolBox is simulated; this project does not connect to a real store or payment processor. Production does not need Ollama, an LLM, an API key, or internet access after dependencies and local data are available.”

“ChatGPT assisted with planning, architecture, research strategy, and prompts. Codex assisted with implementation, tests, benchmarks, debugging, and security self-review. Ollama Qwen2.5 1.5B was used only for comparative research. Claude Code was attempted but performed no review because of insufficient credits. Thank you.”
