# Review：更新时自动停止应用与引擎

## 1. 发现

| 级别 | 内容 |
|---|---|
| blocking | 无 |
| non-blocking | N1 手动双击安装包的“应用正在运行”提示未改（本次范围外）；N2 未做端到端更新演练（依赖已发布两版） |

## 2. 复核要点

| 检查 | 结论 |
|---|---|
| 停引擎的时机是否覆盖安装器启动前 | 是：`download` 完成后、`install()` 之前 |
| 是否会误杀安装器自身 | 不会：按镜像名只杀 `voice-smith.exe`，不使用 `/T`；引擎按 `data/engine.pid` 精确 `/T /PID` 结束，不碰其他 Python |
| 是否会误杀其他程序的 Python | 不会：只杀 pid 文件记录的引擎进程树（本机存在多个第三方 python.exe） |
| 引擎已停止时是否幂等 | 是：`stop_engine` 取 `Option<Child>`，空则只更新状态 |
| `runtime` 清理失败是否有兜底 | 是：`Rename` 为 `runtime.old`；应用侧还有 1.0.1 的 `remove_dir_resilient` |
| 是否影响手动安装 | 否：脚本只增加清理步骤，未改安装/启动流程 |
| 是否新增用户可见文案 | 否（仅 `DetailPrint` 安装日志） |
| 类型安全 | `pnpm build`（`vue-tsc`）通过；`update.download` / `update.install` 类型存在 |

## 3. Verdicts

| Verdict | 结果 |
|---|---|
| `self-healing loop assessment` | pass |
| `clean-code assessment` | pass（命令 3 行、注释说明动机） |
| `source grounding assessment` | pass |
| `design-pattern assessment` | pass |
| `engineering judgment assessment` | pass |
| `production code quality assessment` | pass |
| `code review checklist assessment` | pass（无技术栈变更、无遗漏清理） |
| `human review readiness assessment` | pass（diff 3 文件，无调试残留） |
| `change-chain integrity assessment` | pass |
| `destructive operation safety assessment` | pass（删除限定安装目录内的运行时缓存；失败改名旁置） |

## 4. Merge Readiness

- blocking：0
- 结论：merge-ready；建议随 1.0.2 发布，并用一次“1.0.1 → 1.0.2”的真实更新验证。
