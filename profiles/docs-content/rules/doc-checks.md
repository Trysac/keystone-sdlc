---
paths:
  - "**/*.md"
  - "**/*.mdx"
  - "**/docs/**"
---
# Doc checks
- Front matter has the repo schema's required fields; validate after edit.
- Relative links and anchors must resolve; external links checked in batch, not per edit.
- Headings: one H1, no skipped levels; tables over long prose for comparisons.
- Every number, date, price or quote has a source link or file reference.
- Diagrams as text (Mermaid/SVG source) when possible; exported images regenerated from source.
