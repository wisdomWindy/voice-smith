# Architecture Design：Monorepo 改造

## 1. 目标

在不改变应用行为与发布产物的前提下，把单包仓库重排为工作区：`apps/desktop`、`packages/shared`、`packages/dsh-plugins/sovits-autopilot`、`services/sidecar`；`vendor/`、`scripts/` 留根。

## 2. 依赖方向

```text
apps/desktop ──► packages/shared
packages/dsh-plugins/* ──► packages/shared（当前无引用，预留）
packages/shared ──✗──► 任何包
services/sidecar（Python）──✗──► JS 包
vendor/ 与 scripts/ 不参与包图
```

## 3. 文件与目录

| 目标 | 来源 | 说明 |
|---|---|---|
| `apps/desktop/{index.html,src,public,vite.config.ts,tsconfig.json,tsconfig.node.json,package.json}` | 根同名文件 / `src/` | 应用包 |
| `apps/desktop/src-tauri/` | `src-tauri/` | Rust 壳与 tauri 配置 |
| `packages/shared/{package.json,tsconfig.json,src/index.ts,src/manifests.ts}` | 新建 + 从 `src/lib/release.ts` 抽出渠道常量 | 共享契约 |
| `packages/dsh-plugins/sovits-autopilot/` | `dsh-plugins/sovits-autopilot/` | 插件包 |
| `services/sidecar/` | `sidecar/` | Python 服务 |
| `pnpm-workspace.yaml`、`turbo.json`、根 `package.json` 改造 | 新建/改 | 编排 |

## 4. 路径适配（P1–P17 落点）

| 项 | 落点 |
|---|---|
| P1 `frontendDist` | 保持 `../dist`（`apps/desktop/dist`） |
| P2 `bundle.resources` | `"../../../services/sidecar/7zr.exe"` |
| P3 before 命令 | `pnpm -w run stage:engine && pnpm dev` / `... build` |
| P4 `.cargo` | 留根；用 `cargo metadata` 验证；不符则脚本传 `CARGO_TARGET_DIR` |
| P5 `project_root()` | 改 `workspace_root()`：向上找 `pnpm-workspace.yaml`，回退三级父目录；补单测 |
| P6 dev 路径 | `services/sidecar/.venv`、`services/sidecar/app.py`、`services/sidecar/voicesmith-engine` |
| P7 `stage-engine.mjs` | 目标 `repoRoot/apps/desktop/src-tauri/resources` |
| P8 `__APP_VERSION__` | 读 `../../package.json`（根） |
| P9 tsconfig | 迁 `apps/desktop/`；`packages/shared` 独立最小 tsconfig |
| P10 `.gitignore` | 新路径 + `.turbo/` |
| P11–P14 CI/release | 路径改为 `services/sidecar`、`apps/desktop/src-tauri` |
| P15 scripts | `build-*.ps1`、`publish-release.ps1` 路径 |
| P16 根 package.json | 只留 turbo/typescript + 编排脚本 |
| P17 插件 | 迁入 `packages/dsh-plugins/`，包名不变 |

## 5. 状态与数据拓扑

无运行时状态变化。构建态数据：
- `node_modules`：pnpm workspace 软链（根 + 各包）。
- `.cache/tauri-target`：cargo/Tauri 产物（不变，供 release 工作流收集）。
- `.turbo/`：Turbo 本地缓存（新增，gitignore）。
- `apps/desktop/dist`：前端产物（原 `dist`）。

## 6. 版本流

```text
root package.json (1.0.4)
   ├─ sync-version.mjs → apps/desktop/package.json
   ├─ sync-version.mjs → src-tauri/tauri.conf.json
   └─ sync-version.mjs → src-tauri/Cargo.toml
vite.config.ts 读根版本 → __APP_VERSION__
发布工作流读根版本 → tag / 安装包命名
```

## 7. 发布链路

- `release-all` / `release.yml` / `macos-runtime` 仅改路径，产物名与结构不变。
- `runtime-channel` 无本地路径依赖，不动。
- 安装包内 resources（`7zr.exe`、`upstream/`）由 `tauri.conf.json` 映射，路径更新后需在 AC7 验证。

## 8. 迁移与回滚

- 一次性搬家，`git mv` 保留历史；建议 3 个提交（骨架 / 移动 / 适配），整体一起合并。
- 回滚 = revert 该组提交；`vendor/`、`docs/`、运行时渠道均未变。

## 9. 扩展缝与拒绝项

- 拒绝：Nx、monorepo 生成器、跨包发布到 npm、给 shared 造无消费者的抽象。
- 预留：Turbo 远端缓存（后续）、`packages/shared` 增加真实共享契约（出现第二个消费者时）。

## 10. 架构风险

| 风险 | 缓解 |
|---|---|
| cargo target-dir 解析变化 | `cargo metadata` 验证；必要时显式 `CARGO_TARGET_DIR` |
| Tauri before 命令 cwd 不在 `apps/desktop` | 用 `pnpm -w`，并实测 `tauri dev` |
| `@voicesmith/shared` 解析失败 | 先 `exports` 指向 `src/index.ts`；失败则加 tsconfig paths |
| CI 路径遗漏 | AC8 全仓 grep + 至少一次 `release-all` 干跑 |
