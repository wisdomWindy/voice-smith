<script setup lang="ts">
import { onMounted, ref, watch } from 'vue'
import { useEngineStore } from '../stores/engine'
import type { Job } from '../lib/engine'
import { useSelection } from '../lib/selection'
import { confirmDialog } from '../lib/dialog'

const engine = useEngineStore()
const items = ref<Job[]>([])
const error = ref('')
const sel = useSelection()

function toggleAll(event: Event) {
  sel.toggleAll(items.value.map((item) => item.id), (event.target as HTMLInputElement).checked)
}

async function batchDelete() {
  if (!engine.client) return
  const ids = [...sel.checked.value]
  if (!ids.length) return
  if (!(await confirmDialog({
    title: '批量删除推理记录',
    message: `删除选中的 ${ids.length} 条推理记录和对应音频？`,
    confirmText: '删除',
    danger: true,
  }))) return
  error.value = ''
  try {
    for (const id of ids) await engine.client.deleteJob(id)
    sel.clear()
    await load()
  } catch (err) {
    error.value = err instanceof Error ? err.message : String(err)
  }
}

async function load() {
  if (!engine.client) return
  try {
    items.value = await engine.client.jobs()
  } catch (err) {
    error.value = err instanceof Error ? err.message : String(err)
  }
}

function saveBlob(blob: Blob, filename: string) {
  const url = URL.createObjectURL(blob)
  const anchor = document.createElement('a')
  anchor.href = url
  anchor.download = filename
  anchor.click()
  window.setTimeout(() => URL.revokeObjectURL(url), 1000)
}

async function download(item: Job, format: 'wav' | 'mp3') {
  if (!engine.client) return
  try {
    saveBlob(await engine.client.exportBlob(item.id, format), `${item.id}.${format}`)
  } catch (err) {
    error.value = err instanceof Error ? err.message : String(err)
  }
}

watch(
  () => engine.status,
  (status) => {
    if (status === 'ready') void load()
  },
  { immediate: true },
)

onMounted(() => {
  if (engine.status === 'ready') void load()
})
</script>

<template>
  <section class="page">
    <div class="card">
      <div class="card-head">
        <div>
          <h2>合成记录</h2>
          <p class="muted small">本地任务与产物；音频只保存在本机。</p>
        </div>
        <div class="row gap">
          <button v-if="sel.checked.value.length" class="button danger small" @click="batchDelete">
            批量删除（{{ sel.checked.value.length }}）
          </button>
          <button class="button ghost" @click="load">刷新</button>
        </div>
      </div>
      <div v-if="error" class="inline-error">{{ error }}</div>
      <div class="table-wrap">
        <table class="table">
          <thead><tr><th class="check-col"><input type="checkbox" :checked="sel.all(items.map((item) => item.id))" @change="toggleAll" /></th><th>任务</th><th>文本</th><th>状态</th><th>进度</th><th>创建</th><th>导出</th></tr></thead>
          <tbody>
            <tr v-for="item in items" :key="item.id">
              <td class="check-col"><input type="checkbox" :checked="sel.has(item.id)" @change="sel.toggle(item.id)" /></td>
              <td class="muted small">{{ item.id }}</td>
              <td class="ellipsis" style="max-width:360px">{{ item.text }}</td>
              <td><span class="tag" :class="item.status">{{ item.status }}</span></td>
              <td>{{ item.progress }}%</td>
              <td class="muted small">{{ (item.created_at || '').slice(0, 19).replace('T', ' ') }}</td>
              <td>
                <div class="row gap">
                  <button class="button ghost small" :disabled="item.status !== 'succeeded'" @click="download(item, 'wav')">WAV</button>
                  <button class="button ghost small" :disabled="item.status !== 'succeeded'" @click="download(item, 'mp3')">MP3</button>
                </div>
              </td>
            </tr>
            <tr v-if="!items.length"><td colspan="7" class="muted">还没有任务。</td></tr>
          </tbody>
        </table>
      </div>
    </div>
  </section>
</template>
