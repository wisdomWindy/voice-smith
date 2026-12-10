# Execution Changelog：运行时固定渠道

## 1. 变更文件

| 文件 | 变更 |
|---|---|
| `.github/workflows/runtime-channel.yml`（新） | 从指定版本 release 复制运行时/权重清单与分片到固定渠道 `v5-runtime`，重写清单内绝对 URL，上传并转正 |
| `src/lib/release.ts` | 运行时/权重清单 base 改为 `RUNTIME_CHANNEL_BASE`（`v5-runtime`）；移除按版本拼接的 `RELEASE_BASE` 与未使用的 `RELEASE_TAG` |
| `docs/releases/v1.0.4.md` | 发布说明 |
| 版本文件 | 1.0.3 → 1.0.4 |

## 2. 执行结果

- 工作流 run 48482368753 成功，`v5-runtime` release 创建并含 15 个资产。
- `runtime-bundle.json` 内三个组件的 manifest URL 已全部指向 `v5-runtime`，无 `v1.0.3` 残留。
- 抽查 `runtime-base.part01` / `deps-core.part01` / `deps-torch.part01/02` / `runtime-macos-arm64.part01` / `assets-windows-x64-manifest.json`：全部 HTTP 200。
- `pnpm build`、`cargo check`（`Cargo.lock` 同步 1.0.4）通过。

## 3. Introduced-Content Provenance Ledger

| 内容 | 类型 | 授权 | 结论 |
|---|---|---|---|
| 清单来源改为 `v5-runtime` | 技术实现 | A1 | `product-content delta: none` |
| 新增渠道工作流 | 技术实现 | A2/A3 | `none` |
| `v5-runtime` 渠道 release | 发布资产（非 UI） | A2 | `none` |

无用户可见文案变化。

## 4. 后续约束

- 运行时包变更（`RUNTIME_REVISION` 提升）时必须重跑 `runtime-channel`（`source_version` 填新版本），否则旧渠道仍是旧包。
- 不要删除 `v5-runtime` release。
