// Keep every manifest version in sync with the workspace root.
//
// Source of truth: the root `package.json` version. The release workflows read
// that same value for the tag and installer name, so nothing else may drift.
//
// Usage: pnpm sync:version
import { readFileSync, writeFileSync } from 'node:fs'
import { dirname, join, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'

const scriptDir = dirname(fileURLToPath(import.meta.url))
const root = resolve(scriptDir, '..')
const version = JSON.parse(readFileSync(join(root, 'package.json'), 'utf8')).version

const changed = []

function syncJson(rel, mutate) {
  const full = join(root, rel)
  const text = readFileSync(full, 'utf8')
  const next = mutate(JSON.parse(text))
  const out = `${JSON.stringify(next, null, 2)}\n`
  if (out !== text) {
    writeFileSync(full, out)
    changed.push(rel)
  }
}

function syncCargoPackageVersion(rel) {
  const full = join(root, rel)
  const text = readFileSync(full, 'utf8')
  const next = text.replace(/(\[package\][\s\S]*?^version = ")[^"]*(")/m, `$1${version}$2`)
  if (next !== text) {
    writeFileSync(full, next)
    changed.push(rel)
  }
}

syncJson('apps/desktop/package.json', (pkg) => ({ ...pkg, version }))
syncJson('packages/shared/package.json', (pkg) => ({ ...pkg, version }))
syncJson('apps/desktop/src-tauri/tauri.conf.json', (conf) => ({ ...conf, version }))
syncCargoPackageVersion('apps/desktop/src-tauri/Cargo.toml')

if (changed.length === 0) {
  console.log(`sync-version: already at ${version}`)
} else {
  console.log(`sync-version: set ${version} in ${changed.join(', ')}`)
}
