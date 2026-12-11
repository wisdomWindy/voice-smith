# Task Board：Monorepo 改造

| ID | 任务 | 状态 | 证据 |
|---|---|---|---|
| T1 | 骨架：`pnpm-workspace.yaml`、`turbo.json`、根 `package.json`、`.gitignore` | done | `pnpm ls -r --depth -1` 列出 4 个条目（根 + 3 包） |
| T2 | 目录搬迁（`git mv`） | done | `git status` 258 files changed，全部为 rename + 新增 |
| T3 | 包清单与 `packages/shared` 契约 | done | `@voicesmith/shared` 被 `SetupDialog` 消费，`pnpm build` 通过 |
| T4 | 路径适配：tauri.conf、vite、lib.rs、stage-engine、cargo target | done | `cargo metadata`、`pnpm stage:engine`、`tauri build --no-bundle` |
| T5 | CI/发布工作流、脚本、文档路径 | done | 全仓残留扫描为空 |
| T6 | `scripts/sync-version.mjs` | done | 二次运行幂等 |
| T7 | 验证（AC1–AC10） | done | 见 `verification/verification.md` |
