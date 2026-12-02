<script setup lang="ts">
import { ref } from 'vue'
import ConfirmDialog from '../components/ConfirmDialog.vue'
import ProjectCreateDialog from '../components/ProjectCreateDialog.vue'
import { isTauri } from '../lib/engine'
import { useSelection } from '../lib/selection'
import { confirmDialog } from '../lib/dialog'
import {
  addProject,
  projects,
  removeProject,
  selectProject,
  selectedProjectId,
} from '../lib/projects'

const error = ref('')
const busy = ref(false)
const showCreate = ref(false)
const createError = ref('')
const pendingDelete = ref<{ id: string; name: string; path: string } | null>(null)
const deleting = ref(false)
const sel = useSelection()

async function batchRemove() {
  if (!isTauri() || !sel.checked.value.length) return
  const ids = [...sel.checked.value]
  if (!(await confirmDialog({
    title: '批量删除项目',
    message: `删除选中的 ${ids.length} 个项目？项目文件夹及其中所有数据将被永久删除。`,
    confirmText: '删除',
    danger: true,
  }))) return
  try {
    const { invoke } = await import('@tauri-apps/api/core')
    for (const id of ids) {
      const project = projects.value.find((item) => item.id === id)
      if (!project) continue
      await invoke('delete_project', { path: project.path })
      removeProject(id)
    }
    sel.clear()
  } catch (err) {
    error.value = err instanceof Error ? err.message : String(err)
  }
}

function openCreate() {
  createError.value = ''
  showCreate.value = true
}

async function createProject(name: string) {
  if (!isTauri()) {
    createError.value = '仅桌面端支持创建项目'
    return
  }
  busy.value = true
  createError.value = ''
  try {
    const { invoke } = await import('@tauri-apps/api/core')
    const path = await invoke<string>('create_project', { name })
    addProject(path)
    showCreate.value = false
  } catch (err) {
    createError.value = err instanceof Error ? err.message : String(err)
  } finally {
    busy.value = false
  }
}

async function openFolder(path: string) {
  if (!isTauri()) {
    error.value = '仅桌面端支持打开文件夹'
    return
  }
  error.value = ''
  try {
    const { invoke } = await import('@tauri-apps/api/core')
    await invoke('open_folder', { path })
  } catch (err) {
    error.value = err instanceof Error ? err.message : String(err)
  }
}

function askRemove(id: string, name: string, path: string) {
  pendingDelete.value = { id, name, path }
}

async function confirmRemove() {
  if (!pendingDelete.value || deleting.value) return
  deleting.value = true
  try {
    const { invoke } = await import('@tauri-apps/api/core')
    await invoke('delete_project', { path: pendingDelete.value.path })
    removeProject(pendingDelete.value.id)
    pendingDelete.value = null
    error.value = ''
  } catch (err) {
    error.value = err instanceof Error ? err.message : String(err)
  } finally {
    deleting.value = false
  }
}
</script>

<template>
  <section class="page">
    <div class="card">
      <div class="card-head">
        <div>
          <h2>项目工作区</h2>
          <p class="muted small">每个项目使用一个独立文件夹保存数据集、训练和推理产物。</p>
          <p class="muted small">项目固定创建在安装目录的 <code>projects</code> 文件夹中，不能更改位置。</p>
        </div>
        <div class="row gap">
          <button v-if="sel.checked.value.length" class="button danger small" @click="batchRemove">
            批量删除（{{ sel.checked.value.length }}）
          </button>
          <button class="button primary" @click="openCreate">
            {{ busy ? '创建中…' : '创建项目' }}
          </button>
        </div>
      </div>
      <div v-if="error" class="inline-error">{{ error }}</div>
      <p class="muted small">点击项目卡片选中项目，后续数据集、预处理、训练和推理都在选中项目中进行。</p>
    </div>

    <div class="project-grid">
      <div
        v-for="project in projects"
        :key="project.id"
        class="voice-card project-card"
        :style="project.id === selectedProjectId ? 'border-color:var(--accent);box-shadow:0 0 0 1px var(--accent)' : ''"
        @click="selectProject(project.id)"
      >
        <div class="project-head">
          <input type="checkbox" :checked="sel.has(project.id)" @click.stop @change="sel.toggle(project.id)" />
          <div class="voice-avatar">{{ project.name.slice(0, 1) }}</div>
          <div class="project-title">
            <strong :title="project.name">{{ project.name }}</strong>
            <div class="muted tiny">{{ project.id === selectedProjectId ? '已选中' : '未选中' }}</div>
          </div>
        </div>
        <div class="muted tiny project-path" :title="project.path">{{ project.path }}</div>
        <div class="row gap project-actions">
          <button class="button ghost small" @click.stop="openFolder(project.path)">打开项目</button>
          <button class="button ghost small" @click.stop="askRemove(project.id, project.name, project.path)">删除</button>
        </div>
      </div>
    </div>
    <p v-if="!projects.length" class="muted small">还没有项目，点击右上角「创建项目」。</p>

    <ProjectCreateDialog
      :open="showCreate"
      :busy="busy"
      :error="createError"
      @create="createProject"
      @cancel="showCreate = false"
    />

    <ConfirmDialog
      :open="Boolean(pendingDelete)"
      title="删除项目"
      :message="pendingDelete ? `确定删除项目「${pendingDelete.name}」？\n项目文件夹及其中所有数据将被永久删除。` : ''"
      confirm-text="删除"
      danger
      @confirm="confirmRemove"
      @cancel="pendingDelete = null"
    />
  </section>
</template>
