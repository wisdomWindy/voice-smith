# Review：运行时安装清理失败

## 1. 范围

- 独立阅读 `git diff -- src-tauri/src/lib.rs`（+237 / −47）与新增 5 个单测。
- 不采信 execution 自述；关键行为以单测实跑结果为准。

## 2. Blocking Issues

无。

## 3. Non-Blocking

| ID | 内容 | 建议 |
|---|---|---|
| N1 | 旁置目录（`runtime.old-<ts>`）在后台清理失败时会留在磁盘 | 可接受：属运行时缓存，重装会重新生成；后续可加「启动时清理 `*.old-*`」 |
| N2 | 失败时删除 pack 会导致重试重新下载 3.9 GB | 与「磁盘不残留」权衡后的选择；断点续传/pack 复用列入后续 |
| N3 | `stop_engine` 的 `taskkill` 未做单测 | Windows 进程树语义由系统命令保证；代码审查确认参数正确 |

## 4. 复核要点

| 检查 | 结论 |
|---|---|
| 成功安装路径是否受影响 | 否：`install_runtime_base` 正常流程顺序不变，仅清理函数替换；收尾清理降级为 best-effort，不会引入新失败 |
| `remove_runtime_dir` 语义是否仍为「不存在则 Ok」 | 是：`remove_dir_resilient` 首行判存在 |
| 删除范围是否失控 | 否：仅 runtime / staging / deps；`delete_project` / `delete_output` 未改 |
| 错误文案是否仍可直接展示 | 是：中文、含路径与建议 |
| 是否吞错 | pack 删除、旁置后台清理、`taskkill` 失败为显式 best-effort，不影响主错误返回 |
| 是否有调试残留 | 无 |
| 测试是否真实覆盖 | 是：只读文件、独占句柄（目录被旁置）、独占句柄（文件不可改名 → 错误含路径） |

## 5. Verdicts

| Verdict | 结果 |
|---|---|
| `self-healing loop assessment` | pass |
| `clean-code assessment` | pass（3 个辅助函数职责单一，命名表达意图） |
| `source grounding assessment` | pass（仅 F1–F6） |
| `design-pattern assessment` | pass（Level 1 direct code） |
| `engineering judgment assessment` | pass（机制/最小修复/回归锁齐备） |
| `production code quality assessment` | pass |
| `code review checklist assessment` | pass（无巨函数；无高频事件；无新技术栈；错误路径显式） |
| `human review readiness assessment` | pass |
| `functional-programming assessment` | pass |
| `change-chain integrity assessment` | pass（`stop_engine` 三处调用点语义不变） |
| `destructive operation safety assessment` | pass（删前判断存在、限定目录、可旁置） |
| `frontend styling / TypeScript / API contract assessment` | 不适用（无前端变更） |

## 6. Merge Readiness

- blocking issues：0
- 结论：**merge-ready**；建议随 1.0.1 发布后由用户实机「重试」确认端到端。
