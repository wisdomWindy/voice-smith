<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'
import { useEngineStore } from '../stores/engine'
import type { Training } from '../lib/engine'
import { datasets } from '../lib/datasets'
import { selectedProject } from '../lib/projects'

const engine = useEngineStore()
const items = ref<Training[]>([])
const completedNotice = ref(false)
const completedId = ref(sessionStorage.getItem('voicesmith.completedTraining') || '')
let completedTimer: number | undefined
const error = ref('')
const starting = ref(false)
const selectedDatasetId = ref('')
const expName = ref('my_voice')
const s1Epochs = ref(15)
const s2Epochs = ref(4)
const batchSize = ref(2)
const dataWorkers = ref(2)
const force = ref(false)
let timer: number | undefined

const readyDatasets = computed(() => datasets.value.filter((item) => item.projectId === selectedProject.value?.id && item.status === 'preprocessed' && item.listPath))
const selectedDataset = computed(() => readyDatasets.value.find((item) => item.id === selectedDatasetId.value))
const canStart = computed(() => Boolean(selectedDataset.value && !starting.value && !busy.value))
const busy = computed(() => items.value.some((item) => ['queued', 'running', 'cancelling'].includes(item.status)))
const activeTraining = computed(() => items.value.find((item) => ['queued', 'running', 'cancelling'].includes(item.status)) || null)
const resumableTraining = computed(() => {
  if (activeTraining.value) return null
  const list = selectedDataset.value?.listPath
  const name = expName.value.trim() || 'my_voice'
  return (
    items.value.find(
      (item) =>
        ['failed', 'cancelled'].includes(item.status) &&
        Boolean(item.s1_model || item.s2_model) &&
        item.dataset_list === list &&
        item.exp_name === name &&
        Boolean(item.output_dir),
    ) || null
  )
})
const primaryLabel = computed(() => {
  if (activeTraining.value) return '训练中…'
  if (resumableTraining.value) return starting.value ? '继续中…' : '继续训练'
  return starting.value ? '启动中…' : '开始训练'
})
const primaryDisabled = computed(() => {
  if (starting.value) return true
  if (activeTraining.value) return true
  if (resumableTraining.value) return false
  return !canStart.value
})

async function load() {
  if (!engine.client) return
  try {
    items.value = await engine.client.trainings()
    const latest = items.value[0]
    if (latest?.status === 'succeeded' && latest.id !== completedId.value) {
      completedId.value = latest.id
      sessionStorage.setItem('voicesmith.completedTraining', latest.id)
      completedNotice.value = true
      if (completedTimer) window.clearTimeout(completedTimer)
      completedTimer = window.setTimeout(() => {
        completedNotice.value = false
      }, 5000)
    }
  } catch (err) {
    error.value = err instanceof Error ? err.message : String(err)
  }
}

async function start() {
  if (!engine.client || !canStart.value || !selectedDataset.value?.listPath) return
  starting.value = true
  error.value = ''
  try {
    await engine.client.createTraining({
      dataset_list: selectedDataset.value.listPath,
      exp_name: expName.value.trim() || 'my_voice',
      s1_epochs: s1Epochs.value,
      s2_epochs: s2Epochs.value,
      batch_size: batchSize.value,
      num_workers: dataWorkers.value,
      force: force.value,
      project_path: selectedProject.value?.path || '',
    })
    await load()
  } catch (err) {
    error.value = err instanceof Error ? err.message : String(err)
  } finally {
    starting.value = false
  }
}

async function resume(stage = '') {
  const target = resumableTraining.value
  if (!engine.client || !target || starting.value) return
  starting.value = true
  error.value = ''
  try {
    await engine.client.resumeTraining(target.id, stage)
    await load()
  } catch (err) {
    error.value = err instanceof Error ? err.message : String(err)
  } finally {
    starting.value = false
  }
}

async function primaryAction() {
  if (activeTraining.value) return
  if (resumableTraining.value) return resume()
  return start()
}

watch(
  () => engine.status,
  (status) => {
    if (status === 'ready') void load()
  },
  { immediate: true },
)

onMounted(() => {
  if (!selectedDatasetId.value && readyDatasets.value.length) selectedDatasetId.value = readyDatasets.value[0].id
  timer = window.setInterval(() => {
    if (busy.value) void load()
  }, 2000)
})

onUnmounted(() => {
  if (timer) window.clearInterval(timer)
  if (completedTimer) window.clearTimeout(completedTimer)
})
</script>

<template>
  <section class="page">
    <div class="card">
      <div class="card-head">
        <div>
          <h2>训练配置</h2>
          <p class="muted small">选择预处理完成的数据集，启动 V4 微调训练。</p>
        </div>
      </div>
      <div v-if="error" class="inline-error">{{ error }}</div>
      <label class="field">
        <span>预处理数据集</span>
        <select v-model="selectedDatasetId" class="input">
          <option value="">请选择</option>
          <option v-for="item in readyDatasets" :key="item.id" :value="item.id">{{ item.name }}</option>
        </select>
        <small class="field-hint">需要先在「预处理」页完成文本、HuBERT、说话人向量与语义提取。</small>
      </label>
      <p v-if="!readyDatasets.length" class="muted small">还没有预处理完成的数据集，请先到「预处理」页面执行。</p>
      <div class="form-grid">
        <label class="field">
          <span>实验名</span>
          <input v-model="expName" class="input" />
          <small class="field-hint">模型与实验目录的名称，用于在「模型库」里区分。</small>
        </label>
        <label class="field">
          <span>batch</span>
          <input v-model.number="batchSize" class="input" type="number" min="1" max="8" />
          <small class="field-hint">每步送入的切片数。显存 6GB 建议 1–2，12GB 可 2–4；显存不足会自动减半重试。</small>
        </label>
        <label class="field">
          <span>SoVITS 阶段训练轮数</span>
          <input v-model.number="s2Epochs" class="input" type="number" min="1" max="1000" />
          <small class="field-hint">SoVITS 阶段达到该轮数后自动停止，进入 GPT 阶段。</small>
        </label>
        <label class="field">
          <span>GPT 阶段训练轮数</span>
          <input v-model.number="s1Epochs" class="input" type="number" min="1" max="1000" />
          <small class="field-hint">GPT 阶段达到该轮数后自动完成，模型加入模型库。</small>
        </label>
        <label class="field" style="grid-column: span 2">
          <span>DataLoader 进程数：{{ dataWorkers }}</span>
          <input v-model.number="dataWorkers" type="range" min="1" max="8" step="1" :disabled="!!busy" style="width:100%" />
          <small class="field-hint">{{ busy ? '任务进行中不可修改；下次启动任务时生效。' : '并行加载数据的进程数，CPU 核数多可调 2–4；过大反而占用内存。' }}</small>
        </label>
        <label class="check" style="grid-column: span 3">
          <input v-model="force" type="checkbox" />
          <span>不足 1 分钟也强制训练</span>
          <small class="field-hint">跳过“数据总时长 ≥ 60 秒”的检查，仅建议用于流程测试。</small>
        </label>
      </div>
      <p class="muted small">
        训练顺序与 WebUI 一致：先 SoVITS 阶段，再 GPT 阶段。每个阶段达到设定轮数后自动进入下一阶段，GPT 阶段完成后最终模型加入模型库；不需要手动停止。
      </p>
      <div class="row gap" style="margin-top:14px">
        <button class="button primary" :disabled="primaryDisabled" @click="primaryAction">{{ primaryLabel }}</button>
        <button v-if="resumableTraining" class="button ghost" :disabled="starting" @click="start">重新开始</button>
      </div>
      <div v-if="activeTraining" class="job-block">
        <div class="row space-between">
          <span>{{ activeTraining.detail || '训练中' }}</span>
          <strong>{{ Math.min(100, activeTraining.progress) }}%</strong>
        </div>
        <div class="progress">
          <div class="progress-bar" :style="{ width: `${Math.min(100, activeTraining.progress)}%` }"></div>
        </div>
      </div>
      <div v-else-if="resumableTraining" class="notice">
        上次训练已停止。点「继续训练」会从最近检查点继续；已经完成或达到轮数的阶段会快速跳过，不会改变已训练好的权重。
      </div>
      <div v-else-if="completedNotice" class="banner success">
        训练已完成，最终模型已加入模型库，可以在「推理」页使用。
      </div>
    </div>

  </section>
</template>
