---
paths:
  - "**/generators/**"
  - "**/tk_assets/**"
  - "**/schema/**"
  - "**/manifest*"
  - "**/palette/**"
---
# Assets as code
- One generator per asset family; parameters in data files, not in code branches.
- Manifest is the index: id, generator, seed, license, budgets, targets; schema-validated.
- Changing a generator re-exports affected assets and updates their hashes in one commit.
- Third-party assets only with the license recorded (THIRD_PARTY / LICENSE-ASSETS).
- Large binaries via release artifacts or LFS per repo policy, never plain git churn.
- Stats (tris, materials, texture px) printed by script for review; never open binaries in main.
