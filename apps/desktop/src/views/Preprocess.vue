<script setup lang="ts">
import { computed, ref } from 'vue'
import { useEngineStore } from '../stores/engine'
import { datasets } from '../lib/datasets'
import { selectedProject } from '../lib/projects'

const engine = useEngineStore()
const selectedId = ref(datasets.value[0]?.id || '')
const creating = ref(false)
const error = ref('')
const message = ref('')
const deechoEnabled = ref(false)
const deechoStrength = ref(10)

const visibleDatasets = computed(() => datasets.value.filter((item) => item.projectId === selectedProject.value?.id))
const selected = computed(() => visibleDatasets.value.find((item) => item.id === selectedId.value))
const canRun = computed(() => Boolean(selected.value && engine.client && engine.status === 'ready' && !creating.value))

async function run() {
  if (!engine.client || !selected.value) return
  if (!selected.value.rawAudios.length) {
    error.value = '数据集没有原始音频'
    return
  }
  creating.value = true
  error.value = ''
  message.value = ''
  try {
    const task = await engine.client.createTask('preprocess', `预处理 · ${selected.value.name}`, {
      dataset_id: selected.value.id,
      dataset_name: selected.value.name,
      project_path: selectedProject.value?.path || '',
      audio_paths: [...selected.value.rawAudios],
      language: 'zh',
      speaker: 'speaker',
      min_sec: 5,
      deecho_agg: deechoEnabled.value ? deechoStrength.value : 0,
    })
    message.value = `已加入队列：${task.title}（切换页面不会中断，进度请在「任务」页查看）`
  } catch (err) {
    error.value = err instanceof Error ? err.message : String(err)
  } finally {
    creating.value = false
  }
}
</script>

<template>
  <section class="page">
    <div class="card">
      <div class="card-head">
        <div>
          <h2>预处理配置</h2>
          <p class="muted small">选择数据集，自动执行 V4 预处理：人声分离、切片、ASR、训练清单。</p>
        </div>
      </div>
      <div v-if="error" class="inline-error">{{ error }}</div>
      <div v-if="message" class="banner success">{{ message }}</div>
      <label class="field">
        <span>数据集</span>
        <select v-model="selectedId" class="input">
          <option v-for="item in visibleDatasets" :key="item.id" :value="item.id">
            {{ item.name }} · {{ item.rawAudios.length }} 个音频 · {{ item.status === 'raw' ? '待预处理' : '已预处理' }}
          </option>
        </select>
      </label>
      <p class="muted small">
        人声处理顺序：Roformer 提取人声 → onnx_dereverb 去混响 → 可选 DeEchoAggressive 去回声；之后仍按原流程切片、ASR、生成训练清单。
      </p>
      <label class="check">
        <input v-model="deechoEnabled" type="checkbox" />
        <span>去回声（DeEchoAggressive，可选）</span>
      </label>
      <label v-if="deechoEnabled" class="field">
        <span>去回声强度 {{ deechoStrength }}</span>
        <input v-model.number="deechoStrength" class="range" type="range" min="1" max="20" step="1" />
      </label>
      <p class="muted small">
        每次点击都会创建一个独立任务，按顺序排队执行；任务统一在「任务」页查看、取消或删除。
      </p>
      <button class="button primary" :disabled="!canRun" @click="run">
        {{ creating ? '提交中…' : '开始预处理' }}
      </button>
    </div>
  </section>
</template>
