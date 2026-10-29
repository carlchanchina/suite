import { beforeEach, describe, expect, it, vi } from 'vitest'

import { translate } from '@/boot/translation'
import { bootstrap } from './runtime'

const { createResource } = vi.hoisted(() => ({ createResource: vi.fn() }))
vi.mock('frappe-ui', () => ({ createResource }))

describe('Sheets translations', () => {
  beforeEach(() => {
    delete window.translatedMessages
    createResource.mockReset()
  })

  it('waits for Chinese messages before finishing bootstrap', async () => {
    let deliver!: (messages: Record<string, string>) => void
    const response = new Promise<Record<string, string>>((resolve) => { deliver = resolve })
    createResource.mockImplementation(({ transform }) => ({
      fetch: () => response.then(transform),
    }))

    const ready = bootstrap()
    expect(ready).toBeInstanceOf(Promise)
    expect(translate('New Sheet')).toBe('New Sheet')
    deliver({ 'New Sheet': '新建表格', 'Share · {0}': '共享 · {0}' })
    await ready
    expect(translate('New Sheet')).toBe('新建表格')
    expect(translate('Share · {0}', [3])).toBe('共享 · 3')
  })

  it('keeps an existing Suite language table when entering Sheets', () => {
    window.translatedMessages = { Save: '保存' }
    bootstrap()
    expect(createResource).not.toHaveBeenCalled()
    expect(translate('Save')).toBe('保存')
  })

  it('propagates translation loading errors to the route lifecycle', async () => {
    createResource.mockReturnValue({ fetch: () => Promise.reject(new Error('offline')) })
    await expect(bootstrap()).rejects.toThrow('offline')
  })
})
