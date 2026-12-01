---
paths:
  - "**/*.cs"
  - "Assets/**"
  - "Packages/manifest.json"
---
# Unity C#
- Cache `GetComponent` results in `Awake`. Never `GetComponent`/`Find*` in `Update`.
- Never allocate in `Update`/`FixedUpdate` (LINQ, `new`, string concat) → pool/reuse.
- Serialize via `[SerializeField] private`. Never public fields for inspector wiring.
- Never edit `.meta` GUIDs → rename/move through Unity.
- Physics in `FixedUpdate`; input in `Update`.
- Async: `Awaitable`/coroutines on main thread; never touch Unity API off-thread.
- Assembly definitions per module; no circular refs.
- Tests: EditMode for logic, PlayMode for behavior; `[UnityTest]` returns `IEnumerator`.
- Never commit `Library/`, `Temp/`, `obj/`.
- Verify: headless `Unity.exe -batchmode -nographics -runTests -testPlatform EditMode -quit`.
