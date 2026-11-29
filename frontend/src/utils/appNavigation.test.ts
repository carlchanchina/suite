import { describe, expect, it } from 'vitest'

import {
  driveReturnFromQuery,
  safeDrivePath,
  studioEntryFromDrive,
} from './appNavigation'

describe('studioEntryFromDrive', () => {
  it('returns to the originating Studio page', () => {
    expect(studioEntryFromDrive('/drive?return_to=%2Fstudio%2Ftemplates')).toEqual({
      path: '/studio/templates',
    })
  })

  it.each(['//example.test', '/studio/../desk', '/studio/%2e%2e/desk'])(
    'rejects unsafe Studio return context %s',
    (returnTo) => {
      const drivePath = '/drive?return_to=' + encodeURIComponent(returnTo)
      expect(studioEntryFromDrive(drivePath).name).toBe('studio-home')
    },
  )
  it('keeps the current Drive location as return context', () => {
    expect(studioEntryFromDrive('/drive/d/folder-1?view=grid#top')).toEqual({
      name: 'studio-home',
      query: {
        from: 'drive',
        returnTo: '/drive/d/folder-1?view=grid#top',
      },
    })
  })

  it('keeps Drive home as return context too', () => {
    expect(studioEntryFromDrive('/drive')).toEqual({
      name: 'studio-home',
      query: { from: 'drive', returnTo: '/drive' },
    })
  })

  it.each([
    ['another app', '/studio'],
    ['a sibling path', '/driveevil'],
    ['a path that normalises out of Drive', '/drive/../admin'],
    ['an encoded traversal', '/drive/%2e%2e/admin'],
    ['an absolute URL', 'https://example.test/drive/f/1'],
    ['a protocol-relative URL', '//example.test/drive/f/1'],
    ['a backslash path', '/drive\\..\\admin'],
  ])('drops return context for %s', (_label, path) => {
    expect(studioEntryFromDrive(path)).toEqual({ name: 'studio-home' })
  })
})

describe('safeDrivePath', () => {
  it('accepts a normalised Drive path with its query and hash', () => {
    expect(safeDrivePath('/drive/d/x/../y?view=list#row-2')).toBe(
      '/drive/d/y?view=list#row-2',
    )
  })

  it.each([
    [null],
    [undefined],
    [42],
    [''],
    ['drive'],
    ['/driveevil'],
    ['/drive/%2fadmin'],
    ['/drive/%5cadmin'],
  ])('rejects %s', (value) => {
    expect(safeDrivePath(value)).toBeNull()
  })
})

describe('driveReturnFromQuery', () => {
  it('returns the Drive path only when the visit was marked as coming from Drive', () => {
    expect(
      driveReturnFromQuery({ from: 'drive', returnTo: '/drive/f/file-1' }),
    ).toBe('/drive/f/file-1')
  })

  it('ignores a stray returnTo without the Drive marker', () => {
    expect(driveReturnFromQuery({ returnTo: '/drive/f/file-1' })).toBeNull()
    expect(driveReturnFromQuery({ from: 'studio', returnTo: '/drive' })).toBeNull()
  })

  it('ignores an unsafe returnTo even with the marker', () => {
    expect(
      driveReturnFromQuery({ from: 'drive', returnTo: '/admin' }),
    ).toBeNull()
    expect(
      driveReturnFromQuery({
        from: 'drive',
        returnTo: 'https://example.test/drive',
      }),
    ).toBeNull()
  })
})
