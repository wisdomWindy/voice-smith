# Review：更新复用运行时依赖

## 1. 发现

- blocking：无
- non-blocking：
  - N1 更新后首次启动仍需点一次「安装」（因为 `.voicesmith-runtime` 标记被安装器删除）。下载量从 3.9 GB 降到 14 MB，但交互上仍是一次手动步骤；后续可考虑安装器保留标记、由应用校验 sidecar 版本后自动补装。
  - N2 `deps/.installed-*` 标记是本版本新增；从更早版本（无标记）升级的第一次仍需全量下载一次，之后才复用。

## 2. 复核

| 检查 | 结论 |
|---|---|
| 是否仍会执行旧 sidecar 代码 | 否：安装器删除 `runtime\sidecar`，应用重装 base（含 sidecar） |
| 是否正确处理 revision 变化 | 是：组件 sha256 变化 → 标记不匹配 → 重新下载 |
| deps 移动是否可能丢数据 | 移动到 `runtime-deps.keep`，失败返回错误；正常路径移回 |
| legacy 单包安装路径是否受影响 | 已同步改为 `packs[0].as_ref()`，未下载时报错 |
| 是否影响 release 产物 | 否，安装包结构不变 |

## 3. Verdicts

| Verdict | 结果 |
|---|---|
| `clean-code assessment` | pass（三个小函数职责单一） |
| `change-chain integrity` | pass（packs 类型变更的所有使用点已同步） |
| `production code quality` | pass（跳过逻辑显式、幂等） |
| `self-healing loop` | pass（一次实现 + 2 个单测闭环） |
| `evidence coverage` | pass |

## 4. Merge Readiness

merge-ready。
