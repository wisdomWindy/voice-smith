# Source Snapshot：Monorepo 改造

## 1. 来源索引

| ID | 来源 | 内容 |
|---|---|---|
| S1 | `docs/prd/monorepo.md` §0 | 四项已确认决策（分层 / 工具 / 版本 / 搬家方式） |
| S2 | PRD §2.2 | 17 项路径耦合清单 P1–P17 |
| S3 | PRD §3–§4 | 目标结构、包职责与依赖规则 |
| S4 | PRD §5–§6 | pnpm + Turbo 任务、单一版本真源与同步脚本 |
| S5 | PRD §7–§8 | 路径适配与发布流水线影响 |
| S6 | PRD §9 | 9 步迁移顺序 |
| S7 | PRD §10 | AC1–AC10 |
| S8 | 用户 2026-12-11 | 「根据你的建议来就行」→ `packages/shared` 先承载发布渠道契约 |

## 2. 允许的改造范围（closed-world）

| ID | 内容 | 标签 |
|---|---|---|
| A1 | 目录搬迁：`src`/`index.html`/`public`/`vite.config.ts`/`tsconfig*` → `apps/desktop`；`src-tauri` → `apps/desktop/src-tauri`；`sidecar` → `services/sidecar`；`dsh-plugins/sovits-autopilot` → `packages/dsh-plugins/sovits-autopilot` | `source-backed`（S1/S3） |
| A2 | 新增 `pnpm-workspace.yaml`、`turbo.json`、根脚本编排 | `source-backed`（S1/S4） |
| A3 | `packages/shared` 承载 `v5-runtime` 渠道常量与清单 URL 构造 | `source-backed`（S1/S8） |
| A4 | 根版本为唯一真源；新增 `scripts/sync-version.mjs` | `source-backed`（S4） |
| A5 | 全部路径适配（P1–P17） | `source-backed`（S2/S5） |
| A6 | 发布工作流路径同步，产物结构不变 | `source-backed`（S5） |

## 3. 明确不做

PRD §12：功能/UI、Rust 业务逻辑、Python 业务代码、产物格式与版本号语义、`vendor` 内容、npm 发布、Nx。

## 4. 可观察验收

PRD §10 AC1–AC10，验证方式见本请求 `verification/verification.md`。
