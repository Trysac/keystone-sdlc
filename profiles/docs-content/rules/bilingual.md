---
paths:
  - "**/*.es.md"
  - "**/README.es.md"
  - "**/es/**"
  - "**/en/**"
  - "**/i18n/**"
---
# Bilingual pairs
- EN and ES files share a name stem (`X.md` / `X.es.md`) and heading structure.
- Change one → update the other in the same commit, or add `stale: true` in front matter.
- Translate meaning; keep code, paths and identifiers untranslated.
- Glossary terms consistent across docs; add new terms to the glossary file.
