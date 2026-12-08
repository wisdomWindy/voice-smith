import { isTauri } from './engine'

/** 关闭窗口时应用执行的行为。 */
export type CloseBehavior = 'minimizeToTray' | 'quit'

/** 未写过设置时的默认行为：隐藏到系统托盘。 */
export const DEFAULT_CLOSE_BEHAVIOR: CloseBehavior = 'minimizeToTray'

/**
 * 读取当前关闭行为。Rust 侧为唯一权威值，前端只做镜像。
 * @see set_close_behavior
 */
export async function getCloseBehavior(): Promise<CloseBehavior> {
  if (!isTauri()) return DEFAULT_CLOSE_BEHAVIOR
  const { invoke } = await import('@tauri-apps/api/core')
  return await invoke<CloseBehavior>('get_close_behavior')
}

/**
 * 写入关闭行为。失败时抛出错误，调用方必须把界面回滚到真实生效值。
 * @see get_close_behavior
 */
export async function setCloseBehavior(value: CloseBehavior): Promise<void> {
  if (!isTauri()) return
  const { invoke } = await import('@tauri-apps/api/core')
  await invoke('set_close_behavior', { behavior: value })
}
