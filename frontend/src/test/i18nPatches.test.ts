import fs from 'fs'
import path from 'path'

import { describe, expect, it } from 'vitest'

import { i18nPatchesPlugin } from '../../scripts/i18n-patches-plugin'

function findRepoRoot(): string {
  let dir = process.cwd()
  for (let depth = 0; depth < 5; depth += 1) {
    if (fs.existsSync(path.join(dir, 'frontend/i18n-patches.json'))) return dir
    if (fs.existsSync(path.join(dir, 'i18n-patches.json'))) return path.dirname(dir)
    dir = path.dirname(dir)
  }
  throw new Error('cannot locate repository root from ' + process.cwd())
}

const repoRoot = findRepoRoot()
const manifest = JSON.parse(
  fs.readFileSync(path.join(repoRoot, 'frontend/i18n-patches.json'), 'utf-8'),
) as { files: Record<string, Array<{ old: string; new: string }>> }

describe('i18n source patch manifest', () => {
  it('applies every replacement exactly once and keeps the official files untouched', () => {
    const plugin = i18nPatchesPlugin(repoRoot)
    const transform = plugin.transform as (
      code: string,
      id: string,
    ) => { code: string } | null

    for (const [rel, replacements] of Object.entries(manifest.files)) {
      const file = path.join(repoRoot, rel)
      const source = fs.readFileSync(file, 'utf-8')
      let expected = source
      for (const { old, new: next } of replacements) {
        expect(source.split(old).length - 1, rel).toBe(1)
        expected = expected.replace(old, next)
      }
      const result = transform(source, file)
      expect(result?.code, rel).toBe(expected)
      // The checked-in upstream file has no translation wrappers from this fork.
      expect(source).not.toContain("import { translate as __ } from '@/boot/translation'")
    }
  })

  it('rejects a stale replacement instead of silently shipping English', () => {
    const plugin = i18nPatchesPlugin(repoRoot)
    const transform = plugin.transform as (code: string, id: string) => unknown
    const rel = Object.keys(manifest.files)[0]
    expect(() => transform('// unrelated source\n', path.join(repoRoot, rel))).toThrow(
      /did not match/,
    )
  })
})