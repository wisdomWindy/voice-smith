# Verification：运行时固定渠道

## 1. 状态

| 项 | 值 |
|---|---|
| 结论 | **pass** |
| 验证方式 | CI 实跑 + 产物下载实测 + 编译/类型检查 |
| 剩余 blocker | 无 |

## 2. Acceptance Coverage

| AC | 标准 | 验证 | 结果 | 证据 |
|---|---|---|---|---|
| AC1 | `v5-runtime` 存在且含清单 + 分片 | API 查 release | pass | 15 个资产：runtime-bundle、base/core/torch manifests+parts、mac runtime×2、assets manifests×3 |
| AC2 | 清单 URL 指向 `v5-runtime`，无旧版本残留 | 下载 `v5-runtime/runtime-bundle.json` 检查 | pass | 三个组件均为 `.../download/v5-runtime/...`；grep `v1.0.3` 无命中 |
| AC3 | `runtimeManifest()` / `assetsManifest()` 指向渠道 | 代码审查 | pass | `RUNTIME_CHANNEL_TAG = 'v5-runtime'`，两处映射均用 `RUNTIME_CHANNEL_BASE` |
| AC4 | 编译 / 类型检查 | 命令 | pass | `cargo check` 0、`pnpm build` 0 |

## 3. 分片可达性实测

```text
runtime-base.part01                     200
deps-core.part01                        200
deps-torch.part01                       200
deps-torch.part02                       200
runtime-macos-arm64.part01              200
assets-windows-x64-manifest.json        200
```

## 4. 相关度说明

- 旧版本（1.0.0–1.0.2）的清单地址仍指向各自已删除的 release，属于 `request.md` 明确的非目标（升级到 1.0.4 即恢复）。
- 权重清单内部仍指向 `v5-assets`（既有稳定渠道），未改动。

## 5. Verdicts

| Verdict | 结果 |
|---|---|
| `spec constraint compliance` / `assessment` | pass |
| `source grounding compliance` / `assessment` | pass（A1–A4） |
| `design-pattern compliance` / `assessment` | pass（常量替换 + 一个 CI 工作流，无新抽象） |
| `production code quality compliance` / `assessment` | pass（删除不再使用的 `RELEASE_BASE` / `RELEASE_TAG`） |
| `evidence coverage compliance` / `assessment` | pass（CI run + 资产清单 + URL 抽查） |
| `doc-implementation parity compliance` / `assessment` | pass（1.0.4 说明与实现一致） |
| `destructive operation safety compliance` / `assessment` | pass（只新增渠道 release，未删除任何既有资产） |
