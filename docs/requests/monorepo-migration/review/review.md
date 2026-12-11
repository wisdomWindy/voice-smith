# Review：Monorepo 改造

## 1. 发现

### blocking

无。

### non-blocking

| ID | 发现 | 处理 |
|---|---|---|
| N1 | `apps/desktop/src-tauri/src/lib.rs` 中 `install_root()` 存在**改造前就有的** rustfmt 违规（`{    if cfg!` 单行），`cargo fmt --check` 会报 | **已处理**：`cargo fmt` 全量格式化（独立提交），`cargo fmt --check` 通过 |
| N2 | `@voicesmith/shared` 目前只有一个消费者（desktop） | PRD §14 Q1 已决策并落地：保留包承载跨包/跨语言边界契约；`design/shared-package-decision.md` 记录 1.0.5 前的复核与降级步骤 |
| N3 | 完整 NSIS 安装包未在本机构建（无签名私钥） | **已处理**：本地 `--no-bundle` 与 `--config` 关闭签名后构建 NSIS 均成功；CI `release-all` 干跑验证新路径，真发布仍由 `release-all` 带签名执行 |
| N4 | 本机 `services/sidecar/.venv/pyvenv.cfg` 修复属于环境修复，未入库 | 文档已说明；新克隆环境按 README 重建 venv 即可 |

## 2. 复核要点

| 检查 | 结论 |
|---|---|
| 包依赖方向是否符合 §4.2 | 是：仅 `apps/desktop → @voicesmith/shared` |
| 是否残留按版本拼接的清单地址 | 否：渠道常量集中在 `packages/shared` |
| `__APP_VERSION__` 是否取根版本 | 是（`vite.config.ts` 读 `../../package.json`），AC9 已核对 |
| Rust release 路径是否被改变 | 否：仅 debug 分支改用 `workspace_root()`；release 仍用 `current_exe()` 父目录 |
| 是否有测试为保留旧代码而改 | 否：`seven_zip()` 改走 `workspace_root()`，与实现一致 |
| 工作流是否只改路径、不改产物语义 | 是 |
| 是否有调试/临时代码残留 | 无（诊断用的临时输出未写入源码） |
| `.gitignore` 是否正确覆盖新路径 | 是（`resources/upstream/`、`.venv`、`dist`、`.turbo`） |
| 迁移是否可回滚 | 是：单个提交 `1591120`，revert 即回滚 |

## 3. Verdicts

| Verdict | 结果 |
|---|---|
| `self-healing loop assessment` | pass（迭代 2 次，均在 execute 内闭环） |
| `clean-code assessment` | pass |
| `source grounding assessment` | pass |
| `design-pattern assessment` | pass |
| `production code quality assessment` | pass |
| `code review checklist assessment` | pass |
| `human review readiness assessment` | pass（258 文件重命名 + 新增，diff 可按目录说明拆分阅读） |
| `change-chain integrity assessment` | pass |
| `destructive operation safety assessment` | pass |
| `workflow-efficiency assessment` | pass（S3 全量工件，未跳 gate） |

## 4. Merge Readiness

- blocking：0
- 结论：merge-ready（已推送到 `main`，`1591120`）。
