import { reactive } from 'vue'

export type ConfirmOptions = {
  title: string
  message: string
  confirmText?: string
  cancelText?: string
  danger?: boolean
}

type ConfirmState = ConfirmOptions & {
  open: boolean
  resolve?: (value: boolean) => void
}

export const confirmState = reactive<ConfirmState>({
  open: false,
  title: '',
  message: '',
  confirmText: '确定',
  cancelText: '取消',
  danger: false,
})

export function confirmDialog(options: ConfirmOptions): Promise<boolean> {
  return new Promise((resolve) => {
    confirmState.resolve?.(false)
    Object.assign(confirmState, {
      confirmText: '确定',
      cancelText: '取消',
      danger: false,
      ...options,
      open: true,
      resolve,
    })
  })
}

export function settleConfirm(value: boolean) {
  confirmState.open = false
  const resolve = confirmState.resolve
  confirmState.resolve = undefined
  resolve?.(value)
}
