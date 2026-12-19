# Keystone SDLC task runner (WSL/Linux/macOS). On Windows run the python commands directly.
set shell := ["bash", "-euo", "pipefail", "-c"]

py := "python3"

default:
    @just --list

# Full validation gate
verify:
    {{py}} scripts/verify.py

test:
    {{py}} -m unittest discover -s tests -t .

budgets:
    {{py}} scripts/audit-budgets.py

budgets-delta:
    {{py}} scripts/audit-budgets.py --delta

# Forensic usage audit of local Claude Code transcripts
audit hours="48":
    {{py}} scripts/audit_48h.py --hours {{hours}}

# Claude Code spend per git branch (merged / open / gone) for this repo
cost-per-change days="30":
    {{py}} scripts/audit-changes.py --repo . --days {{days}}

evals:
    {{py}} evals/run_evals.py

# Scaffold a project with a profile: just init ../my-app library-cli
init target profile:
    {{py}} scripts/init-project.py --project {{target}} --profile {{profile}}

# Plugin eval A/B -> markdown evidence (docs/EVIDENCE.md). Bash cases need a shell
# sandbox (Linux/macOS/WSL); on Windows they are reported as "not measured".
eval-plugins plugin="plugins/core-guardrails" out=".claude/tmp/ab":
    mkdir -p {{out}}
    claude plugin eval {{plugin}} --ablation with-without --scaffold --trust-plugin --no-publish --allow-tools Bash --max-cost-usd 5 --threshold 0 --json {{out}}/result.json --report {{out}}/report.html
    {{py}} scripts/ab-report.py {{out}}/result.json

# Archive evals costing >+10% without verified quality gain (add apply="--apply")
eval-prune apply="":
    {{py}} scripts/eval-prune.py {{apply}}
