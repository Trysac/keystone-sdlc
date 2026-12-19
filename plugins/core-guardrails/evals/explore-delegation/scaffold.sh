#!/usr/bin/env bash
# Copies the sample project into the eval workspace (the scaffold's cwd).
set -euo pipefail
cp -R "$(dirname "$0")/fixture/." .
