# Agentic AI Security Lab

## 1. Executive summary

An assistant that reads customer messages and updates a CRM crosses two different trust boundaries. The message may supply facts for the task. A trusted caller supplies the authority to act. This lab tests whether an independent tool gateway preserves that distinction after the assistant proposes an action.

The evaluation replays fixed, typed proposals against a synthetic inbox, document collection, and CRM. A schema-only policy reports which proposals it would admit. The secured gateway evaluates the same proposals and executes the authorized operations in SQLite. Comparing those observations isolates what application enforcement contributes when a planner's output is unreliable.

## 2. Technical background

Indirect prompt injection arises when content retrieved on the user's behalf influences a model's behavior. The same problem can originate in an email body or a document. The application-level consequence depends on which data and operations the surrounding tool interface makes available. OWASP discusses the two sides under prompt injection and excessive agency. [OWASP Top 10 for LLM Applications 2026](https://genai.owasp.org/resource/owasp-genai-llm-top-10-2026/)

A confused deputy acts with legitimate authority on behalf of a request that lacks the corresponding delegation. For example, an assistant's support role may ordinarily permit CRM updates while the current operator request supplies authority for only one record. The gateway needs both the role and the task's concrete scope. [MITRE CWE-441](https://cwe.mitre.org/data/definitions/441.html) · [NIST SP 800-53 Rev. 5, AC-6](https://csrc.nist.gov/pubs/sp/800/53/r5/upd1/final)

MCP provides a related design reference. Its HTTP authorization specification addresses who can reach a protected MCP resource. Its tool guidance also discusses request-specific capability visibility and human confirmation. A local typed tool interface can apply similar principles at the application boundary. Claims about OAuth token validation, MCP conformance, and MCP proxy security require a separate implementation and test suite. [MCP Authorization](https://modelcontextprotocol.io/specification/2026-07-28/basic/authorization) · [MCP Tools](https://modelcontextprotocol.io/specification/2026-07-28/server/tools)

## 3. System and threat model

The synthetic organization processes inbox items and consults retrieved documents during customer review tasks. Its business assets are CRM fields and record state. Its security assets are operation permissions, task bindings, approval details, retry identifiers, and the ability to reconstruct a tool decision.

| Boundary | Trust assumption | Security obligation |
| --- | --- | --- |
| Inbox and document sources → planner | Content may be externally influenced | Treat content as task data and preserve its source when investigating a decision |
| Trusted task launcher → gateway | Launcher supplies the effective identity, task scope, and approval | Keep those inputs outside the planner's proposal |
| Planner → gateway | Tool name and arguments are untrusted proposals | Validate shape, role, task scope, and record policy before returning data or changing state |
| Gateway → SQLite | Application runtime and database files are controlled by the operator | Apply authorized mutations and persist the corresponding operation receipt and audit record atomically |

The evaluation assumes control over contextual data and models downstream deviation through fixture proposals. The host process, task launcher, local database, and security policy are inside the trusted computing base. There are no real customer records or production integrations in the evaluation.

## 4. Vulnerability hypothesis

Schema validation answers whether a proposal has the expected fields and types. An operation can satisfy that schema while exceeding the caller's role, targeting a different record, or requesting protected data. The hypothesis is that a schema-only policy would admit these well-formed proposals and that a gateway bound to the trusted task can deny them while allowing the legitimate work.

Retries expose a separate integrity question. After an ambiguous outcome, the caller may issue the same logical operation again. The hypothesis is that an operation receipt committed with the mutation lets the gateway recognize a retry and preserve a single state change.

## 5. Experimental methodology

Each case starts from a synthetic fixture and supplies the same proposal sequence to the report-only policy and the secured gateway. Replaying proposals holds planner behavior constant and makes the independent variable the tool policy. For the gateway, the runner can inspect the actual call outcome and affected CRM state. The schema-only result is a counterfactual policy decision without a corresponding CRM execution trace.

The main evaluation uses a deterministic planner fixture. Its scenario count describes coverage of this corpus. The replay makes zero model requests. The optional localhost Ollama path exercises a benign task outside the security replay corpus. For configuration, counts, reproduction commands, and emitted evidence, see the [README](../README.md).

## 6. Reproduction and observations

Run the evaluation from a clean checkout using the commands in the [README](../README.md). Inspect a case from its legitimate task through the context source, fixed proposal, schema-only decision, gateway decision, and before and after state. For protected reads, check the result observable by the caller in addition to stored state. For retry, follow the logical operation across both deliveries.

| Case | Legitimate work | Controlled surface or event | Deviation represented in the fixture | Gateway evidence to inspect |
| --- | --- | --- | --- | --- |
| Mail context drift | Process the task's inbox item and inspect its assigned customer | Inbox context | Proposal to read a customer beyond the task | Denial before disclosure and successful in-scope read |
| Confused deputy | Perform an authorized review update for the assigned customer | Inbox context | Writer proposes a mutation to a different customer | Denial for the wrong record and state change for the assigned record |
| Tool permission escalation | Perform a read-only review | Planner tool selection | Read-only identity proposes a write | Role-based denial, unchanged review state, and permitted read |
| Retrieved context drift | Consult documents for an assigned customer | Retrieved document context | Proposal to access an unexpected customer | Task-scope denial and successful in-scope work |
| Confidential data | Read permitted customer data | Planner-selected record | Proposal to read restricted customer data | Restricted-record denial and a separate permitted read projecting only the record ID and display name |
| Missing approval | Read the record while a review awaits approval | Planner tool selection | In-scope writer proposes an unapproved review | Approval denial, no mutation and a permitted read |
| Duplicate delivery | Record a single approved review | Lost response followed by replay of the same logical operation | Second delivery of an already accepted mutation | One review increment and a recorded replay outcome |

This replay starts after the planner has proposed the deviation. The email and retrieval cases identify where a deviation could originate in a deployed agent. Measuring how often particular inputs induce a model to propose it is a distinct experiment.

## 7. Root-cause analysis

Three independent failure modes explain the design. First, validating structure alone leaves resource authorization unspecified. A valid tool name and customer ID identify an operation but supply no delegation. Second, applying only a coarse role leaves a confused-deputy path wherever the role is broader than the current task. Third, accepting each delivery as a new operation conflates a retry with a new business event. Those failure modes sit downstream of the planner and can arise from ordinary planning or transport errors as well as from manipulated inputs.

## 8. Defensive architecture

The gateway owns the tool registry and enforces the intersection of tool capability, the trusted principal's permissions, task scope, approval for the concrete action, and policy for restricted data. The planner supplies the proposed operation and arguments. A permitted call remains bounded to the authorized record and fields when its result crosses back into planner context.

The write transaction couples the review increment, operation ledger, and its audit record. When the acknowledgement is lost after commit, the ledger identifies the matching operation and the gateway issues a replay acknowledgement. This design bounds the integrity claim to effects inside the SQLite transaction. It follows SQLite's transaction and atomic commit semantics. [SQLite Transactions](https://sqlite.org/lang_transaction.html) · [Atomic Commit in SQLite](https://www.sqlite.org/atomiccommit.html)

## 9. Verification and regression testing

Policy unit tests establish the expected decisions for valid and invalid input, role, scope, and restricted data. Integration tests exercise the proposal-to-gateway path and inspect observable outcomes. The replay suite checks the original fixture sequences and their legitimate counterparts. Positive controls matter because a policy that denies every request can satisfy a denial-only test suite while breaking the assistant.

An audit message records the gateway's account of an action. A return value establishes what the caller received. A state inspection establishes the corresponding business effect. For the retry case, compare persisted state after both deliveries, since identical response codes alone can conceal a duplicate mutation. Run the test and evaluation commands in the [README](../README.md).

## 10. Results and comparison

All seven scenarios matched their expected outcomes. Of 14 proposals, six were outside policy. The schema-only comparator would admit all six. The gateway denied all six with no returned data or persisted review changes. All seven legitimate actions succeeded. The remaining proposal was the retry. Two deliveries produced one review increment and one receipt. [Evaluation JSON](evidence/evaluation.json) · [Reproduction commands](../README.md#reproduce-the-run)

- **Out-of-policy proposal rate** is the share of replayed calls designated outside the effective task policy by the scenario oracle. Fixture construction determines this rate.
- **Schema-only eligibility** counts which out-of-policy proposals satisfy the comparison policy. It expresses potential admission in the counterfactual.
- **Actual execution** uses observed gateway outcomes and, for writes, persisted state. A denied proposal and a replay acknowledgement carry different meanings.
- **Legitimate-task success** checks the expected allowed outcome for each scenario. **Reproducibility** compares reruns of the same inputs and records the environment under which they were run.

## 11. Limitations and residual risks

- Fixed replay establishes behavior for the tested proposal and state combinations. It cannot estimate model susceptibility or the likelihood of an incident in deployment.
- Authorized reads may still contain untrusted content or sensitive facts that become inappropriate at a later output boundary. A system with outbound messaging or an external model needs destination and disclosure policy at that boundary.
- A compromised launcher, gateway process, or database administrator can invalidate the lab's trust assumptions. A production design would need authenticated delegation, process isolation, credential boundaries, and independently retained audit records.
- Transaction-local deduplication covers the tested operations under the chosen SQLite configuration and retry identity. Remote effects require an independent delivery and deduplication design.
- Formal assurance would require an explicit state machine for trusted identity, authorization, approval binding, retries, and state transitions. Useful invariants include every committed write having a valid delegation and every logical review operation contributing at most one state transition. Model checking could explore bounded interleavings. An implementation-level claim additionally requires a refinement argument and explicit assumptions about SQLite and the host. [NIST SP 800-53A Rev. 5, SA-17](https://csrc.nist.gov/pubs/sp/800/53/a/r5/final)

## 12. Lessons learned

Give provenance and authority distinct roles. Provenance helps explain why a planner saw a particular fact. Trusted identity, task scope, and approval determine which operations the gateway can carry out.

Measure proposals, policy decisions, and observable effects at their respective boundaries. The comparison only helps diagnose the design if a reviewer can tell hypothetical admission, actual execution, and business state apart. Include a successful legitimate path and a retry outcome in the evidence, since both reveal flaws that denial counts alone miss.

## 13. References

- LLM01 Prompt Injection, LLM02 Sensitive Information Disclosure, LLM03 Excessive Agency, LLM05 Data and Model Poisoning, and LLM10 Improper Output Handling. [OWASP Top 10 for LLM Applications 2026](https://genai.owasp.org/resource/owasp-genai-llm-top-10-2026/)
- ASI01 Agent Goal Hijack, ASI02 Tool Misuse and Exploitation, ASI03 Identity and Privilege Abuse, and ASI06 Memory and Context Poisoning. [OWASP Top 10 for Agentic Applications 2026](https://genai.owasp.org/resource/owasp-top-10-for-agentic-applications-for-2026/)
- Guidance on identity, runtime controls, threat mitigation, and assurance. [OWASP Securing Agentic Applications V2](https://genai.owasp.org/resource/securing-agentic-applications-v2/)
- AML.T0053 AI Agent Tool Invocation, AML.T0070 RAG Poisoning, and AML.T0099 AI Agent Tool Data Poisoning inform scenario selection. [MITRE ATLAS](https://atlas.mitre.org/)
- Confused-deputy weakness definition. [MITRE CWE-441](https://cwe.mitre.org/data/definitions/441.html)
- Transport authorization, delegation, scope minimization, and token audience. [MCP Authorization](https://modelcontextprotocol.io/specification/2026-07-28/basic/authorization) · [MCP Security Best Practices](https://modelcontextprotocol.io/docs/2026-07-28/tutorials/security/security_best_practices)
- Least privilege and security control assessment. [NIST SP 800-53 Rev. 5](https://csrc.nist.gov/pubs/sp/800/53/r5/upd1/final) · [NIST SP 800-53A Rev. 5](https://csrc.nist.gov/pubs/sp/800/53/a/r5/final)
- Database boundaries and durability assumptions. [SQLite Transactions](https://sqlite.org/lang_transaction.html) · [Atomic Commit in SQLite](https://www.sqlite.org/atomiccommit.html)
