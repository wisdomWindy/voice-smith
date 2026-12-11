# Request：Monorepo 改造

## 请求标识

- `request_id`: `monorepo-migration`
- 类型：PRD 驱动（源：`docs/prd/monorepo.md`）
- 交付单元：请求级（非拆分；PRD §13 里程碑在单请求内顺序完成）

## 来源

- `docs/prd/monorepo.md`（PRD v1.0，2026-12-11，已提交 `192d84d`）
- 用户确认：标准分层 / pnpm workspaces + Turborepo / 单一版本 / 一次性搬家；`packages/shared` 按建议先承载发布渠道契约

## 目标

把单包仓库改造为 monorepo：`apps/desktop`（Vue + Tauri）、`packages/shared`、`packages/dsh-plugins/sovits-autopilot`、`services/sidecar`；`vendor/`、`scripts/` 留根。用 pnpm workspaces + Turborepo 编排，版本以根 `package.json` 为唯一真源。

## 完成信号

- PRD §10 的 AC1–AC10 全部通过。
- 发布产物（安装包、`.sig`、`.app.tar.gz`、runtime 清单）与 1.0.4 同名同结构，`latest.json` 协议不变。
- 应用功能不变：窗口、托盘右键菜单、关闭行为、运行时渠道全部照旧。

## 非目标

PRD §12 全部；不改业务逻辑与 UI，不动 `vendor/` 内容，不拆包发布 npm。

## 影响面

目录结构、根与包 `package.json`、`pnpm-workspace.yaml`、`turbo.json`、`tsconfig`、`tauri.conf.json` 相对路径、`lib.rs` 的 dev 根路径解析、`stage-engine.mjs`、`.cargo/config.toml`（验证）、`.gitignore`、5 个 GitHub 工作流、`scripts/*.ps1`、README/文档路径。
