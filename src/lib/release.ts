export const APP_VERSION = typeof __APP_VERSION__ === 'string' ? __APP_VERSION__ : '0.0.0'

// Runtime and asset manifests live in a stable channel release instead of the
// per-version release: deleting an old app release must never break runtime
// installs for shipped versions. Bump the channel only when the packs change.
export const RUNTIME_CHANNEL_TAG = 'v5-runtime'
export const RUNTIME_CHANNEL_BASE = `https://github.com/wisdomWindy/voice-smith/releases/download/${RUNTIME_CHANNEL_TAG}`

export const RUNTIME_MANIFESTS: Record<string, string> = {
  // Windows uses the split runtime: embedded Python base + core/torch wheels.
  'windows-x64': `${RUNTIME_CHANNEL_BASE}/runtime-bundle.json`,
  'macos-intel': `${RUNTIME_CHANNEL_BASE}/runtime-macos-intel-manifest.json`,
  'macos-arm64': `${RUNTIME_CHANNEL_BASE}/runtime-macos-arm64-manifest.json`,
}

export const ASSETS_MANIFESTS: Record<string, string> = {
  'windows-x64': `${RUNTIME_CHANNEL_BASE}/assets-windows-x64-manifest.json`,
  'macos-intel': `${RUNTIME_CHANNEL_BASE}/assets-macos-intel-manifest.json`,
  'macos-arm64': `${RUNTIME_CHANNEL_BASE}/assets-macos-arm64-manifest.json`,
}

export function runtimeManifest(platform: string): string {
  return RUNTIME_MANIFESTS[platform] ?? RUNTIME_MANIFESTS['windows-x64']
}

export function assetsManifest(platform: string): string {
  return ASSETS_MANIFESTS[platform] ?? ASSETS_MANIFESTS['windows-x64']
}
