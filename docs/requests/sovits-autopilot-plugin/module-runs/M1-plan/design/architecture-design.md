# M1-plan Architecture

## 包结构

```text
dsh-plugins/sovits-autopilot/
  package.json
  cordis.patch.yml
  index.js
  lib/
    audio.mjs
    hardware.mjs
    models.mjs
    plan.mjs
    store.mjs
  locale/en.json
  locale/zh.json
  docs/DETAIL.md
  icon.svg
  test/plan.test.mjs
```

## 职责

| 单元 | 责任 |
| --- | --- |
| `index.js` | DSH Host plugin，注册 tools，解析 config |
| `audio.mjs` | ffprobe/ffmpeg 探测与可用性判断 |
| `hardware.mjs` | GPU/内存/磁盘探测与可行性 |
| `models.mjs` | V4 底模和用户模型发现 |
| `plan.mjs` | 纯函数组装 Plan |
| `store.mjs` | 工作区目录、Plan JSON 持久化 |

## 依赖方向

`index -> plan -> audio/hardware/models/store`；底层不反向依赖 Host。

## 数据流

```text
tool args
 → normalize
 → probe audio (ffprobe/ffmpeg)
 → probe hardware (nvidia-smi/os/statfs)
 → discover models (fs)
 → buildPlan (pure)
 → store.writePlan
 → tool result JSON
```

## 副作用

- 只读源音频；
- 只写插件工作区 `plans/`；
- 不启动训练/推理；
- 不修改 VoiceSmith 数据。

## 错误处理

- 单文件探测失败 → `skipped[]`；
- 全部失败 → Plan 仍生成，但 `status=rejected`；
- 缺少 ffprobe → 返回明确错误，不伪造时长；
- 缺少底模 → `assets_ready=false`，不阻止 Plan 生成。

## 配置

- `workspace`：默认 `%LOCALAPPDATA%/VoiceSmith/soVITS-autopilot`；
- `voiceSmithRoot`：默认 `D:/program/voice-smith/VoiceSmith`；
- `ffprobePath` / `ffmpegPath`：默认可从 PATH 或 VoiceSmith assets 查找；
- `maxTrainingMinutes`：默认 0（不限制）。

## 类型

Plan JSON 使用普通对象，字段在 `plan.mjs` 中定义；所有工具输出可 JSON 序列化。
