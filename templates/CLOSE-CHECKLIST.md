# CLOSE: <feature-slug>
<!-- Phase 4. Tick an item only with evidence: the command you ran and what it printed. -->

## Gates
- [ ] Lint — `<cmd>` → <result>
- [ ] Types — `<cmd>` → <result>
- [ ] Tests — `<cmd>` → <passed>/<total>
- [ ] Coverage ≥80% of changed code — `<cmd>` → <percent>
- [ ] Secret scan — `<cmd>` → <findings>
- [ ] Dependency audit — `<cmd>` → <findings>

## Review
- [ ] `diff-reviewer` verdict: PASS (round <n>)
- [ ] Every Critical/High finding fixed or escalated to a human

## Records
- [ ] `feature_list.json`: `passes` set only after its `verification_cmd` ran green
- [ ] `STATE.md` updated: what shipped, what is next
- [ ] Changelog entry under the new version
- [ ] Version bumped in every file that carries it
- [ ] ADR status updated (if any)
- [ ] Process log finished: totals, errors, causes, fixes, lessons

## Release
- [ ] Working tree clean; no lingering subagents
- [ ] Commit(s) follow conventional commits
- [ ] Tag `v<version>` created and pushed
