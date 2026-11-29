---
name: clj-code-review
description: Review proposed code changes in a dedicated subagent, using repository guidance and a written scope and coverage checklist.
---

## Workflow

* **Scope and handoff.** Establish the review target, comparison base and scope from the request and context. If unclear, ask the user and wait. Otherwise announce what will be reviewed, then launch one dedicated review subagent with this skill, the scope, relevant user constraints, source access and any requested notes path. If already the delegated reviewer, proceed below instead of repeating the handoff. If delegation is unavailable, report the limitation.

* **Use shared principles.** Read [clj-engineering-principles](../clj-engineering-principles/SKILL.md) and apply the principles in scope. Record the principles used in the notes file. The shared principles define the implementation criteria; write review-specific checks under the applicable principle.

* **Use repository context.** Read applicable `AGENTS.md` and consult relevant skills, specifications and documentation. Record the guidance used in the notes file: file paths, relevant sections or rules, and why each applies. Check changes against their guidance and compare similar implementations. Distinguish requirements from conventions; precedents guide judgment but can also be wrong. Load only relevant material.

* **Plan first.** Before investigating, the reviewer records the target, base, intended behavior, scope and a preliminary, change-specific checklist in a temporary Markdown file unless a specific path is requested. Use the principles list in `clj-engineering-principles` as the initial numbered checklist, preserving its names and order. Nest each change-specific check under one principle; for an inapplicable principle, explain why. Append relevant rules not covered by the shared principles as **New principle: \<name\>**, explaining why they warrant a separate principle. If the concern is specific to review rather than implementation, record it as **New review check: \<name\>** instead. Preserve existing notes and update the checklist as you learn.

* **Additional reviewers.** Use one review subagent by default. If the user requests independent reviewers, the lead reviewer may delegate complementary angles, such as behavior/verification and design/cost. Give them the same scope and source context; angle workers do not delegate further. The lead reviewer checks claims and remedies against source, seeks counterexamples, and consolidates duplicate concerns.

* **Report.** Report every concrete abnormality noticed, however minor. Give locations, evidence and consequences, prioritized by impact. Separate defects, discussions and minor observations; label pre-existing issues. Distinguish requirement violations, implementation choices and unclear requirements. Suggest justified remedies; explain consequential tradeoffs without requiring a definitive recommendation. Avoid finding quotas.

* **Finish the record.** Update the Markdown checklist with evidence for completed checks, reasons for inapplicable principles, and missing evidence for unverified checks. Keep every principle and review check visible, including any **New principle** and **New review check** entries. Call out new principle candidates for `clj-engineering-principles` and new review checks for `clj-code-review` separately in the final review. Link the notes file by absolute path in the final review. A planned check is not a completed check.
