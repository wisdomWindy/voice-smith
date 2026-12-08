# Requirement Splitting

## 模块

| 模块 | 范围 | 依赖 |
| --- | --- | --- |
| M1-plan | 音频体检、硬件探测、V4 模型/权重发现、Plan 生成、Host 工具 plan/projects/status | 无 |
| M2-pipeline | 数据准备、动态 LoRA rank、SoVITS→GPT 训练、checkpoint 选择 | M1 |
| M3-inference | 长文本分段、候选推理、自动评分、Top3/报告 | M2 |
| M4-queue | 单任务队列、AI 优先级、底模下载、恢复/取消 | M1/M2/M3 |

## 顺序

`M1 -> M2 -> M3 -> M4`，每个模块完成 spec/architecture/plan/execute/verify/review 后再进入下一个模块。

## 当前模块

`M1-plan`。
