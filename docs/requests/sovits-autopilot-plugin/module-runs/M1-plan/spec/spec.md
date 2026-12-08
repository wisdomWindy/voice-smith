# M1-plan Spec

## 行为

### S1 音频体检

输入一个或多个本地音频路径。对每个文件：

- 用 ffprobe 读取时长、采样率、声道、格式；
- 用 ffmpeg `volumedetect` 或 `astats` 读取峰值/平均电平（可用时）；
- 用 `silencedetect` 估算静音比例；
- 计算可用性结论：`usable` / `needs_cleanup` / `rejected`；
- 对无法读取的文件返回跳过原因，不中断整个 Plan。

### S2 硬件探测

- 通过 `nvidia-smi --query-gpu` 读取 GPU 名称、显存；
- 读取系统内存与工作盘剩余空间；
- 生成 `hardware` 对象和 `training_feasibility`：
  - `supported` / `limited` / `unsupported` / `unknown`；
  - 依据可用显存、数据量估算所需档位；
  - 无法支持时给出明确通知与建议。

### S3 V4 模型/权重发现

- 检查 V4 底模：`s1v3.ckpt`、`s2Gv4.pth`、`vocoder.pth`；
- 扫描 `models/*/logs_s1/*.ckpt` 与 `models/*/logs_s2_v4/*_s*.pth`；
- 只把同时具备 SoVITS + GPT 的模型标为 `complete`；
- 输出候选及兼容性原因。

### S4 Plan 生成

Plan 包含：

- `plan_id`、创建时间、源文件、文本、goal/preference；
- 音频画像与可用性；
- 清洗/切片建议；
- 参考音频建议（或用户覆盖）；
- 模型/权重候选；
- 动态 LoRA rank 建议与理由；
- 硬件/时间估算；
- 长文本分段建议；
- 风险与拒绝原因。

Plan 写入插件工作区 `plans/<plan_id>.json`，源文件不修改。

### S5 Host 工具

- `sovits_autopilot_plan`：生成 Plan；
- `sovits_autopilot_projects`：列出历史 Plan；
- `sovits_autopilot_status`：读取 Plan 状态/摘要。

## 非目标

- 不启动训练/推理；
- 不下载底模；
- 不修改 VoiceSmith 源码；
- 不做 UI。

## 验收

- 对有效音频生成 Plan，含真实 duration/channels/sample_rate；
- 对不存在文件返回 per-file skipped，不崩溃；
- 对缺失 V4 底模标记 `assets_ready=false`；
- 无 GPU 时 `training_feasibility=unsupported` 或 `unknown`，并给出通知；
- Plan JSON 可重复读取；
- 工具注册成功并可调用。

## 模式与命名

- 直接函数式实现，不引入无必要抽象；
- 文件按 `audio`, `hardware`, `models`, `plan`, `store` 分离；
- 无 UI/SFC 抽取。
