# Bugfix：dev 模式强制下载 3.4 GB 运行时

## 现象

`pnpm --filter @voicesmith/desktop tauri dev` 启动后，首次设置把「运行时（3.4 GB）+ 离线资产包（5.5 GB）」一起列为待安装，总计 8.9 GB。但 dev 模式下引擎实际用的是 `services/sidecar/.venv` + `vendor/GPT-SoVITS`，嵌入式运行时根本不会被使用。

## 根因

`runtime_status` 命令只检查 `<install_root>/runtime` 的 frozen/split 布局，不认识 dev 的 sidecar venv：

```rust
let installed = frozen.exists() || (split_ready && marker_ok);
```

debug 下 `install_root()` = 仓库根，`<repo>/runtime` 不存在 → `installed=false` → 前端 `needsRuntime=true`。

## 修复

新增 `dev_sidecar_ready()`：仅当 `cfg!(debug_assertions)` 且 `services/sidecar/app.py` 与 `services/sidecar/.venv/Scripts/python.exe` 同时存在时返回 true；`runtime_status` 据此报告 `installed=true`，并把 `path` 指向 venv 解释器。release 构建不受影响（`cfg!(debug_assertions)` 短路）。

## 验收

- dev 启动后首次设置不再要求运行时；主界面横幅只提示「离线资产（模型权重）或使用规约还未确认」。
- `cargo check` / `cargo test --lib`（18 passed）通过。
- release 行为不变（`dev_sidecar_ready()` 在 release 恒为 false）。
