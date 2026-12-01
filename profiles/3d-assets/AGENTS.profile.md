# Profile: 3d-assets (variant A)
- Default A: 20–40 line brief; B for generators and schemas shared by many assets.
- Assets generated from code (Blender Python, procgen); the script is the asset, exports are build output.
- Verify by headless render to file (`blender -b ... -P`), view once; no render loops.
- Budgets per asset in the manifest: triangles, materials, texture size; exceeding fails the build.
- Never read exports, textures or `.blend` in main; inspect via scripts that print stats.
- Deterministic: seed stored per asset; same seed + script = same output hash.
- Manifest lists every asset with source, license, budget and export targets.
- `dist/` `exports/` `*.blend` `*.glb` `*.fbx` `*.png` `*.exr` `node_modules/` denied.
- Rules: `.claude/rules/assets-as-code.md` `headless-render.md`.
