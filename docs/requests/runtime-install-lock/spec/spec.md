# Spec：运行时安装清理失败（bugfix）

## 1. 交付单元

- `request_id`: `runtime-install-lock`（请求级，非拆分）
- 上游：`request.md`、`artifacts/bugfix-source.md`、`artifacts/code-context.md`

## 2. 背景与目标

1.0.0 首次设置安装运行时，`install_runtime_base` 在解压后调用 `remove_runtime_dir` 删除旧运行时目录，`fs::remove_dir_all` 遇到占用/只读文件返回 `拒绝访问 (os error 5)`，错误信息不含路径，用户只能看到「请重启应用后重试」。目标是让该步骤**自愈**，并在无法自愈时给出可定位的错误。

## 3. In Scope

F1 重试 + 只读属性处理；F2 改名旁置；F3 引擎进程树停止；F4 错误带具体路径；F5 staging/deps 清理不静默；F6 安装失败清理已下载 pack。

## 4. Out of Scope

单实例限制、安装流程/文案改版、下载断点续传与 pack 复用、运行时包与 `RUNTIME_REVISION` 变更、前端改动。

## 5. 触发与前置

- 触发：`install_runtime`（含「重试」）进入运行时安装阶段。
- 前置：安装目录（`install_root()`，release 为 exe 所在目录）可能已有 `runtime/`、`runtime-staging/`、`runtime-*.7z` 残留。

## 6. Source Grounding

| 行为 | 标签 | 来源 |
|---|---|---|
| 清理应能自愈暂时性占用 | `source-backed` | B1 observed vs expected（`bugfix-source.md` §3） |
| 无法清理时报具体路径 | `source-backed` | B1（错误无定位信息） |
| 引擎停止需覆盖子进程 | `code-fact-backed` | C2 |
| staging/deps 清理失败不静默 | `code-fact-backed` | C3/C6 |
| 失败时清理已下载 pack | `code-fact-backed` | C4；§5 现场 3.9 GB 残留 |
| 错误文案中文、可直接展示 | `code-fact-backed` | 现有命令契约（`Err(String)` 直出 UI） |

## 7. 行为合同

### 7.1 `stop_engine`

1. 取出 `state.child`；若存在，记录 pid。
2. Windows：用 `taskkill /PID <pid> /T /F` 结束整棵进程树（`CREATE_NO_WINDOW`，输出丢弃）。
3. 再调用 `child.kill()` 兜底，并 `child.wait()`。
4. 轮询 `try_wait()` 最多 5 秒，确认已退出；超时只记录日志（不 panic）。
5. 行为不变量：`restart_engine` / `RunEvent::Exit` 的语义不变（仍是「停掉当前引擎」）。

### 7.2 目录清理（新辅助函数）

`remove_dir_resilient(path, label) -> Result<(), String>`：

1. 路径不存在 → `Ok`。
2. 最多 6 次尝试：第 2 次起先清除只读属性（递归，忽略单个失败），并按 200ms×(n-1) 退避后重试。
3. 每次尝试用「逐项删除」实现（见 7.3），以便拿到失败路径。
4. 6 次都失败 → 尝试把目录重命名为 `<name>.old-<unix秒>`：
   - 成功：启动后台线程对该旁置目录最多再试 5 次（每次间隔 2 秒），失败仅记录；主流程返回 `Ok`。
   - 失败：返回 `Err("{label}清理失败：{失败路径} 无法删除（{错误}）；如仍有 VoiceSmith 窗口在运行，请全部关闭后重试")`。

### 7.3 逐项删除

`remove_dir_all_tracked(path) -> Result<(), (PathBuf, io::Error)>`：递归删除；对每个条目记录首个失败路径（`remove_file` / `remove_dir` 的错误），保证错误可定位。目录本身删除失败时也记录该目录路径。

### 7.4 调用点替换

| 调用点 | 原实现 | 新实现 |
|---|---|---|
| `remove_runtime_dir` | `fs::remove_dir_all` + 固定文案 | `remove_dir_resilient(runtime, "旧运行时")` |
| `install_runtime_base` 的 staging 清理 | `let _ = remove_dir_all(staging)` | `remove_dir_resilient(staging, "运行时解压临时目录")?` |
| `install_runtime_deps` 的 target 清理 | `let _ = remove_dir_all(target)` | `remove_dir_resilient(target, &format!("{kind} 依赖目录"))?` |
| `install_legacy_pack` 的 staging 清理 | `let _ = remove_dir_all(staging)` | `remove_dir_resilient(staging, "运行时解压临时目录")?` |

### 7.5 安装失败清理

`install_runtime_blocking` 中下载完成后的安装段包成一个结果值：失败时删除 `packs` 里仍在磁盘的文件（忽略单个失败）并返回原错误；成功路径保持现状（已删除 pack）。

## 8. 边界与异常

| 场景 | 期望 |
|---|---|
| `runtime` 不存在 | 直接继续，不报错 |
| `runtime` 内只有只读文件 | 清属性后删除成功 |
| `runtime` 内有被独占打开的文件，但目录可改名 | 改名旁置，安装继续；旁置目录后台清理 |
| `runtime` 内进程映像被映射/目录不可改名 | 返回带路径的错误（不静默、不吞错） |
| `runtime-staging` 残留 | 清理后再解压，不混入旧文件 |
| pack 清理失败 | 忽略（不影响主错误），不改变返回值 |
| 引擎 pid 不存在 | `taskkill` 失败无副作用，`kill`/`wait` 兜底 |

## 9. 验收（映射 `prd-snapshot.md`）

AC1–AC7 与 §7 行为一一对应；详见 verification。

## 10. 语义与文案

- 错误文案保持中文、可直接展示；新增部分必须说明「哪个路径」+「怎么办」。
- 成功路径不产生新 UI 文案。

## 11. Pattern 决策

- Level 1 局部轻量形态、`direct code`：新增 3 个私有辅助函数（清理、逐项删除、进程树停止），不引入 trait / 策略层。
- 拒绝：泛化「文件系统重试框架」（单点使用）；引入第三方 crate（`fs_extra`、`remove_dir_all` crate）会新增依赖且不解决「定位失败路径」需求。

## 12. 测试策略

- 单测（Windows）：
  1. `remove_dir_resilient` 对不存在路径 → Ok。
  2. 正常嵌套目录 → 删除成功。
  3. 含只读文件 → 删除成功（属性被清除）。
  4. 文件被独占打开（`share_mode(0)`）→ 返回 Err 且消息含该文件路径；关闭句柄后 → Ok（或改名旁置成功）。
- 编译：`cargo check`；前端不变，`pnpm build` 复核。
- 实机：本机 `runtime/` 当前无锁，可验证成功路径；独占锁场景由单测覆盖。
