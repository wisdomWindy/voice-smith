<script setup lang="ts">
import { ref, watch } from 'vue'
import { useEngineStore } from '../stores/engine'
import type { ModelFile } from '../lib/engine'
import { useSelection } from '../lib/selection'
import { confirmDialog } from '../lib/dialog'

const engine = useEngineStore()
const items = ref<ModelFile[]>([])
const error = ref('')
const message = ref('')
const sel = useSelection()

async function load() {
  if (!engine.client) return
  try {
    items.value = await engine.client.models()
  } catch (err) {
    error.value = err instanceof Error ? err.message : String(err)
  }
}

async function remove(item: ModelFile) {
  if (!engine.client) return
  if (!(await confirmDialog({
    title: '删除模型文件',
    message: `删除模型文件「${item.name}」？该文件不可恢复。`,
    confirmText: '删除',
    danger: true,
  }))) return
  try {
    await engine.client.deleteModel(item.id)
    message.value = `已删除 ${item.name}`
    await load()
  } catch (err) {
    error.value = err instanceof Error ? err.message : String(err)
  }
}

async function openFolder(item: ModelFile) {
  try {
    const { invoke } = await import('@tauri-apps/api/core')
    await invoke('open_folder', { path: item.path })
  } catch (err) {
    error.value = err instanceof Error ? err.message : String(err)
  }
}

function toggleAll(event: Event) {
  sel.toggleAll(items.value.map((item) => item.id), (event.target as HTMLInputElement).checked)
}

async function batchRemove() {
  if (!engine.client) return
  const ids = [...sel.checked.value]
  if (!ids.length) return
  if (!(await confirmDialog({
    title: '批量删除模型文件',
    message: `删除选中的 ${ids.length} 个模型文件？文件不可恢复。`,
    confirmText: '删除',
    danger: true,
  }))) return
  error.value = ''
  try {
    for (const id of ids) await engine.client.deleteModel(id)
    sel.clear()
    message.value = `已删除 ${ids.length} 个模型文件`
    await load()
  } catch (err) {
    error.value = err instanceof Error ? err.message : String(err)
  }
}

function size(bytes: number) {
  if (bytes >= 1024 ** 3) return `${(bytes / 1024 ** 3).toFixed(2)} GB`
  if (bytes >= 1024 ** 2) return `${(bytes / 1024 ** 2).toFixed(1)} MB`
  return `${Math.round(bytes / 1024)} KB`
}

watch(
  () => engine.status,
  (status) => {
    if (status === 'ready') void load()
  },
  { immediate: true },
)
</script>

<template>
  <section class="page">
    <div class="card">
      <div class="card-head">
        <div>
          <h2>训练产出模型</h2>
          <p class="muted small">只显示已完成 S1 和 S2 两个阶段的最终模型；S1 中断或只完成部分阶段的检查点不会出现在这里。</p>
        </div>
        <div class="row gap">
          <button v-if="sel.checked.value.length" class="button danger small" @click="batchRemove">
            批量删除（{{ sel.checked.value.length }}）
          </button>
          <button class="button ghost" @click="load">刷新</button>
        </div>
      </div>
      <div v-if="error" class="inline-error">{{ error }}</div>
      <div v-if="message" class="banner success">{{ message }}</div>
      <div class="table-wrap">
        <table class="table">
          <thead><tr><th class="check-col"><input type="checkbox" :checked="sel.all(items.map((item) => item.id))" @change="toggleAll" /></th><th>实验</th><th>类型</th><th>文件</th><th>大小</th><th>修改时间</th><th></th></tr></thead>
          <tbody>
            <tr v-for="item in items" :key="item.id">
              <td class="check-col"><input type="checkbox" :checked="sel.has(item.id)" @change="sel.toggle(item.id)" /></td>
              <td>{{ item.experiment }}</td>
              <td><span class="tag">{{ item.kind }}</span></td>
              <td class="mono small">{{ item.name }}</td>
              <td>{{ size(item.size) }}</td>
              <td class="muted small">{{ item.modified_at.slice(0, 19).replace('T', ' ') }}</td>
              <td class="row gap">
                <button class="button ghost small" @click="openFolder(item)">打开文件夹</button>
                <button class="button danger small" @click="remove(item)">删除</button>
              </td>
            </tr>
            <tr v-if="!items.length"><td colspan="7" class="muted">还没有训练模型。</td></tr>
          </tbody>
        </table>
      </div>
    </div>
  </section>
</template>
