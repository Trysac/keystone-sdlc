---
paths:
  - "**/*.tsx"
  - "**/*.jsx"
  - "**/components/**"
---
# Components
- One component per file; named export; props typed with interface.
- State local first; lift only when 2+ siblings need it.
- Never fetch in presentational components → container/hook owns data.
- Never inline colors/spacing/font sizes → design tokens.
- Every interactive element: accessible name, keyboard operable, visible focus.
- Memoize only after measuring; never preemptive `useMemo`/`useCallback`.
- Lists: stable `key` from data id, never index for reorderable lists.
- Effects: cleanup subscriptions/timers; never derive state in effects → compute in render.
- Colocate test and story: `X.test.tsx`, `X.stories.tsx`.
