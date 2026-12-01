---
paths:
  - "**/*.cpp"
  - "**/*.h"
  - "**/*.uproject"
  - "Source/**"
---
# Unreal C++
- `UPROPERTY`/`UFUNCTION` on every reflected member. Missing macro → GC bugs.
- Never raw owning pointers to `UObject` → `TObjectPtr`, `TWeakObjectPtr`.
- Never `Tick` by default → disable `PrimaryActorTick.bCanEverTick` unless needed.
- Prefer `TArray`/`TMap`/`FString` over STL.
- Include order: own header first, then engine, then project. IWYU.
- Never edit `Intermediate/`, `Saved/`, `Binaries/` (denied).
- Build headless: `UnrealBuildTool <Target> Win64 Development -Project=<uproject>`.
- Hot reload unreliable → full rebuild after header changes.
- Tests: Automation framework `Automation RunTests <Filter>` via `-ExecCmds`.
