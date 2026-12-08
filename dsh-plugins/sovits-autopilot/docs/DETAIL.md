# SoVITS Autopilot

## 功能

- 分析原始音频的时长、采样率、声道、静音、电平；
- 探测 GPU/显存、内存、工作盘空间；
- 发现 V4 底模和用户已训练的 SoVITS+GPT 完整模型；
- 生成可复现 Plan：清洗建议、参考音频、动态 LoRA rank、硬件可行性、长文本分段；
- 执行 Plan：调用 VoiceSmith sidecar 完成预处理、SoVITS→GPT 训练、发布音色、推理；
- 查询运行状态、取消安全边界内的任务、读取运行报告。

## 工具

- `sovits_autopilot_plan`
- `sovits_autopilot_run`
- `sovits_autopilot_run_status`
- `sovits_autopilot_report`
- `sovits_autopilot_cancel`
- `sovits_autopilot_batch`（单批最多 1 个任务）
- `sovits_autopilot_queue`
- `sovits_autopilot_models`
- `sovits_autopilot_projects`
- `sovits_autopilot_status`

## 运行前提

- VoiceSmith sidecar 已启动；
- 配置 `apiBase` 与 `apiToken`；
- V4 资产完整，引擎不是 mock；
- 当前版本只跑一个任务，不抢占。

## 限制

- 长文本已分段合成并拼接；候选评分使用 ERes2Net 说话人相似度、SQUIM 自然度代理、ASR CER、音频瑕疵和停顿相似度；短文本生成 2 个候选并自动选最佳；
- 重音/语调分析为声学层面：F0 范围、音高下倾、短语句尾升降、音高曲线变化、能量突出峰、语速与停顿；不是逐字词法重音标注；
- 底模下载已支持状态检查和 sha256 校验。
- 伴奏/混响精细识别标记为 `unknown`；
- 预处理为阻塞调用，取消在后续阶段边界生效。
