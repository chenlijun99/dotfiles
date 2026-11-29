---
name: clj-code-review
description: Review proposed code changes in a dedicated subagent, using repository guidance and a written scope and coverage checklist.
---

## Workflow

* **Scope and handoff.** Establish the review target, comparison base and scope from the request and context. If unclear, ask the user and wait. Otherwise announce what will be reviewed, then launch each review subagent with a fresh context, this skill, the comparison base and included/excluded paths, any explicit user requirements that constrain the review, source access and any requested notes path. Do not fork the parent agent's conversation history; the handoff should contain everything the reviewer needs. If already the delegated reviewer, proceed below instead of repeating the handoff. If delegation is unavailable, report the limitation.

* **Reviewers.** Prefer the `reviewer` custom agent when configured; `reviewer-secondary` could also be configured. These are custom agents that uses a different model family, in order to provide a more independent review. If a named agent is unavailable, use the default fallback. Use one review subagent by default. Use multiple reviewers for complex and/or high-risk changes or if the user requests independent reviewers.

* **Use shared principles.** Read [clj-engineering-principles](../clj-engineering-principles/SKILL.md) and apply the principles in scope. Record the principles used in the notes file. The shared principles define the implementation criteria; write review-specific checks under the applicable principle.

* **Use repository context.** Read applicable `AGENTS.md` and consult relevant skills, specifications and documentation. Record the guidance used in the notes file: file paths, relevant sections or rules, and why each applies. Check changes against their guidance and compare similar implementations. Distinguish requirements from conventions; precedents guide judgment but can also be wrong. Load only relevant material.

* **Plan first.** Before investigating, the reviewer records the target, base, intended behavior, scope and a preliminary, change-specific checklist in a temporary Markdown file unless a specific path is requested. Use the principles list in `clj-engineering-principles` as the initial numbered checklist, preserving its names and order. Nest each change-specific check under one principle; for an inapplicable principle, explain why. Append relevant rules not covered by the shared principles as **New principle: \<name\>**, explaining why they warrant a separate principle. If the concern is specific to review rather than implementation, record it as **New review check: \<name\>** instead. Preserve existing notes and update the checklist as you learn.

* **Report.** Report every concrete abnormality noticed, however minor. Give locations, evidence and consequences, prioritized by impact. Separate defects, discussions and minor observations; label pre-existing issues. Distinguish requirement violations, implementation choices and unclear requirements. Suggest justified remedies; explain consequential tradeoffs without requiring a definitive recommendation. Avoid finding quotas.

* **Finish the record.** Update the Markdown checklist with evidence for completed checks, reasons for inapplicable principles, and missing evidence for unverified checks. Keep every principle and review check visible, including any **New principle** and **New review check** entries. Call out new principle candidates for `clj-engineering-principles` and new review checks for `clj-code-review` separately in the final review. Link the notes file by absolute path in the final review. A planned check is not a completed check.
