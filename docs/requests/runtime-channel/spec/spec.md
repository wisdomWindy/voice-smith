# Spec：运行时固定渠道

## 1. 交付单元

`runtime-channel`；上游 `request.md`、`artifacts/prd-snapshot.md`。

## 2. 行为合同

### C1 渠道 release

- 固定 tag：`v5-runtime`。
- 内容：`runtime-bundle.json`、`runtime-*-manifest.json`、`runtime-*.part*`、`deps-*-manifest.json`、`deps-*.part*`、`assets-<platform>-manifest.json`。
- 清单内的绝对 URL 必须重写为指向 `v5-runtime`（防止 `v1.0.x` 被删后断链）。

### C2 应用指向

- `src/lib/release.ts`：运行时清单与权重清单都拼在 `RUNTIME_CHANNEL_BASE`（`v5-runtime`）。
- 删除 `RELEASE_BASE`（不再按版本拼清单）。

### C3 CI 工作流

- 新增 `.github/workflows/runtime-channel.yml`（`workflow_dispatch`，输入 `source_version`、`channel_tag`）。
- 步骤：建/取渠道 release（草稿）→ 从 `v<source>` 下载运行时资产 → 重写清单 URL → 上传（clobber）→ 转正。

## 3. 边界

| 场景 | 期望 |
|---|---|
| 渠道 release 已存在 | 复用，覆盖同名资产 |
| 源版本缺 mac 运行时 | 只复制存在的资产，不报错 |
| 清单无 `v<source>` 前缀 | 原样上传 |
| 删除旧版本 release | 运行时安装不受影响 |

## 4. 非目标

运行时包内容、`RUNTIME_REVISION`、`latest.json`、`v5-assets`、旧 release 恢复。

## 5. Pattern 决策

Level 1：新增一个工作流 + 常量替换；`release.ts` 只改 base 常量，不引入解析逻辑。

## 6. 测试

- 工作流实跑一次，核对 `v5-runtime` 资产与清单 URL。
- `pnpm build`（类型）、`cargo check` / `cargo test`（未改 Rust，回归确认）。
