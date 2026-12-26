# Architecture decision records

Follow [MADR 4.0.0](https://github.com/adr/madr/tree/4.0.0).
Choose the appropriate variant depending on the complexity and the content of the ADR.

- Use the [minimal template](https://github.com/adr/madr/blob/4.0.0/template/adr-template-minimal.md)
  ([without guidance](https://github.com/adr/madr/blob/4.0.0/template/adr-template-bare-minimal.md))
  for a straightforward choice.
- Use the [full template](https://github.com/adr/madr/blob/4.0.0/template/adr-template.md)
  ([without guidance](https://github.com/adr/madr/blob/4.0.0/template/adr-template-bare.md))
  when readers need to compare alternatives, understand trade-offs or evaluate evidence.

## Repository conventions

- Name each file `NNNN-short-decision-title.md`. Use the next available number.
- Include YAML frontmatter with `status` and `date` even in minimal records.
  Use the date of the last decision update in `YYYY-MM-DD` format.
- Use `proposed` while considering a decision, `accepted` when adopted,
  `rejected` when declined and `deprecated` when it is no longer recommended.
- When a new decision replaces an accepted one, write a new ADR. Set the old
  status to `superseded by ADR-NNNN` and link the records in both directions.
  Preserve the original rationale.

## Writing guidelines

- Write for a reader who has no knowledge of the original discussion or investigation.
- Explain the underlying motivation, including concerns that extend beyond
  the immediate use case.
- Keep the decision generally applicable. Avoid disclosing details of personal
  or professional environments, such as internal tools and services, repository
  names and infrastructure.
  What is visible from this dotfiles repository can be freely mentioned.
- Include implementation details and experimental evidence only when they
  materially support the decision.
- Avoid repeating information across sections. Omit optional sections that
  add no distinct information.

## MADR section-specific guidance

When filling in the MADR template, follow its upstream guidance.
The following preferences clarify the personal preference for intended content
and style of individual sections.

### Pros and Cons of the Options

Use concise bullets with these markers.

- ✅ Advantage.
- ❌ Disadvantage.
- ⛔ Blocker under an explicit requirement. State the requirement.

Nest supporting evidence, qualifications, examples and mitigations under
the relevant point. When an advantage or disadvantage affects the decision,
explain its practical impact in a sub-bullet. Mention when a benefit has
little value or a limitation is acceptable in this context.

### Decision Outcome

State the chosen option and summarize the decisive factors. Avoid repeating
individual trade-off assessments.

### Consequences

Describe responsibilities, commitments and residual risks resulting from
the decision.

Omit this section if it merely repeats the chosen option's pros and cons.

### Confirmation

Describe how to verify that the decision meets its objectives. Prefer
reusable verification criteria. Put experimental findings that informed
the decision alongside the corresponding options.

### More Information

When the choice depends on changing requirements or upstream work, explain
what would justify reconsidering it. Link to upstream developments and
other external dependencies that could materially change the trade-offs.
