# Verification：更新复用运行时依赖

## 1. 状态

| 项 | 值 |
|---|---|
| 结论 | pass |
| 验证方式 | 单测 + 编译 + NSIS 构建 |

## 2. 证据

| 检查 | 结果 |
|---|---|
| `cargo test --lib` | **20 passed**（原 18 + `component_ready_requires_matching_marker` + `base_install_keeps_existing_deps`） |
| `component_ready` 行为 | 无标记 → false；sha 不匹配 → false；匹配 → true |
| base 重装 | `deps/torch/torch.whl` 在重装后仍存在，`python.exe` 与 `sidecar/app.py` 为新内容 |
| NSIS 构建 | `tauri build --bundles nsis`（关闭 updater 签名）成功 |
| hooks 内容 | 只删 `runtime\sidecar` 与 `.voicesmith-runtime`，保留 `deps` |

## 3. 更新后预期行为

| 步骤 | 结果 |
|---|---|
| 安装器 PREINSTALL | 停止应用/引擎，删除 `runtime\sidecar` 与标记，保留 `deps` |
| 应用启动 | `runtime_status` 因缺 `sidecar/app.py` 报未安装 → 首次设置出现运行时步骤 |
| 点击安装 | 只下载 base（约 14 MB）；core/torch 命中 `deps/.installed-*` 跳过下载 |
| base 安装 | 暂存 `deps` → 重建 base → 移回 `deps` |
| bootstrap | 从本地 wheel 安装（无网络下载） |
| 引擎启动 | `RUNTIME_REVISION` 标记写入，正常启动 |

## 4. 未测

- 真实升级路径的端到端计时：需要已安装旧版并升级一次；本次以单测 + 构建验证，实际下载量待发布后由用户确认。
- 运行时 revision 变化时的强制重下：逻辑由 sha 比较保证，未构造真实 revision 变更场景。

## 5. Verdicts

| Verdict | 结果 |
|---|---|
| `engineering judgment` | pass（两处根因都定位并修复，不是只改安装器） |
| `evidence coverage` | pass（单测 + 构建 + hooks 审查） |
| `change-chain integrity` | pass（`install_runtime_blocking` 的 packs 由 `Vec<PathBuf>` 改为 `Vec<Option<PathBuf>>`，两处清理与 legacy 分支同步调整） |
| `destructive operation safety` | pass（`deps` 移动而非删除，失败时报错并保留 `runtime-deps.keep`） |
