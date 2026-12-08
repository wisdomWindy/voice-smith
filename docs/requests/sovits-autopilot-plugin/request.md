# SoVITS Autopilot DSH Plugin

## 目标契约

构建一个 DSH 插件，把 VoiceSmith 的 V4 SoVITS 工作流自动化：音频体检、Plan 生成、数据准备、SoVITS→GPT 训练、推理候选、评分、最佳音频交付，并暴露 `sovits_autopilot_*` Host 工具。

首期交付模块 **M1-plan**：可安装的 DSH Host 插件，提供真实的音频体检、硬件探测、V4 模型/权重发现、Plan 生成、Plan 查询，不执行训练或推理。

## 来源

- `docs/prd/sovits-autopilot-dsh-plugin.md`（PRD v0.4）
- `sidecar/training.py`、`sidecar/gpt_worker.py`、`sidecar/uvr5.py`（当前 V4 工作流事实）
- DSH 插件文档与模板

## 非目标

- 首期不做训练/推理执行（M2/M3）。
- 不做 V5。
- 不做 UI 面板（Host 工具优先）。
- 不修改源音频。
