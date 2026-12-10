# Plan：运行时固定渠道

| ID | 任务 | 文件 | 状态 |
|---|---|---|---|
| T1 | 新增 `runtime-channel.yml`（建渠道 release、下载源资产、重写 URL、上传、转正） | `.github/workflows/runtime-channel.yml` | pending |
| T2 | `release.ts` 改为固定渠道 base，移除按版本拼接 | `src/lib/release.ts` | pending |
| T3 | 触发工作流生成 `v5-runtime`，核对资产与清单 URL | — | pending |
| T4 | 版本 1.0.4 + 发布说明 + 编译/测试/构建 | 版本文件、`docs/releases/v1.0.4.md` | pending |

## 约束

- 不改 Rust 逻辑。
- 渠道 tag 常量两处保持一致（工作流默认值 + `release.ts`）。
- 旧版本不恢复。
