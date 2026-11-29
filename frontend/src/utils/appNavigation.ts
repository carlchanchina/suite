import type { LocationQuery } from 'vue-router'

const DRIVE_PREFIX = '/drive'
const DRIVE_ORIGIN = 'https://suite.invalid'

/**
 * The Drive → Studio entry.
 *
 * Carry the Drive location as return context only when it is a path inside
 * Drive. Studio can then offer a way back to the same folder or file instead
 * of dropping the visitor at Drive's front door. A path that is not clearly
 * Drive is dropped, not repaired, so a crafted URL cannot turn the return
 * link into an open redirect.
 */
export function studioEntryFromDrive(fullPath: string): {
  name?: 'studio-home'
  path?: string
  query?: { from: 'drive'; returnTo: string }
} {
  const returnTo = safeDrivePath(fullPath)
  const studioPath = returnTo && safeStudioPath(new URL(returnTo, DRIVE_ORIGIN).searchParams.get('return_to'))
  return studioPath ? { path: studioPath } : returnTo
    ? { name: 'studio-home', query: { from: 'drive', returnTo } }
    : { name: 'studio-home' }
}

export function safeStudioPath(value: unknown): string | null {
  if (typeof value !== 'string' || !/^\/studio(?:[/?#]|$)/.test(value)) return null
  const pathname = value.split(/[?#]/, 1)[0]
  if (/[\\\u0000-\u0020\u007f]/.test(value) || /%|(?:^|\/)\.{1,2}(?:\/|$)/.test(pathname)) return null
  return value
}

/**
 * A same-origin path inside Drive, or null.
 *
 * Rejects absolute and protocol-relative URLs, backslashes and encoded
 * separators, and anything whose normalised path leaves `/drive`. Query and
 * hash are kept because Drive uses them for the current view and folder.
 */
export function safeDrivePath(value: unknown): string | null {
  if (typeof value !== 'string' || !value) return null
  if (!value.startsWith('/') || value.startsWith('//')) return null
  if (value.includes('\\') || /[\u0000-\u001f\u007f]/.test(value)) return null
  // Do not accept a path whose meaning changes if something decodes it later.
  if (/%(?:2e|2f|5c)/i.test(value.split(/[?#]/, 1)[0])) return null

  let url: URL
  try {
    url = new URL(value, DRIVE_ORIGIN)
  } catch {
    return null
  }
  if (url.origin !== DRIVE_ORIGIN) return null
  if (url.pathname !== DRIVE_PREFIX && !url.pathname.startsWith(`${DRIVE_PREFIX}/`)) {
    return null
  }
  return `${url.pathname}${url.search}${url.hash}`
}

/**
 * The safe Drive return path carried on a Studio URL, when the visit came from
 * Drive. A stray `returnTo` without the marker is ignored: the marker is what
 * says the visitor asked for this trip, not just landed on a shared link.
 */
export function driveReturnFromQuery(query: LocationQuery): string | null {
  if (query.from !== 'drive') return null
  return safeDrivePath(query.returnTo)
}
