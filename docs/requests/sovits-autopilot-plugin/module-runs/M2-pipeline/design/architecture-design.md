# M2-pipeline Architecture

## 文件

```text
lib/api.mjs       HTTP client for VoiceSmith sidecar
lib/run.mjs       pipeline state machine
lib/jobs.mjs      in-memory job registry + persistence
index.js          run/status/report/cancel tools
```

## 状态

`running -> preprocessing -> training -> publishing -> synthesizing -> succeeded/failed/cancelled`

单实例 running；priority/queue 在 M4。

## API 契约

- `GET /health`
- `POST /api/v1/datasets/preprocess`
- `POST /api/v1/trainings`
- `GET /api/v1/trainings/{id}`
- `POST /api/v1/trainings/{id}/cancel`
- `POST /api/v1/trainings/{id}/publish`
- `POST /api/v1/syntheses`
- `GET /api/v1/syntheses/{id}`

## 配置

- `apiBase`，默认 `http://127.0.0.1:9908`；
- `apiToken`，默认空，必须由用户配置；
- `requestTimeoutMs`，默认 24h for blocking preprocess。

## 依赖方向

`index -> jobs/run -> api -> VoiceSmith`；run 不直接访问 DB。

## 失败与取消

- 每阶段后检查 cancel；
- cancel training 调 sidecar；
- 失败保留 run 记录与 error；
- 不删除源音频/输出。
