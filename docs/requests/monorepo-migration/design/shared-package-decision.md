# Decision：`packages/shared` 的存续规则

## 背景

PRD §14 Q1 的开放问题：`packages/shared` 首版放什么，是否值得独立成包。

## 决策（2026-12-11）

首版保留 `@voicesmith/shared`，只承载**发布渠道契约**：

- `RUNTIME_CHANNEL_TAG` / `RUNTIME_CHANNEL_BASE`
- `RUNTIME_MANIFESTS` / `ASSETS_MANIFESTS` / `runtimeManifest()` / `assetsManifest()`

理由：这块属于**发布基础设施**而不是应用界面逻辑，它的生命周期跟着发布流水线走（`v5-runtime` 渠道），将来 DSH 插件或脚本若需要下载运行时/资产，也应从同一处读取，而不是复制 URL 拼接逻辑。

## 当前消费者

| 包 | 是否引用 |
|---|---|
| `apps/desktop` | 是（`SetupDialog.vue`） |
| `packages/dsh-plugins/sovits-autopilot` | 否 |

**只有一个消费者**。

## 存续规则（可证伪）

到 1.0.5 发布前复核一次：

- 若仍只有 `apps/desktop` 一个消费者 → **降级**：把 `packages/shared/src/manifests.ts` 合并回 `apps/desktop/src/lib/release.ts`，删除 `packages/shared` 与 `@voicesmith/shared` 依赖、`pnpm-workspace.yaml` 中对应条目、`turbo` 图不变（该包无任务）。
- 若出现第二个真实消费者（插件脚本、`scripts/` 工具、独立 SDK）→ 保留，并在此文档记录第二个消费者与引用点。

## 降级步骤（预置，避免届时重新设计）

1. `apps/desktop/src/lib/release.ts` 追加渠道常量与两个函数（内容原样搬）。
2. `SetupDialog.vue` 的 import 改回 `'../lib/release'`。
3. 删除 `packages/shared/`；从 `apps/desktop/package.json` 移除 `"@voicesmith/shared": "workspace:*"`。
4. `pnpm install` 重新生成锁文件；`pnpm build` / `pnpm typecheck` 通过。
5. 更新本文件与 PRD §14 Q1。
