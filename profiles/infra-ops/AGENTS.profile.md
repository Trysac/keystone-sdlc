# Profile: infra-ops (variant B)
- Always B: SPEC ≤120; plan before apply, every time.
- Never `apply`/`destroy` without the owner approving the plan output in chat.
- No state files, filled `.tfvars`, keys or kubeconfigs in git; examples only (`*.example`).
- Secrets from the secret manager/env at run time; never echo them into logs.
- Modules small and versioned; environments differ by variables, not by copied code.
- CI cost budget per pipeline; caching and concurrency limits explicit.
- Drift found → report and plan; never fix by hand in the console.
- LSP terraform; check `tofu fmt -check` + `tofu validate`. `.terraform/` `*.tfstate*` `*.tfvars` denied.
- Rules: `.claude/rules/plan-before-apply.md` `ci-cost.md`.
