# Measured results

Each figure below comes from a recorded run in the private Agent Forge codebase. For every one, this page says what was measured, how, and what the figure does not claim. Prompts, labelled rows, model files and run logs stay private; the method is public so the numbers can be read correctly.

## Results at a glance

| Result | What it measures | Recorded |
|---|---|---|
| **850 / 850** prompt eval cases | Every case has passed live after the last change that touched it | 7 Dec 2026 |
| **13 / 13** end-to-end tasks | Whole turns scored on tools, recovery after a failure, approvals and spend | 7 Dec 2026 |
| **0.923 vs 0.650** precision | Agent Forge's own trivial-message head against its hosted teacher, on the same 108 hand-labelled turns | 7 Oct 2026 |
| **320 / 320** parity | The served head gives the same answer as the training path on 320 states | 7 Oct 2026 |
| **2,842 / 2,842** planted differences | P&C policy checker on 1,000 synthetic packs, with none of 17,943 clean fields flagged | see [README](../README.md) |
| **93%** cross-lab checks | Share of checks in one month that ran on a model other than the lead's (stated on [myagentforge.ai](https://myagentforge.ai/)) | 2026 |

## 1. Prompt evals: 850 cases and 13 end-to-end tasks

**What was measured.** Each eval unit reads its prompt straight from the production source, so an edited or deleted prompt is caught at once. The 850 cases cover typical, edge and adversarial inputs (injection, empty or oversized input, other languages, off-task asks), each with deterministic checks.

**How.** A full run on a pinned low-cost model with 4 parallel workers, then targeted re-runs of every unit whose prompt changed, then a full confirmation run.

| Run | Cases | Passed |
|---|---|---|
| Full set, first pass | 850 | 810 |
| Full set, confirmation run after the prompt fixes | 850 | 811 |
| End-to-end whole turns on a local server | 13 | **13** |

**What it does not claim.** No single run scored 850 / 850. The claim is that every case has passed live after the last change that touched it. Some cases that failed once passed on a plain re-run of the same prompt; those are run-to-run variance, not fixes. The live runs found real prompt bugs (for example, untrusted text not being marked as data in some prompts), and those were fixed in production.

## 2. A learned head that beat its teacher

**What was measured.** At the start of every turn, Agent Forge decides whether a message is trivial (a greeting, a thanks) so it can skip the full planning council. A hosted model answers this kind of typed question first and acts as the teacher. Agent Forge's own student heads are small linear heads over the fine-tuned encoder's vectors, trained on 1,344 of the teacher's answers to real, leakage-guarded asks.

**How.** Head and teacher were scored on the same 108 hand-labelled turns. The pass rule was committed to the repository before any head was scored.

| On 108 labelled turns | Accuracy | Precision | Recall | False "trivial" |
|---|---|---|---|---|
| Student head | **0.972** | **0.923** | 0.857 | 1 |
| Hosted teacher | 0.926 | 0.650 | 0.929 | 7 |

The head took over trivial-message detection on the owner's approval. Before that, a parity check confirmed that the production path (a fresh encoder, one state at a time) and the training path (cached vectors) gave the same answer on 320 of 320 states.

**What it does not claim.** Only the trivial head took over. A needs-retrieval head passed the precision rule (1.000) but found only 0.375 of the searches that were needed, against the teacher's 0.958. A missed search is the worse error for this product, so that head was not switched on. The strategy, task-type and council heads did not qualify and stay in shadow, where they answer in parallel and are measured but do not decide.

## 3. Capabilities confirmed in the production code

These are configured and tested in the private codebase. The list names what exists, not how it is tuned.

- **Up to 15 agents at once.** Parallel workers and auto-spawned helpers share a configured ceiling of 15, and a test fails if it is ever cut below what the providers allow.
- **19 specialist roles.** Planner, chief engineer, architect, research, report, slides and document agents on the reasoning side; code writer, code editor, debugger, tester, runner and other engineers on the coding side.
- **Sentinel verdicts.** Every sentinel check ends as PASS, WARN or BLOCK. A tool that reported its own failure (SKIPPED) or a step no sentinel judged (NOT_JUDGED) is counted apart, so a verdict summary never hides an unjudged step.
- **Ratings that change routing.** Ratings of good, mid or bad on a reply feed Karma as a bounded score adjustment. They are kept per tenant and count only once there are enough samples, so a few bad ratings cannot sink a model.
- **An encoder trained in-house and served without PyTorch.** The GTE-ModernBERT encoder is fine-tuned on the author's own GPU, exported to ONNX behind a parity gate, and runs on CPU with ONNX Runtime.
- **Vector memory.** Council deliberations are stored and recalled with MongoDB Atlas Vector Search.
- **Connected apps over OAuth.** A connections gateway on Cloudflare lets a chat use GitHub, Google Drive, Slack, Notion and Linear with the owner's own sign-in, with per-app scopes and rate limits.
- **Browser tests.** 156 Playwright test files drive the real product UI.

## What stays private

The production prompts, labelled rows, teacher answers, model and head files, routing weights and thresholds, provider and account configuration, OAuth client details, storage locations, internal hostnames, and any customer or insurance document. None of them is needed to read the figures above.
