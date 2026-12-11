# Execution Changelog：Monorepo 改造

提交：`1591120 refactor: convert repository to a pnpm + turbo monorepo`

## 1. 结构变更

| 原位置 | 新位置 |
|---|---|
| `src/`、`index.html`、`public/`、`vite.config.ts`、`tsconfig*.json` | `apps/desktop/` |
| `src-tauri/` | `apps/desktop/src-tauri/` |
| `sidecar/` | `services/sidecar/` |
| `dsh-plugins/sovits-autopilot/` | `packages/dsh-plugins/sovits-autopilot/` |
| 根 `package.json` 的应用依赖 | `apps/desktop/package.json` |
| `src/lib/release.ts` 的渠道常量 | `packages/shared/src/manifests.ts`（`release.ts` 只留 `APP_VERSION`） |

`vendor/`、`scripts/`、`docs/`、`.cargo/`、`.github/` 留在根。

## 2. 新增文件

| 文件 | 作用 |
|---|---|
| `pnpm-workspace.yaml` | 工作区：`apps/*`、`packages/*`、`packages/dsh-plugins/*` |
| `turbo.json` | `build`（`dependsOn ^build`、`outputs dist/**`）、`typecheck`、`dev`（persistent） |
| `packages/shared/{package.json,tsconfig.json,src/index.ts,src/manifests.ts}` | 共享契约 |
| `apps/desktop/package.json` | 应用包 `@voicesmith/desktop` |
| `scripts/sync-version.mjs` | 根版本 → 3 个清单同步（幂等） |
| `docs/requests/monorepo-migration/**` | 请求工件 |

## 3. 路径适配

| 位置 | 变更 |
|---|---|
| `apps/desktop/src-tauri/tauri.conf.json` | `resources` → `../../../services/sidecar/7zr.exe`；`beforeDev/BuildCommand` → `pnpm -w run stage:engine && pnpm dev\|build` |
| `apps/desktop/vite.config.ts` | `__APP_VERSION__` 读根 `package.json`（`../../package.json`） |
| `apps/desktop/src-tauri/src/lib.rs` | `project_root()` → `workspace_root()`（向上找 `pnpm-workspace.yaml`，回退三级父目录）；dev 路径 `sidecar` → `services/sidecar`；`seven_zip()` 测试改走 `workspace_root()`；新增 `workspace_root_finds_monorepo_root` 单测 |
| `scripts/stage-engine.mjs` | 目标 → `apps/desktop/src-tauri/resources` |
| `.gitignore` | 新路径 + `.turbo/` |
| `.github/workflows/{ci,release-all,macos-runtime}.yml` | `services/sidecar`、`apps/desktop/src-tauri/Cargo.toml` |
| `scripts/{build-*,package-portable,voicesmith.iss,engine_paths_selfcheck.py}` | 新路径 |
| `README.md`、`PRD.md`、`docs/{packaging,runtime-split,thin-distribution,offline-assets,GPT-SoVITS-integration,ADR-004}.md` | 路径引用更新 |

## 4. 实现期发现并修复

1. **`pnpm-lock` / 工作区安装**：`pnpm install` 后生成 workspace 锁文件；根 `package.json` 增加 `packageManager: pnpm@11.28.5`（Turbo 2 要求）。
2. **本地 dev venv 失效**：目录搬迁后 `services/sidecar/.venv/pyvenv.cfg` 的 `home`/`executable`/`command` 仍指旧 `sidecar/.python311`，启动报 `No Python at ...`。已改写为 `services/sidecar/.python311`（本机环境修复，`.venv` 不入库，不影响 CI/发布）。
3. **Tauri before 命令 cwd**：确认在 `apps/desktop` 下执行，改用 `pnpm -w run stage:engine` 后正常。

## 5. 未执行项

- `tauri build --bundles nsis`（完整安装包）：本机无更新签名私钥，`createUpdaterArtifacts` 会失败；改由 CI 验证（`release-all`）。本地已用 `tauri build --no-bundle` 通过。

## 6. Introduced-Content Provenance Ledger

| 内容 | 类型 | 授权 | 结论 |
|---|---|---|---|
| 目录结构与包边界 | 契约（PRD §3） | A1 | `product-content delta: none` |
| `@voicesmith/shared` 渠道常量 | 契约迁移（PRD Q1 已确认） | A3 | `none` |
| 版本同步脚本 | 工具（PRD §6） | A4 | `none` |
| 工作流路径同步 | 发布基础设施（PRD §8） | A6 | `none` |

无用户可见文案或功能变化。

## 7. 待办清理（2026-12-11 晚）

| 待办 | 处理 | 证据 |
|---|---|---|
| rustfmt 既有违规 | `cargo fmt`（`lib.rs` 141 行、`window.rs` 9 行格式化），独立提交 | `cargo fmt --check` 退出码 0；测试仍 18 passed |
| 完整安装包 | 本地以 `--config` 关闭 `createUpdaterArtifacts` 构建 NSIS：`VoiceSmith_1.0.4_x64-setup.exe` 294.6 MiB，`installer.nsi` 含 `7zr.exe` + 255 条 `upstream` File 指令 | 见 verification §4.1 |
| 发布链路干跑 | `release-all` 增加 `dry_run` 输入；三次干跑修掉 `pnpm/action-setup` 版本冲突与汇总步骤字段问题；7 个构建 job 全绿，`latest` 未变 | 见 verification §4.2 |
| `packages/shared` 存续 | 记录决策与降级步骤（1.0.5 前复核消费者数量） | `design/shared-package-decision.md`、PRD §14 Q1 |

## 8. 开发启动修复（2026-12-11 晚）

发现 `pnpm tauri dev` 启动失败并伴随反复重编译：

- **现象**：`beforeDevCommand` 里的 `pnpm -w run stage:engine` 会重写 `apps/desktop/src-tauri/resources/upstream`（253 个文件），而 Tauri dev 监听整个 `src-tauri` 目录，每批写入都触发一次 “Rebuilding application”。
- **修复**：`tauri.conf.json` 的 `beforeDevCommand` 改为 `pnpm dev`（dev 不需要 staged 资源：Rust 在 debug 下直接使用 `vendor/GPT-SoVITS` 与 `services/sidecar`）。`beforeBuildCommand` 保持 `pnpm -w run stage:engine && pnpm build`，安装包仍包含 `resources/upstream`。
- **验证**：重启后日志只有一次编译，无 “Rebuilding application”；Vite 1420 就绪，窗口与托盘存在，引擎 `Uvicorn running on http://127.0.0.1:10413`。
