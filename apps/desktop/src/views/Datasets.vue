<script setup lang="ts">
import { computed, ref } from 'vue'
import ConfirmDialog from '../components/ConfirmDialog.vue'
import { isTauri } from '../lib/engine'
import { addDataset, datasets, deleteDataset, updateDataset } from '../lib/datasets'
import { projects, selectedProject } from '../lib/projects'
import { useEngineStore } from '../stores/engine'

const engine = useEngineStore()

const name = ref('')
const rawAudios = ref<string[]>([])
const error = ref('')
const message = ref('')
const checked = ref<string[]>([])
const deleteIds = ref<string[] | null>(null)
const visibleDatasets = computed(() => datasets.value.filter((item) => item.projectId === selectedProject.value?.id))
const allChecked = computed(() => visibleDatasets.value.length > 0 && checked.value.length === visibleDatasets.value.length)

function stem(path: string): string {
  return path.split(/[\\/]/).pop()?.replace(/\.[^.]+$/, '') || '数据集'
}

async function browse() {
  if (!isTauri()) return
  const { invoke } = await import('@tauri-apps/api/core')
  const paths = await invoke<string[]>('pick_audio_files')
  if (!paths.length) return
  const merged = [...rawAudios.value]
  for (const path of paths) {
    if (!merged.some((item) => item.toLowerCase() === path.toLowerCase())) merged.push(path)
  }
  rawAudios.value = merged
  if (!name.value && merged.length === 1) name.value = stem(merged[0])
}

function removePending(path: string) {
  rawAudios.value = rawAudios.value.filter((item) => item !== path)
}

async function create() {
  if (!selectedProject.value) {
    error.value = '请先在「项目」页面选择项目'
    return
  }
  if (!rawAudios.value.length) {
    error.value = '请选择原始音频'
    return
  }
  error.value = ''
  const project = selectedProject.value
  const label = name.value.trim() || stem(rawAudios.value[0])
  let files = [...rawAudios.value]
  let sourceDir: string | undefined
  if (isTauri()) {
    try {
      const { invoke } = await import('@tauri-apps/api/core')
      const copied = await invoke<string[]>('import_dataset_files', {
        projectPath: project.path,
        datasetName: label,
        files: rawAudios.value,
      })
      if (copied.length) {
        files = copied
        sourceDir = copied[0].replace(/[\\/][^\\/]+$/, '')
      }
    } catch (err) {
      error.value = err instanceof Error ? err.message : String(err)
      return
    }
  }
  addDataset(label, files, project.id, sourceDir)
  message.value = `已创建 1 个数据集，${files.length} 个音频已复制到项目 datasets 文件夹`
  name.value = ''
  rawAudios.value = []
}

function displayPath(value: string) {
  return value.replace(/^\\\\\?\\/, '')
}

function toggle(id: string) {
  checked.value = checked.value.includes(id)
    ? checked.value.filter((item) => item !== id)
    : [...checked.value, id]
}

function toggleAll(event: Event) {
  const on = (event.target as HTMLInputElement).checked
  checked.value = on ? visibleDatasets.value.map((item) => item.id) : []
}

function askDelete(ids: string[]) {
  if (ids.length) deleteIds.value = ids
}

async function importExisting(dataset: (typeof datasets.value)[number]) {
  if (!isTauri()) return
  const project = projects.value.find((item) => item.id === dataset.projectId)
  if (!project) {
    error.value = '找不到数据集所属项目'
    return
  }
  try {
    const { invoke } = await import('@tauri-apps/api/core')
    const copied = await invoke<string[]>('import_dataset_files', {
      projectPath: project.path,
      datasetName: dataset.name,
      files: dataset.rawAudios,
    })
    if (copied.length) {
      updateDataset(dataset.id, {
        rawAudios: copied,
        sourceDir: copied[0].replace(/[\\/][^\\/]+$/, ''),
      })
    }
    message.value = `已把「${dataset.name}」的音频复制到项目 datasets 文件夹`
  } catch (err) {
    error.value = err instanceof Error ? err.message : String(err)
  }
}
async function confirmDelete() {
  if (!deleteIds.value) return
  const ids = [...deleteIds.value]
  error.value = ''
  try {
    for (const id of ids) {
      const dataset = datasets.value.find((item) => item.id === id)
      if (dataset && engine.client) {
        await engine.client.deleteDatasetFiles(dataset.slicesDir, dataset.listPath, dataset.sourceDir)
      }
      deleteDataset(id)
    }
    message.value = `已删除 ${ids.length} 个数据集，切片目录与清单文件已清理`
  } catch (err) {
    error.value = err instanceof Error ? err.message : String(err)
  }
  checked.value = checked.value.filter((id) => !ids.includes(id))
  deleteIds.value = null
}
</script>

<template>
  <section class="page">
    <div class="card">
      <div class="card-head">
        <div>
          <h2>新建数据集</h2>
          <p class="muted small">上传原始音频，创建一个待预处理的数据集；一次可选中多个音频，它们属于同一个数据集。</p>
        </div>
        <span class="tag">{{ visibleDatasets.length }} 个</span>
      </div>
      <div v-if="error" class="inline-error">{{ error }}</div>
      <div v-if="message" class="banner success">{{ message }}</div>
      <label class="field">
        <span>原始音频</span>
        <div class="row gap">
          <input
            class="input"
            style="flex:1"
            :value="rawAudios.length ? `已选择 ${rawAudios.length} 个文件` : ''"
            readonly
            placeholder="选择歌曲、录音或含人声的音频，可多选"
          />
          <button v-if="isTauri()" class="button ghost" @click="browse">选择音频</button>
        </div>
      </label>
      <ul v-if="rawAudios.length" class="pending-files">
        <li v-for="path in rawAudios" :key="path">
          <span class="ellipsis">{{ path }}</span>
          <button class="button ghost small" @click="removePending(path)">移除</button>
        </li>
      </ul>
      <label class="field">
        <span>数据集名称（可选）</span>
        <input v-model="name" class="input" placeholder="留空则使用第一个音频的文件名" />
      </label>
      <button class="button primary" :disabled="!rawAudios.length" @click="create">
        创建数据集
      </button>
    </div>

    <div class="card" style="margin-top:16px">
      <div class="card-head">
        <h2>数据集列表</h2>
        <button v-if="checked.length" class="button danger small" @click="askDelete(checked)">
          批量删除（{{ checked.length }}）
        </button>
      </div>
      <div class="table-wrap">
        <table class="table fixed">
          <colgroup>
            <col style="width: 36px" />
            <col style="width: 160px" />
            <col style="width: 100px" />
            <col />
            <col style="width: 210px" />
          </colgroup>
          <thead><tr><th class="check-col"><input type="checkbox" :checked="allChecked" @change="toggleAll" /></th><th>名称</th><th>状态</th><th>原始音频</th><th>操作</th></tr></thead>
          <tbody>
            <tr v-for="item in visibleDatasets" :key="item.id">
              <td class="check-col"><input type="checkbox" :checked="checked.includes(item.id)" @change="toggle(item.id)" /></td>
              <td class="name-cell">{{ item.name }}</td>
              <td class="nowrap">{{ item.status === 'raw' ? '待预处理' : '已预处理' }}</td>
              <td class="audio-list">
                <div class="muted small">{{ item.rawAudios.length }} 个音频</div>
                <div v-for="path in item.rawAudios.slice(0, 5)" :key="path" class="audio-path" :title="displayPath(path)">{{ displayPath(path) }}</div>
                <div v-if="item.rawAudios.length > 5" class="muted tiny">…还有 {{ item.rawAudios.length - 5 }} 个</div>
              </td>
              <td class="row gap">
                <button v-if="!item.sourceDir" class="button ghost small" @click="importExisting(item)">复制到项目</button>
                <button class="button ghost small" @click="askDelete([item.id])">删除</button>
              </td>
            </tr>
            <tr v-if="!visibleDatasets.length"><td colspan="5" class="muted">还没有数据集。</td></tr>
          </tbody>
        </table>
      </div>
    </div>
    <ConfirmDialog
      :open="Boolean(deleteIds)"
      title="删除数据集"
      :message="deleteIds ? `确定删除选中的 ${deleteIds.length} 个数据集？\n将同时删除切片目录和训练清单文件；原始音频保留。` : ''"
      confirm-text="删除"
      danger
      @confirm="confirmDelete"
      @cancel="deleteIds = null"
    />
  </section>
</template>

<style scoped>
.pending-files {
  list-style: none;
  margin: 0;
  padding: 0;
  display: grid;
  gap: 6px;
  max-height: 220px;
  overflow-y: auto;
}
.pending-files li {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 7px 10px;
  border: 1px solid var(--line);
  border-radius: 8px;
  background: var(--bg);
  font-size: 12px;
}
.check-col {
  width: 36px;
  text-align: center;
}
.check-col input {
  accent-color: var(--accent);
}
.pending-files li span {
  flex: 1;
  min-width: 0;
  color: var(--muted);
}
.table.fixed {
  table-layout: fixed;
}
.name-cell {
  white-space: normal;
  overflow-wrap: anywhere;
}
.nowrap {
  white-space: nowrap;
}
.audio-list {
  white-space: normal;
  overflow-wrap: anywhere;
  word-break: break-all;
  vertical-align: top;
}
.audio-path {
  margin-top: 4px;
  line-height: 1.55;
}
</style>
