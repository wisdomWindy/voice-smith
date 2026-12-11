# Review：dev 运行时判定修复

## 1. 发现

- blocking：无
- non-blocking：N1 `runtime_status` 在 dev 下报 `installed=true` 但 `path` 指向 venv 解释器，语义上是「dev 使用 venv」，与 release 的「嵌入式运行时」不同；当前 UI 只用 `installed`，暂不展示 path，可接受。

## 2. 复核

| 检查 | 结论 |
|---|---|
| release 行为是否变化 | 否：`dev_sidecar_ready()` 在 release 恒 false |
| 是否修改了安装/下载逻辑 | 否，只改状态判定 |
| 是否影响 `start_engine` | 否；引擎仍走既有 dev 分支（`dev_script` + venv） |
| 是否引入未批准的用户可见文案 | 否 |
| 是否有调试残留 | 无 |

## 3. Verdicts

| Verdict | 结果 |
|---|---|
| `clean-code assessment` | pass |
| `change-chain integrity` | pass（`runtime_status` 唯一调用点在 SetupDialog，语义一致） |
| `production code quality` | pass |
| `self-healing loop` | pass（1 次修复即闭环） |

## 4. Merge Readiness

merge-ready。
