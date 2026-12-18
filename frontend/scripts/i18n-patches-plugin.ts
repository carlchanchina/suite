import fs from 'fs'
import path from 'path'

import type { Plugin } from 'vite'

type Replacement = { old: string; new: string }
type Manifest = {
  version: number
  description?: string
  files: Record<string, Replacement[]>
}

/**
 * Apply translation-only wrappers to untouched upstream Vue/JS files.
 *
 * The Chinese UI needs `__()` around hard-coded upstream strings. Keeping those
 * edits in the official files creates dozens of merge conflicts on every
 * upstream sync, so they live in `frontend/i18n-patches.json` and are applied
 * in memory before @vitejs/plugin-vue compiles the SFC. The source files stay
 * byte-for-byte identical to the pinned upstream baseline.
 */
export function i18nPatchesPlugin(repoRoot: string): Plugin {
  const manifestPath = path.join(repoRoot, 'frontend/i18n-patches.json')
  let manifest: Manifest | undefined

  return {
    name: 'suite-i18n-source-patches',
    enforce: 'pre',
    transform(code, id) {
      if (id.includes('?')) return null

      const cleanId = path.normalize(id)
      const rel = path.relative(repoRoot, cleanId).split(path.sep).join('/')
      if (!rel.startsWith('frontend/src/')) return null

      manifest ??= JSON.parse(fs.readFileSync(manifestPath, 'utf-8')) as Manifest
      const replacements = manifest.files[rel]
      if (!replacements?.length) return null

      let output = code
      for (const [index, { old, new: next }] of replacements.entries()) {
        const first = output.indexOf(old)
        const second = first === -1 ? -1 : output.indexOf(old, first + old.length)
        if (first === -1 || second !== -1) {
          throw new Error(
            `[suite-i18n-source-patches] ${rel} replacement #${index + 1} ` +
              (first === -1 ? 'did not match' : 'matched more than once') +
              ' — update frontend/i18n-patches.json for the new upstream source',
          )
        }
        output = output.slice(0, first) + next + output.slice(first + old.length)
      }
      return { code: output, map: null }
    },
  }
}