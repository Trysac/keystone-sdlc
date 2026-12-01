# PLAN: <feature-slug>
<!-- ≤60 lines. One task = one red/green cycle. Written in Phase 1, ticked in Phase 2. -->

- Spec: `SPEC.md`
- Branch: `feat/<feature-slug>`
- Session budget: <tokens per phase, e.g. Spec 40K, Build 80K, Review 20K, Close 10K>

## Tasks
| ID | Covers | Task (test first) | Verify | Status |
|---|---|---|---|---|
| T1 | R1 | <behavior under test> | `<command>` | todo |
| T2 | R2 | <behavior under test> | `<command>` | todo |

## Order and dependencies
- T1 → T2 (<why>)

## Risks
- <risk> → <mitigation or fallback>

## Gates for this feature
- [ ] Lint · [ ] Types · [ ] Tests · [ ] Coverage ≥80% of changed code · [ ] Secret scan · [ ] Dependency audit
