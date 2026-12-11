# Spec：Monorepo 改造

## 1. 交付单元

`monorepo-migration`；上游 `request.md`、`artifacts/prd-snapshot.md`、`docs/prd/monorepo.md`。

## 2. 行为合同（结构等价性）

改造前后必须满足：

| # | 不变量 |
|---|---|
| C1 | 应用功能不变：窗口、托盘（双击/右键菜单）、关闭行为、设置持久化、更新流程 |
| C2 | 发布产物不变：`VoiceSmith-<v>-windows-x64-setup.exe`、`VoiceSmith_<v>_x64-setup.exe.sig`、macOS `.dmg` / `.app.tar.gz`(+sig)、runtime 清单与分片；`latest.json` 结构不变 |
| C3 | 版本真源唯一：根 `package.json`；`tauri.conf.json`、`Cargo.toml`、`apps/desktop/package.json` 由 `scripts/sync-version.mjs` 同步 |
| C4 | `__APP_VERSION__` 取自根版本（不再取应用包版本） |
| C5 | 运行时/资产清单仍指向 `v5-runtime` 渠道，URL 不变 |
| C6 | release 运行时路径解析不变：`install_root()` 仍以 exe 目录为准；本次只改 debug/dev 的仓库根定位 |
| C7 | 包依赖方向：`apps/desktop → packages/shared`；shared 不反向依赖；Python 不在 JS 图内 |

## 3. 目标结构

PRD §3。补充实现约定：

- `apps/desktop/package.json`：`"name": "@voicesmith/desktop"`、`"private": true`、`"version": "1.0.4"`。
- `packages/shared/package.json`：`"name": "@voicesmith/shared"`、`"version": "1.0.4"`、`"exports": { ".": "./src/index.ts" }`、`"types": "./src/index.ts"`。
- `packages/dsh-plugins/sovits-autopilot`：包名与内容不变（`@local/sovits-autopilot`）。
- `services/sidecar`：不改 Python 内容；`7zr.exe` 随包路径变化由 tauri resources 映射承接。

## 4. 任务编排合同

| 命令（根） | 行为 |
|---|---|
| `pnpm install` | 安装全部工作区包（含 `apps/*`、`packages/*`、`packages/dsh-plugins/*`） |
| `pnpm build` | `turbo run build`（desktop 的 `vue-tsc --noEmit && vite build`，产物 `apps/desktop/dist`） |
| `pnpm typecheck` | `turbo run typecheck` |
| `pnpm dev` | `turbo run dev --filter=@voicesmith/desktop`（Vite 1420） |
| `pnpm tauri` | `pnpm --filter @voicesmith/desktop tauri` |
| `pnpm stage:engine` | `node scripts/stage-engine.mjs`（目标 `apps/desktop/src-tauri/resources/upstream`） |

Tauri 构建（`tauri build`）不进入 Turbo 任务图（PRD §5.3）。

## 5. 边界与异常

| 场景 | 期望 |
|---|---|
| Tauri 的 `beforeDevCommand` 在 `apps/desktop` 下执行 | 用 `pnpm -w run stage:engine && pnpm dev` 正常工作 |
| 从 `apps/desktop` 或仓库根运行 cargo | 均解析到根 `.cargo/config.toml`，`target_directory` = 根 `.cache/tauri-target` |
| dev 下定位仓库根 | 向上查找 `pnpm-workspace.yaml`；找不到时回退三级父目录；release 不用该函数的结果 |
| `packages/shared` 被 Vite 直接消费 TS 源码 | `vue-tsc` 与 Vite 均可解析 `@voicesmith/shared` |
| 迁移后首次安装 | `node_modules` 重新链接；`services/sidecar/.venv` 路径变化需重装（文档说明） |

## 6. Pattern 决策

Level 2（复用项目既有模式）：沿用仓库现有脚本与 pnpm 惯例，新增工作区与 Turbo 任务；不引入 monorepo 生成器（Nx）、不写自定义任务运行器。

## 7. 测试策略

- `pnpm install` + `pnpm ls -r --depth -1`（3 个包）
- `pnpm build` / `pnpm typecheck`（含 Turbo 缓存命中）
- `cargo check` / `cargo test --lib`（含 `workspace_root` 新单测）
- `cargo metadata` 验证 `target_directory`
- `pnpm tauri dev` 冒烟（窗口 + 托盘 + 引擎路径）
- 全仓 grep 旧路径残留
- 发布链路静态检查（工作流路径、`stage-engine` 目标、`tauri.conf` resources）
