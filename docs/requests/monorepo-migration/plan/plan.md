# Plan：Monorepo 改造

## 1. 交付顺序

### T1 — 骨架与工作区

- 新增 `pnpm-workspace.yaml`（`apps/*`、`packages/*`、`packages/dsh-plugins/*`）。
- 新增 `turbo.json`：`build`（`dependsOn: ["^build"]`，`outputs: ["dist/**"]`）、`typecheck`、`dev`（`cache:false`、`persistent:true`）。
- 根 `package.json`：private、version 1.0.4、devDeps `{ turbo, typescript }`、编排脚本（dev/build/typecheck/tauri/stage:engine/check:engine/preview）。
- `.gitignore`：新增 `apps/desktop/src-tauri/target/`、`services/sidecar/.venv/`、`services/sidecar/.python311/`、`services/sidecar/voicesmith-engine/`、`.turbo/`；保留 `dist`、`dist-assets/`、`.cache/`。
- 验收：文件存在，`pnpm-workspace.yaml` 能匹配 3 个包。

### T2 — 目录搬迁（`git mv`）

- `src` → `apps/desktop/src`
- `index.html`、`public`、`vite.config.ts`、`tsconfig.json`、`tsconfig.node.json` → `apps/desktop/`
- `src-tauri` → `apps/desktop/src-tauri`
- `sidecar` → `services/sidecar`
- `dsh-plugins/sovits-autopilot` → `packages/dsh-plugins/sovits-autopilot`
- 删除空的 `dsh-plugins/`
- 验收：`git status` 显示重命名；`apps/desktop`、`services`、`packages` 结构正确。

### T3 — 包清单

- `apps/desktop/package.json`（新）：`@voicesmith/desktop`、依赖 vue/pinia/vue-router/@tauri-apps/*、devDeps `@tauri-apps/cli`/`@vitejs/plugin-vue`/`typescript`/`vite`/`vue-tsc`、scripts `dev`/`build`/`typecheck`/`tauri`。
- `packages/shared/package.json`（新）：`@voicesmith/shared`、`exports`/`types` 指向 `src/index.ts`。
- `packages/shared/src/manifests.ts`：从 `src/lib/release.ts` 抽出的 `RUNTIME_CHANNEL_TAG`/`RUNTIME_CHANNEL_BASE`/`RUNTIME_MANIFESTS`/`ASSETS_MANIFESTS`/`runtimeManifest`/`assetsManifest`。
- `packages/shared/src/index.ts`：re-export。
- `packages/shared/tsconfig.json`（最小）。
- `apps/desktop/src/lib/release.ts`：只保留 `APP_VERSION`（读 `__APP_VERSION__`）。
- `apps/desktop/src/components/SetupDialog.vue`：`runtimeManifest`/`assetsManifest` 改从 `@voicesmith/shared` 导入。

### T4 — 路径适配

- `apps/desktop/src-tauri/tauri.conf.json`：`resources` → `../../../services/sidecar/7zr.exe`；`beforeDev/BuildCommand` → `pnpm -w run stage:engine && pnpm dev|build`。
- `apps/desktop/vite.config.ts`：版本读 `../../package.json`。
- `apps/desktop/src-tauri/src/lib.rs`：`project_root()` → `workspace_root()`（向上找 `pnpm-workspace.yaml`，回退三级父目录）；dev 路径 `sidecar` → `services/sidecar`；补单测。
- `scripts/stage-engine.mjs`：`resourceRoot` → `repoRoot/apps/desktop/src-tauri/resources`。
- 验证 `.cargo/config.toml` 仍使 `target_directory` = 根 `.cache/tauri-target`。

### T5 — 发布与 CI

- `ci.yml`：`services/sidecar`、`apps/desktop/src-tauri`。
- `release-all.yml`：`working-directory`、requirements、`services/sidecar/dist`。
- `release.yml`：安装包收集路径（按 T4 实测结果）。
- `macos-runtime.yml`：同 release-all。
- `scripts/*.ps1`：`sidecar/`、`src-tauri/` 路径。
- `README.md`、`docs/**` 中的旧路径引用。

### T6 — 版本同步脚本

- `scripts/sync-version.mjs`：把根版本写入 `tauri.conf.json`、`Cargo.toml`、`apps/desktop/package.json`（幂等）。

### T7 — 验证

- `pnpm install`、`pnpm ls -r --depth -1`、`pnpm build`（两次看缓存）、`pnpm typecheck`。
- `cargo check` / `cargo test --lib`（`--manifest-path`）。
- `cargo metadata` 看 `target_directory`。
- `pnpm tauri dev` 冒烟（窗口 + 托盘右键 + 引擎路径）。
- 全仓 grep 旧路径。
- `pnpm tauri build --bundles nsis`（有签名密钥时）验证 resources。

## 2. 风险与回退

- 每个任务独立可回滚；整体回退 = revert 本组提交。
- 若 `@voicesmith/shared` 解析失败：改用 tsconfig paths 映射。
- 若 cargo target-dir 变化：脚本显式 `CARGO_TARGET_DIR`。

## 3. 完成条件

PRD AC1–AC10 全部有证据；`state.json` 进入 `complete`。
