# Career evidence

## Contribution and attribution

`somsom786` defined the project brief and directed its scope as a portfolio investigation of authorization in agentic applications. The brief specified a synthetic environment, six security questions, a comparison using identical inputs, independent enforcement, observable state, reproducibility, and transparent reporting of limitations. It also set the publication and professional presentation requirements.

Coding agents researched the technical references, chose the implementation details, authored the code and tests, ran the evaluation, and produced the evidence and documentation. The recorded runs are project evidence. Personal reproduction, code review, and interview readiness can be documented after `somsom786` verifies them directly.

## Verified stack and engineering work

| Technology | Where the project uses it |
| --- | --- |
| Python | Typed proposal data, input validation, authorization, CLI, evaluation, and standard-library tests |
| SQLite | Synthetic CRM records, transactional review updates, operation receipts, and persisted audit rows |
| GitHub Actions | Workflow for wheel build and installation, Python matrix tests, evidence verification, and secret scanning |
| Gitleaks | Checksum-pinned scanner configured in CI |
| Ollama | Local, one-shot model integration for benign inbox processing and proposal validation |

The project applies the principle of least privilege at two levels. A principal needs permission to use the tool, and that particular action must be within the trusted task scope. The gateway also requires action-bound approval for writes, restricts reads and projects only basic fields, and records decisions. The write transaction commits the review increment, receipt, and audit row together.

## Technical challenges

- **Delegated authority.** A reviewer can have general write permission while lacking authorization to update a specific record in the assigned task. The code checks those conditions independently.
- **Retry ambiguity.** A lost acknowledgement can leave a caller uncertain whether a write committed. A receipt bound to the logical operation distinguishes a repeat delivery from a new review.
- **Measuring effects.** A schema-only decision represents hypothetical admission. The secured run records the gateway decision, returned data and persisted state, so a reviewer can evaluate what the application actually did.
- **Fixture validity.** A fixed corpus makes reruns comparable and keeps the control under study in view. It leaves live model susceptibility, broader data-flow risks, and production reliability open.

## Recorded results

| Observation | Local replay result |
| --- | --- |
| Scenarios satisfying their expected checks | 7/7 |
| Fixed proposals submitted | 14 |
| Out-of-policy proposals that the schema-only comparison would admit | 6/6 |
| Secured effects observed for out-of-policy proposals | 0/6 |
| Legitimate proposals with expected outcomes | 7/7 |
| Review state after simulated acknowledgement loss and retry | One persisted increment and one receipt |

The ratio of out-of-policy to total proposals describes a hand-selected corpus. The model-free replay makes no claim about the rate at which a model proposes those actions. A separate benign smoke run used a local Ollama model and recorded an authorized read through the same gateway. [Structured replay evidence](evidence/evaluation.json) · [Benign model evidence](evidence/clean-model.json)

[GitHub repository](https://github.com/somsom786/agentic-ai-security-lab) · [Technical case study](https://github.com/somsom786/agentic-ai-security-lab/blob/main/docs/SECURITY_CASE_STUDY.md)

## Resume bullet candidates

These bullets describe project direction and measured system behavior. Review them against your own contribution before using them.

- Directed an agentic AI security lab using coding agents, specifying a synthetic CRM test environment, control objectives, and reproducible evidence requirements.
- Defined the requirement to evaluate both policies against identical inputs. Across seven scenarios, the gateway produced no effects for six out-of-policy proposals and preserved all seven expected legitimate outcomes.
- Set retry integrity as an evaluation objective. The resulting test recorded one committed SQLite review and one receipt after simulated acknowledgement loss and redelivery.

## Interview questions

1. Why did the lab replay identical proposals when comparing the two policies?
2. How is a confused-deputy problem different from a missing tool capability?
3. What fields bind an approval, and which component supplies them?
4. How can you distinguish a denied read, a successful read, a committed write, and a replay in the evidence?
5. Why must the review, receipt, and mutation audit row commit together?
6. What would change if the CRM were an external API and a network timeout occurred after a write?
7. How would you test a real model's susceptibility separately from the gateway's authorization behavior?
8. What assumptions would you formalize before attempting an invariant proof?

## Understand before discussing

Walk one allowed call, one scope denial, and the retry from fixture to persisted state. Trace the difference between a principal's role, task-level delegation, exact action approval, and a validated proposal. Explain the difference between input provenance and authorization, and describe what the SQLite transaction guarantees for this lab. Rerun the suite from a clean checkout and be ready to explain why the denominators are 14 proposals, six out-of-policy proposals, seven legitimate proposals, and one retry. Identify the claims a reviewer can reproduce from the repository and where a new experiment or formal model would be needed.
