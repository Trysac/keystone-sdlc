# Profile: saas-fullstack (variant B)
- Always B for auth, billing, tenancy, migrations; A (20–40 line brief) for UI-only screens.
- Multi-tenant: every query scoped by tenant; isolation test per new table/endpoint.
- Auth, billing, email, storage behind adapters; fakes in tests.
- Migrations forward-only; never edit an applied one.
- Plan limits enforced server-side; UI only mirrors them.
- Copy EN/ES from message catalogs; no hard-coded user-facing strings.
- Payments: provider test mode + test keys only; never real keys in repo or env files.
- LSP typescript; typecheck `pnpm exec tsc -b`; lockfile via `pnpm install`. `node_modules/` `.next/` `dist/` `coverage/` `.turbo/` denied.
- Rules: `.claude/rules/tenancy.md` `billing-auth.md` `i18n-copy.md`.
