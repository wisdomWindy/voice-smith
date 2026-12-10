# Source Snapshot：运行时固定渠道

## 1. Verbatim Source Evidence Index

| ID | 来源 | 原文 / 事实 |
|---|---|---|
| S1 | 用户 2026-12-10 | 截图错误：`download failed: exit code: 22 (curl code 22)`，阶段「读取运行时清单 2%」 |
| S2 | 实测（2026-12-10） | `v1.0.3/runtime-bundle.json` → 200；`v1.0.2` / `v1.0.1` → **404**；API 显示这三个版本的 release 已被删除（tag 仍在） |
| S3 | 用户 2026-12-10 | 选择方案「2」：让运行时/权重清单指向固定稳定 tag，不再随版本走 |

## 2. 关键事实

| 事实 | 内容 |
|---|---|
| `src/lib/release.ts` | `RELEASE_BASE = .../download/v${APP_VERSION}`；运行时与权重清单都拼在这个 base 上 |
| `runtime-bundle.json` | 内部 `components[].manifest` 为**绝对 URL**，指向生成它的那个 release |
| `assets-<platform>-manifest.json` | 内部 `parts[].url` 指向 `v5-assets`（已是稳定渠道） |
| 结论 | 清单受版本绑定，删旧 release 即打挂旧版本的运行时安装 |

## 3. Closed-World Scope Allowlist

| ID | 内容 | 标签 |
|---|---|---|
| A1 | 运行时/权重清单从固定渠道 `v5-runtime` 读取 | `source-backed`（S3） |
| A2 | `v5-runtime` 承载清单与分片，清单 URL 指向自身 | `source-backed`（S3「不再随应用版本走」） |
| A3 | CI 工作流可从版本 release 复制并重写清单 | `code-fact-backed`（实现手段，A2 的落地） |
| A4 | 旧版本 v1.0.0–v1.0.2 不再恢复，用户升级到 1.0.4 | `source-derived`（S3 选择 2 而非 1） |

## 4. 非目标

运行时包内容、`RUNTIME_REVISION`、`latest.json` 协议、`v5-assets` 权重渠道、旧 release 恢复。

## 5. 可观察验收

- AC1：`v5-runtime` release 存在，含 `runtime-bundle.json` + 三个组件清单 + 全部分片。
- AC2：`v5-runtime` 内清单的 URL 全部指向 `v5-runtime`（无 `v1.0.x` 残留）。
- AC3：`runtimeManifest()` / `assetsManifest()` 输出 `v5-runtime` 地址。
- AC4：`cargo check` / `cargo test` / `pnpm build` 通过。
