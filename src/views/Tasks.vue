<script setup lang="ts">
import { onMounted, onUnmounted, ref } from 'vue'
import { useEngineStore } from '../stores/engine'
import { isTauri, type Job, type TaskInfo, type Training } from '../lib/engine'
import { datasets, updateDataset } from '../lib/datasets'
import { useSelection } from '../lib/selection'
import { taskDetail, taskLabel, taskPercent, taskStatusLabel, taskStatusTone } from '../lib/taskView'
import { confirmDialog } from '../lib/dialog'

const engine = useEngineStore()
const trainings = ref<Training[]>([])
const jobs = ref<Job[]>([])
const tasks = ref<TaskInfo[]>([])
const error = ref('')
let timer: number | undefined
const taskSel = useSelection()
const trainingSel = useSelection()
const jobSel = useSelection()

async function load() {
  if (!engine.client) return
  try {
    trainings.value = await engine.client.trainings()
    jobs.value = await engine.client.jobs()
    tasks.value = await engine.client.tasks(20)
  } catch (err) {
    error.value = err instanceof Error ? err.message : String(err)
  }
}

async function retryTraining(item: Training) {
  if (!engine.client) return
  error.value = ''
  const needsForce = /at least 60s|dataset QC|too short|数据.*60 秒/i.test(item.detail || '')
  if (needsForce && !(await confirmDialog({
    title: '强制重试',
    message: '上次失败与数据时长/QC 有关，重试会跳过这些检查。继续？',
    confirmText: '重试',
    danger: true,
  }))) return
  try {
    await engine.client.createTraining({
      dataset_list: item.dataset_list,
      exp_name: item.exp_name,
      force: needsForce,
    })
    await load()
  } catch (err) {
    error.value = err instanceof Error ? err.message : String(err)
  }
}

async function resumeTraining(item: Training) {
  if (!engine.client) return
  await engine.client.resumeTraining(item.id)
  await load()
}

async function cancelJob(item: Job) {
  if (!engine.client) return
  await engine.client.cancelJob(item.id)
  await load()
}

async function retryJob(item: Job) {
  if (!engine.client || !item.text || !item.voice_id) return
  await engine.client.createSynthesis(item.text, item.voice_id, {})
  await load()
}

async function openFolder(item: Job) {
  if (!item.audio_path || !isTauri()) return
  try {
    const { invoke } = await import('@tauri-apps/api/core')
    await invoke('open_folder', { path: item.audio_path })
  } catch (err) {
    error.value = err instanceof Error ? err.message : String(err)
  }
}

async function deleteAudio(item: Job) {
  if (!engine.client) return
  if (!(await confirmDialog({
    title: '删除推理记录',
    message: '删除这条推理记录和对应音频？',
    confirmText: '删除',
    danger: true,
  }))) return
  await engine.client.deleteJob(item.id)
  await load()
}

function percent(value: number | undefined): number {
  return Math.max(0, Math.min(100, Math.round(value || 0)))
}

function isActive(status: string) {
  return ['queued', 'running', 'cancelling'].includes(status)
}

function trainingStageLabel(stage: string) {
  const labels: Record<string, string> = {
    s1: 'GPT 阶段',
    s2: 'SoVITS 阶段',
    done: '完成',
    queued: '排队',
    validate: '校验数据',
    text: '文本特征',
    hubert: '音频特征',
    sv: '说话人向量',
    semantic: '语义 Token',
    cancelled: '已停止',
    failed: '失败',
  }
  return labels[stage] || stage
}

async function cancelTask(item: TaskInfo) {
  if (!engine.client) return
  await engine.client.cancelTask(item.id)
  await load()
}

async function deleteTask(item: TaskInfo) {
  if (!engine.client) return
  if (!(await confirmDialog({
    title: '删除预处理任务',
    message: `删除任务「${item.title}」？将同时删除它的切片目录和训练清单。`,
    confirmText: '删除',
    danger: true,
  }))) return
  error.value = ''
  try {
    await engine.client.deleteTask(item.id)
    const payload = item.payload as { dataset_id?: string } | undefined
    if (payload?.dataset_id) {
      const dataset = datasets.value.find((row) => row.id === payload.dataset_id)
      if (dataset) updateDataset(dataset.id, { status: 'raw', listPath: undefined, slicesDir: undefined })
    }
    await load()
  } catch (err) {
    error.value = err instanceof Error ? err.message : String(err)
  }
}

async function deleteTraining(item: Training) {
  if (!engine.client) return
  if (!(await confirmDialog({
    title: '删除训练任务',
    message: `删除训练「${item.exp_name}」？将删除实验目录、模型文件和对应的微调音色。`,
    confirmText: '删除',
    danger: true,
  }))) return
  error.value = ''
  try {
    await engine.client.deleteTraining(item.id)
    await load()
  } catch (err) {
    error.value = err instanceof Error ? err.message : String(err)
  }
}

function toggleAllTasks(event: Event) {
  taskSel.toggleAll(tasks.value.map((item) => item.id), (event.target as HTMLInputElement).checked)
}
function toggleAllTrainings(event: Event) {
  trainingSel.toggleAll(trainings.value.map((item) => item.id), (event.target as HTMLInputElement).checked)
}
function toggleAllJobs(event: Event) {
  jobSel.toggleAll(jobs.value.map((item) => item.id), (event.target as HTMLInputElement).checked)
}

async function batchDeleteTasks() {
  const ids = [...taskSel.checked.value]
  if (!ids.length || !engine.client) return
  if (!(await confirmDialog({
    title: '批量删除预处理任务',
    message: `删除选中的 ${ids.length} 个预处理任务？将同时删除切片目录和训练清单。`,
    confirmText: '删除',
    danger: true,
  }))) return
  error.value = ''
  try {
    for (const id of ids) {
      const item = tasks.value.find((row) => row.id === id)
      if (!item) continue
      await engine.client.deleteTask(id)
      const payload = item.payload as { dataset_id?: string } | undefined
      if (payload?.dataset_id) {
        const dataset = datasets.value.find((row) => row.id === payload.dataset_id)
        if (dataset) updateDataset(dataset.id, { status: 'raw', listPath: undefined, slicesDir: undefined })
      }
    }
    taskSel.clear()
    await load()
  } catch (err) {
    error.value = err instanceof Error ? err.message : String(err)
  }
}

async function batchDeleteTrainings() {
  if (!engine.client) return
  const ids = trainingSel.checked.value.filter((id) => {
    const item = trainings.value.find((row) => row.id === id)
    return item && !isActive(item.status)
  })
  if (!ids.length) return
  if (!(await confirmDialog({
    title: '批量删除训练任务',
    message: `删除选中的 ${ids.length} 个训练任务？将删除实验目录、模型文件和对应音色。`,
    confirmText: '删除',
    danger: true,
  }))) return
  error.value = ''
  try {
    for (const id of ids) await engine.client.deleteTraining(id)
    trainingSel.clear()
    await load()
  } catch (err) {
    error.value = err instanceof Error ? err.message : String(err)
  }
}

async function batchDeleteJobs() {
  if (!engine.client) return
  const ids = jobSel.checked.value.filter((id) => {
    const item = jobs.value.find((row) => row.id === id)
    return item && !isActive(item.status)
  })
  if (!ids.length) return
  if (!(await confirmDialog({
    title: '批量删除推理任务',
    message: `删除选中的 ${ids.length} 条推理任务和对应音频？`,
    confirmText: '删除',
    danger: true,
  }))) return
  error.value = ''
  try {
    for (const id of ids) await engine.client.deleteJob(id)
    jobSel.clear()
    await load()
  } catch (err) {
    error.value = err instanceof Error ? err.message : String(err)
  }
}

onMounted(() => {
  void load()
  timer = window.setInterval(() => void load(), 1000)
})
onUnmounted(() => {
  if (timer) window.clearInterval(timer)
})
</script>

<template>
  <section class="page">
    <div v-if="error" class="inline-error">{{ error }}</div>

    <div class="card">
      <div class="card-head">
        <div>
          <h2>数据集预处理</h2>
          <p class="muted small">预处理任务在后台按顺序执行，切换页面不会中断。</p>
        </div>
        <button v-if="taskSel.checked.value.length" class="button danger small" @click="batchDeleteTasks">
          批量删除（{{ taskSel.checked.value.length }}）
        </button>
      </div>
      <div class="table-wrap">
        <table class="table">
          <thead><tr><th class="check-col"><input type="checkbox" :checked="taskSel.all(tasks.map((item) => item.id))" @change="toggleAllTasks" /></th><th>任务</th><th>状态</th><th>进度</th><th>详情</th><th>操作</th></tr></thead>
          <tbody>
            <tr v-for="item in tasks" :key="item.id">
              <td class="check-col"><input type="checkbox" :checked="taskSel.has(item.id)" @change="taskSel.toggle(item.id)" /></td>
              <td class="ellipsis">{{ taskLabel(item) }}</td>
              <td><span class="tag" :class="taskStatusTone(item.status)">{{ taskStatusLabel(item.status) }}</span></td>
              <td><div class="progress-cell"><div class="progress"><div class="progress-bar" :style="{ width: `${taskPercent(item.progress)}%` }"></div></div><span class="muted small">{{ taskPercent(item.progress) }}%</span></div></td>
              <td class="cell-wrap">{{ taskDetail(item) }}</td>
              <td class="row gap">
                <button v-if="isActive(item.status)" class="button ghost small" @click="cancelTask(item)">取消</button>
                <button v-if="!isActive(item.status)" class="button danger small" @click="deleteTask(item)">删除</button>
              </td>
            </tr>
            <tr v-if="!tasks.length"><td colspan="6" class="muted">还没有预处理任务。</td></tr>
          </tbody>
        </table>
      </div>
    </div>

    <div class="card" style="margin-top:16px">
      <div class="card-head">
        <h2>训练任务</h2>
        <button v-if="trainingSel.checked.value.length" class="button danger small" @click="batchDeleteTrainings">
          批量删除（{{ trainingSel.checked.value.length }}）
        </button>
      </div>
      <div class="table-wrap">
        <table class="table">
          <thead><tr><th class="check-col"><input type="checkbox" :checked="trainingSel.all(trainings.map((item) => item.id))" @change="toggleAllTrainings" /></th><th>实验</th><th>状态</th><th>阶段</th><th>进度</th><th>详情</th><th>操作</th></tr></thead>
          <tbody>
            <tr v-for="item in trainings" :key="item.id">
              <td class="check-col"><input type="checkbox" :checked="trainingSel.has(item.id)" @change="trainingSel.toggle(item.id)" /></td>
              <td>{{ item.exp_name }}</td><td>{{ item.status }}</td><td>{{ trainingStageLabel(item.stage) }}</td>
              <td><div class="progress-cell"><div class="progress"><div class="progress-bar" :style="{ width: `${percent(item.progress)}%` }"></div></div><span class="muted small">{{ percent(item.progress) }}%</span></div></td>
              <td class="cell-wrap">{{ item.detail || '—' }}</td>
              <td class="row gap">
                <button v-if="!isActive(item.status)" class="button danger small" @click="deleteTraining(item)">删除</button>
                <button v-if="['failed', 'cancelled'].includes(item.status) && item.output_dir" class="button ghost small" @click="resumeTraining(item)">继续</button>
                <button v-if="['failed', 'cancelled'].includes(item.status)" class="button ghost small" @click="retryTraining(item)">重试</button>
              </td>
            </tr>
            <tr v-if="!trainings.length"><td colspan="7" class="muted">还没有预处理/训练任务。</td></tr>
          </tbody>
        </table>
      </div>
    </div>

    <div class="card" style="margin-top:16px">
      <div class="card-head">
        <h2>推理任务</h2>
        <button v-if="jobSel.checked.value.length" class="button danger small" @click="batchDeleteJobs">
          批量删除（{{ jobSel.checked.value.length }}）
        </button>
      </div>
      <div class="table-wrap">
        <table class="table">
          <thead><tr><th class="check-col"><input type="checkbox" :checked="jobSel.all(jobs.map((item) => item.id))" @change="toggleAllJobs" /></th><th>文本</th><th>状态</th><th>进度</th><th>操作</th></tr></thead>
          <tbody>
            <tr v-for="item in jobs" :key="item.id">
              <td class="check-col"><input type="checkbox" :checked="jobSel.has(item.id)" @change="jobSel.toggle(item.id)" /></td>
              <td class="cell-wrap">{{ item.text }}</td>
              <td>{{ item.status }}</td>
              <td><div class="progress-cell"><div class="progress"><div class="progress-bar" :style="{ width: `${percent(item.progress)}%` }"></div></div><span class="muted small">{{ percent(item.progress) }}%</span></div></td>
              <td class="row gap">
                <button v-if="isActive(item.status)" class="button ghost small" @click="cancelJob(item)">取消</button>
                <button v-if="['failed', 'cancelled'].includes(item.status)" class="button ghost small" @click="retryJob(item)">重试</button>
                <button v-if="item.status === 'succeeded' && item.audio_path" class="button ghost small" @click="openFolder(item)">打开文件夹</button>
                <button v-if="['succeeded', 'failed', 'cancelled'].includes(item.status)" class="button ghost small" @click="deleteAudio(item)">删除</button>
              </td>
            </tr>
            <tr v-if="!jobs.length"><td colspan="5" class="muted">还没有推理任务。</td></tr>
          </tbody>
        </table>
      </div>
    </div>
  </section>
</template>

<style scoped>
.progress-cell {
  display: flex;
  align-items: center;
  gap: 8px;
  min-width: 110px;
}
.progress-cell .progress {
  flex: 1;
  min-width: 60px;
}
</style>
