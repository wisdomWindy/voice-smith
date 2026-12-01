import { ref } from 'vue'

export function useSelection() {
  const checked = ref<string[]>([])
  const has = (id: string) => checked.value.includes(id)
  const toggle = (id: string) => {
    checked.value = has(id) ? checked.value.filter((item) => item !== id) : [...checked.value, id]
  }
  const all = (ids: string[]) => ids.length > 0 && ids.every((id) => has(id))
  const toggleAll = (ids: string[], on: boolean) => {
    if (on) {
      checked.value = [...new Set([...checked.value, ...ids])]
    } else {
      checked.value = checked.value.filter((id) => !ids.includes(id))
    }
  }
  const clear = () => {
    checked.value = []
  }
  return { checked, has, toggle, all, toggleAll, clear }
}
