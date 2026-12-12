# Bugfix：应用内更新后重复下载 3.9 GB 运行时

## 现象

用户报告：在软件内部更新后，首次设置又要重新下载运行时（截图：运行时 6%，核心依赖 37%，约 3.4 GB）。

## 根因（两处叠加）

1. **安装器**：`installer-hooks.nsh` 的 PREINSTALL 执行 `RMDir /r "$INSTDIR\runtime"`，每次安装/升级都把整个运行时删掉，包括 3.4 GB 的 `runtime\deps`（torch/core wheel，revision 固定，与应用版本无关）。
2. **应用侧**：`install_runtime_blocking` 无条件下载并解压 base/core/torch 三个组件，没有任何「已存在则复用」的判断；`install_runtime_base` 还会 `remove_runtime_dir(runtime)`，即使保留 deps 也会被清掉。

## 修复

| 位置 | 变更 |
|---|---|
| `installer-hooks.nsh` | 不再整目录删除，只删 `runtime\sidecar`（sidecar 代码）与 `.voicesmith-runtime` 标记；保留 `runtime\deps` |
| `install_runtime_blocking` | 安装前对每个组件做 `component_ready()` 判断：`deps/<name>` 存在且 `.installed-<name>` 记录的 sha256 与 bundle 一致 → 跳过下载与解压（base 永不跳过） |
| `install_runtime_base` | 安装前把 `runtime/deps` 移到 `runtime-deps.keep`，重建 base 后移回 |
| `mark_component_installed` | 解压 core/torch 成功后写入 `deps/.installed-<name>`（内容为 bundle 中的组件 sha256） |

## 效果

- 应用内更新后：只下载 **base（约 14 MB）**，core/torch 复用本地 wheel，`bootstrap.py` 从 `deps/` 本地安装（无网络下载）。
- 运行时 revision（`RUNTIME_REVISION` / bundle 组件 sha）变化时，标记不匹配 → 自动重新下载，不会用陈旧依赖。

## 非目标

- 不改 bootstrap 的 pip 安装逻辑。
- 不保留旧 `Lib/site-packages`（避免新旧 Python 包混用），依赖仍由本地 wheel 重装。
- 不改资产包（appdata）路径。

## 验收

- `component_ready` 单测：无标记 / sha 变化 → false，匹配 → true。
- `base_install_keeps_existing_deps` 单测：base 重装后 `deps/torch/torch.whl` 仍在。
- `cargo test --lib` 20 passed；NSIS 安装包构建成功。
