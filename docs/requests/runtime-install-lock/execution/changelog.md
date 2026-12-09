# Execution Changelog：运行时安装清理失败

## 1. 交付单元

`runtime-install-lock`（bugfix，请求级）；上游 `spec/spec.md`、`plan/plan.md`。

## 2. 变更文件与符号

| 文件 | 符号 | 行为 |
|---|---|---|
| `src-tauri/src/lib.rs` | `clear_readonly`（新） | 递归清除只读属性 |
| 同上 | `remove_dir_all_tracked`（新） | 逐项删除并返回首个失败路径 + io 错误 |
| 同上 | `remove_dir_resilient`（新） | 6 次重试（含清只读 + 退避）→ 改名旁置 → 后台清理 → 带路径的错误 |
| 同上 | `remove_runtime_dir` | 委托 `remove_dir_resilient(runtime, "旧运行时")` |
| 同上 | `install_runtime_base` | 起始 staging 清理改为严格；收尾改 best-effort |
| 同上 | `install_legacy_pack` | 同上 |
| 同上 | `install_runtime_deps` | `target` 清理改为严格 |
| 同上 | `stop_engine` | Windows 下先 `taskkill /PID <pid> /T /F`，再 `kill` + `wait` |
| 同上 | `install_runtime_blocking` | 安装段包成 `install_result`；失败时删除已下载 pack |

## 3. Introduced-Content Provenance Ledger

| 内容 | 类型 | 授权 | 结论 |
|---|---|---|---|
| 新错误文案「{label}清理失败：{路径} 无法删除（{错误}）；如仍有 VoiceSmith 窗口在运行，请全部关闭后重试」 | 用户可见文案 | F4（`bugfix-source.md` §7）+ B1「无定位信息」 | authorized |
| 其余变更（重试、只读、旁置、进程树、staging/deps 严格清理、失败清理 pack） | 技术实现 | F1/F2/F3/F5/F6（`code-fact-backed`） | `product-content delta: none` |

未新增界面元素、流程分支或权限语义；成功路径文案不变。

## 4. TDD 证据

- 先写 3 个单测（缺失目录 / 嵌套目录 / 只读文件）→ 编译失败（函数不存在）→ 实现后转绿。
- 追加 2 个锁场景用例：
  - `locked_file_is_parked_or_reported_with_path`：独占打开文件后清理 → 目录被改名旁置（Ok 分支）。
  - `locked_path_reports_actionable_error`：独占打开的是**文件本身**，改名也失败 → 返回 Err，且消息包含 `runtime.locked` 与「请全部关闭后重试」。
- 最终：`cargo test --lib` → **17 passed**（含既有 12 个）。

## 5. 关键决策

- 起始清理严格、收尾清理 best-effort：避免「临时目录残留」把已经成功的安装判为失败。
- 旁置目录用后台线程再试 5 次（每次 2 秒），失败仅放弃（运行时缓存可重装）。
- `taskkill` 失败不影响 `kill`/`wait` 兜底；无 pid 时不 panic。

## 6. 已知限制 / 未执行

- 未做 8.9 GB 端到端重装（需重新下载约 3.9 GB 压缩包）；真实安装路径的成功性依赖单测覆盖的清理语义 + 代码审查。
- 本机 `runtime\` 复查时可重命名（报错当时的占用已释放），因此无法在真实安装目录复现同一时刻的锁。

## 7. 建议（不在本次范围）

- 引入单实例（PRD 已列，未实现）：两个实例同时运行会重复占用同一运行时目录。
- 下载断点续传 / pack 复用：失败重试会重新下载 3.9 GB。
- 发布 1.0.1 让已装 1.0.0 的用户拿到该修复。
