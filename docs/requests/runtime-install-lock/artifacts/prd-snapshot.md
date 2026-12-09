# Source Snapshot：运行时安装清理失败（下游可消费版）

## 1. 来源摘要

VoiceSmith 1.0.0 首次设置安装运行时，在解压阶段失败，错误为「无法清理旧运行时，可能仍被 VoiceSmith 占用；请重启应用后重试: 拒绝访问。 (os error 5)」。用户要求修复。

- 缺陷原文与现场：`artifacts/bugfix-source.md`（B1–B5，§5 本机现场，§6 代码事实）
- 本文件是下游 `spec` / `plan` / `verify` / `review` 的规范化输入

## 2. 允许的修复范围（closed-world allowlist）

| ID | 内容 | 标签 |
|---|---|---|
| F1 | 删除旧运行时目录：重试 + 清除只读属性，能自愈暂时性占用 | `source-backed`（expected behavior） |
| F2 | 重试仍失败时改名旁置并继续安装，旁置目录尽力清理 | `source-backed`（expected behavior「自行恢复」） |
| F3 | 停止引擎时结束其子进程树并等待退出 | `code-fact-backed`（C2 根因） |
| F4 | 最终失败时错误包含具体路径 + 处置建议 | `source-backed`（B1 无定位信息） |
| F5 | staging / deps 清理失败不静默忽略 | `code-fact-backed`（C3/C6） |
| F6 | 安装失败时清理已下载 pack | `code-fact-backed`（C4 磁盘残留） |

## 3. 明确不做

单实例限制、安装流程/文案改版、下载断点续传与 pack 复用、运行时包/REVISION 变更、前端改动（见 `bugfix-source.md` §8）。

## 4. 可观察验收

- AC1：`runtime` 目录内含只读文件时，安装仍能完成（不再 `os error 5`）。
- AC2：`runtime` 目录被一个存活进程占用（模拟）时，安装能通过改名旁置继续，旧目录被旁置且应用可继续。
- AC3：确实无法清理时，错误信息含具体路径与被占用提示。
- AC4：`stop_engine` 结束引擎时，其子进程不再残留（模拟子进程被一并结束）。
- AC5：`runtime-staging` / `deps` 残留不会静默混入新安装（清理失败会显式报错或被清理）。
- AC6：安装失败后不残留 `runtime-*.7z` 下载包。
- AC7：`cargo test` / `cargo check` / `pnpm build` 通过，成功安装路径行为不变。

## 5. 风险与不变量

- 不变量：成功路径行为不变；`RUNTIME_REVISION` 校验、`runtime_status` 判定、`restart_engine` 语义不变。
- 风险：`stop_engine` 增强后若误杀无关进程；改名旁置若留下大量孤儿目录；错误文案变化影响用户理解。
