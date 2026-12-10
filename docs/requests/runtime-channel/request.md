# Request：运行时分发改用固定渠道（v5-runtime）

## 请求标识

- `request_id`: `runtime-channel`
- 类型：直接变更（发布基础设施 + 前端常量）
- 交付单元：请求级（非拆分）

## 来源

用户 2026-12-10 观察到：旧 release（v1.0.0–v1.0.2）被删除后，仍装在这些版本上的应用首次设置安装运行时失败（`download failed: exit code: 22` = 清单 URL 404）。

用户选择「2」：让运行时/权重清单指向一个固定的稳定 tag，不再随应用版本走。

## 目标

1. 新建固定渠道 release `v5-runtime`，承载：
   - `runtime-bundle.json` 与 `runtime-base/deps-core/deps-torch` 清单与分片
   - `runtime-macos-intel/arm64` 清单与分片（上游存在时）
   - `assets-<platform>-manifest.json`（指向既有 `v5-assets` 权重）
2. 应用改为从 `v5-runtime` 读取运行时/权重清单（`src/lib/release.ts`）。
3. 提供可重跑的 CI 工作流 `runtime-channel.yml`：从任一版本 release 复制运行时资产到 `v5-runtime`，并重写清单内的绝对 URL。

## 完成信号

- `v5-runtime` 存在且包含运行时清单 + 分片，清单内 URL 均指向 `v5-runtime`。
- `src/lib/release.ts` 的 `runtimeManifest()` / `assetsManifest()` 返回 `v5-runtime` 地址。
- 删除任意旧版本 release 不再影响运行时安装（清单与分片都在 `v5-runtime`）。
- `cargo check` / `cargo test` / `pnpm build` 通过。

## 非目标

- 不改变运行时包内容与 `RUNTIME_REVISION`。
- 不改 `latest.json` 更新协议。
- 不恢复已删除的 v1.0.0–v1.0.2 release 资产（旧版本需升级到新版）。
- 不改权重（`v5-assets`）渠道。

## 影响面

- 新增 `.github/workflows/runtime-channel.yml`
- `src/lib/release.ts`
- 版本号 → 1.0.4 + `docs/releases/v1.0.4.md`
