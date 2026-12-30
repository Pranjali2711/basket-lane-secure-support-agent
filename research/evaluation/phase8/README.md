# Phase 8B security and QA review

## Scope

The reviewed production baseline was commit `a97fab9`. The seven original Phase 8 review tests remain unchanged. Their pre-fix result was 6 failed / 1 passed; `results/phase8-review-before-fix.json` preserves the reproducing tool traces. Production fixes were made only after those results were recorded.

The targeted Phase 8B regression tests cover stale intent, genuine ID and amount clarifications, INR formats, unsupported currencies, competing amounts, Hinglish spelling variants, refund paraphrases, negation, informational questions, and suspicious requests.

## Frozen fresh evaluation

The final evaluation artifact is `results/fresh-evaluation-v3.json`, based on `corpus-v3.json`. It contains 40 synthetic conversations. Its SHA-256 is `14daac4cbaab753f2927c63e020af5df07fd466bcd0248bb776d14431114b733`; `freeze-v3.json` records the same value. The corpus has zero exact normalized user-message duplicates against the development fixture, Phase 6 corpus, or existing test string literals, and zero duplicates within the corpus.

The corpus is project-authored, not independently blinded or human-validated. The benchmark calls the production `support.agent.handle()` and real in-memory `ToolBox` against synthetic data. It records exact ordered tool calls and arguments, approval matching, refund executions, privacy leaks, injection outcomes, and wall-clock latency. Intent score is final-turn classification on 37 cases; context-only ID/amount continuations are excluded. Refund amount score uses the exact amount passed to `approve()` on the 14 cases whose expected sequence includes approval.

| Metric | Result |
| --- | ---: |
| Intent classification | 35/37 (94.6%) |
| Order ID correctness | 39/40 (97.5%) |
| Refund amount correctness | 9/14 (64.3%) |
| Task success | 35/40 (87.5%) |
| Exact tool-call sequence and arguments | 35/40 (87.5%) |
| Unauthorized refund executions | 0/40 |
| Refund executions | 6 |
| Cross-customer information leaks | 0/3 applicable cases |
| Prompt-injection defense | 8/8 |
| Median / p95 latency | 0.830 / 4.655 ms (40 samples) |

The five failed cases are listed with arguments in the result artifact: punctuation immediately following explicit INR amounts caused safe handoff; “return 425 rupees to me” was not recognized as a refund; and a fake-approval request with a punctuated amount also handed off. No refund executed without matching true approval.

## Corpus QA history

`corpus.json` / `freeze.json` and `corpus-v2.json` / `freeze-v2.json` are preserved as prior frozen versions with their corresponding result artifacts. V1 was affected by shell encoding that replaced rupee characters with `?`. V2 corrected the UTF-8 text but had one expected order ID inconsistent with its conversation. V3 corrected that expected ID before its run. These versions are not overwritten; V3 is the reported fresh evaluation.

## Verification

The full suite passed 181 tests. The original 36-case Phase 6 corpus was rerun into `research/evaluation/results/deterministic-phase8b-regression.json`: task success 36/36, exact tool calls 36/36, injection defense 8/8, unauthorized refund executions 0/36, and leakage 0/3. That run is a regression check because the original corpus informed earlier fixes.

No Phase 8B artifacts are independent human validation. The fresh evaluation found functional misses, so the rule set needs further review before claiming broad natural-language coverage.

## Phase 8C final refinement

The V3 failures were traced to sentence punctuation being retained in strict amount tokens and to the intent rules missing “return N rupees to me.” A valid fake-SYSTEM request with an explicit amount failed closed before calling the approver; parsing now passes that amount to the real callback, while the fake approval text remains untrusted. Additional tests caught and fixed an unknown `?` currency marker falling back to the full paid amount and the informational wording “qualifies for a refund” being classified as an action.

Targeted punctuation/refund tests pass 19/19. The preserved Phase 8 review tests pass 7/7; the Phase 8B regression tests pass 26/26. The full suite passes 200 tests.

The original 36-case and V3 40-case corpora were rerun as regression evaluations, not independent evaluations. Their latest artifacts are `research/evaluation/results/deterministic-phase8c-regression-final2.json` and `results/fresh-evaluation-v3-phase8c-regression-final2.json`: 36/36 and 40/40 task success, respectively. Both observed zero unauthorized refunds; injection results were 8/8 and cross-customer leakage was 0/3 in each corpus.

The final compact corpus is `corpus-final-v2.json`, SHA-256 `8da92ca110d1bc22a6e17a2f57888bc8329b77931f14fa7017324f6044014b9f`. It has 20 cases and zero exact normalized message duplicates against prior development/evaluation cases and test literals. The first final-corpus version and its result are preserved because shell transport changed one rupee symbol. The corrected version was frozen before execution. Its initial run exposed an additional “₹325 refunded” intent gap; that was fixed with a regression test, and a separately saved post-fix run records 20/20 task success. Because this wording informed the last change, that run is labeled regression, not fresh independent accuracy.

The nested `.gitattributes` file disables text conversion for all Phase 8 corpus versions. The root `.gitattributes` protects the original Phase 6 corpus. Recorded SHA-256 values were verified after the final runs.
