# Verification：运行时安装清理失败

## 1. 验证状态

| 项 | 值 |
|---|---|
| 结论 | **pass**（附 §6 未执行声明） |
| 验证环境 | Windows；`cargo test --lib`（17 用例，含 5 个新增）、`cargo check`、`pnpm build` |
| 剩余 blocker | 无 |

## 2. Acceptance Coverage Mapping

| AC | 标准 | 验证方式 | 结果 | 证据 |
|---|---|---|---|---|
| AC1 | `runtime` 内含只读文件时仍能清理 | 单测 | pass | `cleanup_tests::removes_tree_with_read_only_files` |
| AC2 | 目录内有被独占打开的文件时，改名旁置后继续 | 单测 | pass | `cleanup_tests::locked_file_is_parked_or_reported_with_path`（走 Ok 分支，断言原路径不再存在） |
| AC3 | 无法清理时错误含具体路径与建议 | 单测 | pass | `cleanup_tests::locked_path_reports_actionable_error`（断言含 `runtime.locked` 与「请全部关闭后重试」） |
| AC4 | 停止引擎覆盖子树 | 代码审查 | pass（代码级） | `stop_engine` 在 Windows 先 `taskkill /PID <pid> /T /F`（`CREATE_NO_WINDOW`），再 `kill` + `wait` |
| AC5 | staging / deps 清理不静默 | 代码审查 + 单测 | pass | `install_runtime_base` / `install_legacy_pack` 起始 `?`、`install_runtime_deps` `?`；收尾 best-effort |
| AC6 | 安装失败不残留 `runtime-*.7z` | 代码审查 | pass（代码级） | `install_runtime_blocking` 的 `install_result` 失败分支删除 `packs` |
| AC7 | 回归：编译 / 测试 / 前端构建 | 命令 | pass | `cargo test --lib` 17 passed；`cargo check` 0；`pnpm build` 0 |

## 3. 命令证据

| 命令 | 结果 |
|---|---|
| `cargo test --lib --offline`（`src-tauri`） | `17 passed; 0 failed`，退出码 0 |
| `cargo check --offline` | 通过，退出码 0 |
| `pnpm build` | `vue-tsc --noEmit` + vite 通过，退出码 0 |

## 4. 根因与修复对应（工程判断）

| 环节 | 事实 | 修复 |
|---|---|---|
| 失败点 | `remove_runtime_dir` → `fs::remove_dir_all` 返回 access denied，且错误不带路径 | `remove_dir_all_tracked` 记录首个失败路径；`remove_dir_resilient` 重试 + 旁置 + 带路径报错 |
| 暂时性占用 | 现场复查时目录已可重命名 | 6 次重试（200ms 递增退避）+ 清除只读 |
| 持续占用 | 若目录内有运行中映像则不可改名 | 返回含路径的错误，提示关闭其他 VoiceSmith 窗口 |
| 占用方 | 旧引擎子进程不受 `kill()` 控制 | `taskkill /T /F` 结束进程树 |
| 旧残留混入 | staging 清理忽略失败 | 起始清理改为严格，失败即报错 |
| 磁盘残留 | 失败时 pack 不清理 | `install_result` 失败分支删除 pack |

## 5. Verdicts

| Verdict | 结果 | 依据 |
|---|---|---|
| `spec constraint compliance` / `spec constraint assessment` | pass | §7 行为合同逐条落地 |
| `source grounding compliance` / `source grounding assessment` | pass | 仅 F1–F6；无单实例等范围外改动 |
| `design-pattern compliance` / `design-pattern assessment` | pass | Level 1 direct code；3 个私有辅助函数，无新抽象层 |
| `self-healing loop compliance` / `self-healing loop assessment` | pass | 自愈迭代 1 次（新增第 5 个用例时测试模块括号错误 → 立即修复并全绿），无反复 |
| `engineering judgment compliance` / `engineering judgment assessment` | pass | 观察到明确失败点（access denied + 无路径）；机制取自代码事实（`remove_dir_all` 语义、`Child::kill` 局限）；最小机制（重试/旁置/进程树）；回归锁为 5 个单测 |
| `evidence coverage compliance` / `evidence coverage assessment` | pass | 单测覆盖 3 类文件系统场景；未测维度见 §6 |
| `production code quality compliance` / `production code quality assessment` | pass | 无 `unwrap`（测试除外）；错误为中文可展示字符串；无吞错（pack 删除为 best-effort 且不影响主错误） |
| `human review readiness compliance` / `human review readiness assessment` | pass | diff 集中在 `lib.rs`；无调试残留；注释说明 best-effort 语义 |
| `functional-programming compliance` / `functional-programming assessment` | pass | 清理为纯过程函数，无隐藏全局状态 |
| `change-chain integrity` | pass | `stop_engine` 的三个调用点语义不变；`remove_runtime_dir` 两个调用点行为一致 |
| `destructive operation safety compliance` / `destructive operation safety assessment` | pass | 删除范围限定在运行时目录及其 staging/deps；旁置而非强删；不触碰用户项目/输出 |
| `doc-implementation parity compliance` | 不适用 | 未改 README/PRD 中的行为描述 |

## 6. 未执行项

| 项 | 原因 | 替代证据 |
|---|---|---|
| 8.9 GB 端到端重装 | 需重新下载约 3.9 GB 压缩包；本机现场已无锁，无法复现同一时刻的占用 | 单测覆盖只读/独占/旁置/报错四类语义；代码审查覆盖调用点 |
| 真实「另一实例引擎占用」场景 | 需两个实例同时跑到引擎就绪 | 错误分支已由单测验证含路径与建议 |

## 7. Handoff

- 进入 `review`。
- 若要覆盖真实安装路径，建议随 1.0.1 发布后由用户点「重试」确认。
