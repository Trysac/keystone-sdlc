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

evals:
    {{py}} evals/run_evals.py

# Scaffold a project with a profile: just init ../my-app library-cli
init target profile:
    {{py}} scripts/init-project.py --project {{target}} --profile {{profile}}

# Plugin eval A/B (needs a shell sandbox: Linux/macOS/WSL for Bash cases)
eval-plugins plugin="plugins/core-guardrails":
    claude plugin eval {{plugin}} --ablation with-without --no-publish --allow-tools Bash

# Archive evals costing >+10% without verified quality gain (add apply="--apply")
eval-prune apply="":
    {{py}} scripts/eval-prune.py {{apply}}
