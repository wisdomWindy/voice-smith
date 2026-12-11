# Verification：dev 运行时判定修复

## 1. 状态

| 项 | 值 |
|---|---|
| 结论 | pass |
| 验证方式 | 实机 dev 启动 + UI Automation 读取界面文案 + 编译/测试 |

## 2. 证据

| 检查 | 结果 |
|---|---|
| `cargo check` | 0 |
| `cargo test --lib` | 18 passed |
| dev 重启 | `Info File src-tauri\src\lib.rs changed. Rebuilding application...` → 新进程 pid 38576 |
| 主界面文案（UIA） | 「首次设置未完成：离线资产（模型权重）或使用规约还未确认，推理与训练暂不可用。」——不再提及运行时 |
| 引擎 | `运行时：mock · Python 3.11.18`（权重未装，mock 模式符合预期） |

## 3. 未测

- release 构建下 `dev_sidecar_ready()` 恒为 false（由 `cfg!(debug_assertions)` 保证，未单独跑 release 验证，CI 会覆盖）。
- 实际下载 5.5 GB 资产包后的推理流程（属于用户操作，未代跑）。

## 4. Verdicts

| Verdict | 结果 |
|---|---|
| `engineering judgment` | pass（定位到判定逻辑而非绕过 UI） |
| `evidence coverage` | pass（UIA 文案 + 编译 + 测试） |
| `doc-implementation parity` | pass |
| `destructive operation safety` | 不适用 |
