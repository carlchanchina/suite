import { fromPartial } from '@total-typescript/shoehorn'
import { describe, expect, it, vi } from 'vitest'
import { ref } from 'vue'
import * as Y from 'yjs'

import type { DocumentSession } from '@/apps/drive'

import type { Scene } from '../canvas/selection'
import { createLiveDrawing } from './liveDrawing'

const shared: {
  cursors: unknown[]
  doc: Y.Doc | null
  opens: number
  closes: number
  closeGate: Promise<void> | null
  onClose: (() => void) | null
} = vi.hoisted(() => ({
  cursors: new Array<unknown>(),
  doc: null,
  opens: 0,
  closes: 0,
  closeGate: null,
  onClose: null,
}))

vi.mock('@/api', () => ({ api: {}, client: {}, useUpload: () => ({}) }))
vi.mock('@/platform/collab/peers', () => ({
  peerName: () => 'Ana',
  peopleOf: () => [],
  presenceColours: () => new Map(),
}))
vi.mock('@/platform/realtime', () => ({ getRealtimeSocket: () => null }))
vi.mock('@/platform/collab', async (actual) => ({
  ...(await actual<typeof import('@/platform/collab')>()),
  watchConversion: () => ({ stop() {} }),
  openCollabRoom: async (
    args: Parameters<typeof import('@/platform/collab').openCollabRoom>[0],
  ) => {
    if (!shared.doc)
      return (await actual<typeof import('@/platform/collab')>()).openCollabRoom(args)
    shared.opens += 1
    return {
      state: 'live',
      room: {
        doc: shared.doc,
        status: { canWrite: true, saveState: 'clean', blockReason: null, isReopenNeeded: false },
        presence: {
          peers: [],
          ownPid: 1,
          ownArrival: 0,
          onChange: () => () => {},
          awareness: {
            setLocalStateField: (_field: string, value: unknown) => shared.cursors.push(value),
            getStates: () => new Map(),
            on() {},
            off() {},
          },
        },
        onChange: () => () => {},
        close: async () => {
          shared.onClose?.()
          if (shared.closeGate) await shared.closeGate
          shared.closes += 1
        },
        flush: async () => {},
      },
    }
  },
}))

function session(overrides: Partial<DocumentSession> = {}) {
  return fromPartial<DocumentSession>({
    nodeId: 'node-1',
    title: ref('Board'),
    state: ref('Active'),
    access: ref({ role: 40 }),
    ...overrides,
  })
}

function box(id: string, fields: Record<string, unknown>) {
  const shape = new Y.Map<unknown>()
  for (const [key, value] of Object.entries(fields)) shape.set(key, value)
  return [id, shape] as const
}

describe('a whiteboard joining a call', () => {
  it('shares the view the canvas showed before the room opened, so followers land on it', async () => {
    shared.doc = new Y.Doc()
    const drawing = createLiveDrawing(
      fromPartial<DocumentSession>({
        nodeId: 'node-1',
        state: ref('Active'),
        access: ref({ role: 40 }),
      }),
    )
    drawing.showView({ x: 120, y: -40, scale: 2 })

    await drawing.open()

    expect(shared.cursors.at(-1)).toMatchObject({ view: { x: 120, y: -40, scale: 2 } })
    drawing.close()
  })

  it('reopens in place by closing the current room and opening a fresh one', async () => {
    shared.doc = new Y.Doc()
    shared.opens = 0
    shared.closes = 0
    const drawing = createLiveDrawing(session())
    drawing.attach({
      scene: () => ({ rectangles: [], lines: [] }),
      show: () => {},
      isBusy: () => false,
    })
    await drawing.open()
    const first = drawing.room.value

    await drawing.reopen()

    expect([shared.opens, shared.closes]).toEqual([2, 1])
    expect(drawing.room.value).not.toBe(first)
    expect(drawing.mode.value).toBe('live')
    drawing.close()
  })

  it('opens only one room when Reload is pressed twice before the old room closes', async () => {
    shared.doc = new Y.Doc()
    shared.opens = 0
    shared.closes = 0
    let releaseClose = () => {}
    const closeStarted = new Promise<void>((resolve) => {
      shared.onClose = resolve
    })
    shared.closeGate = new Promise<void>((resolve) => {
      releaseClose = resolve
    })
    const drawing = createLiveDrawing(session())
    drawing.attach({
      scene: () => ({ rectangles: [], lines: [] }),
      show: () => {},
      isBusy: () => false,
    })
    await drawing.open()

    const first = drawing.reopen()
    const second = drawing.reopen()
    await closeStarted
    await Promise.resolve()
    expect(shared.opens).toBe(1)

    releaseClose()
    shared.closeGate = null
    shared.onClose = null
    await Promise.all([first, second])

    expect([shared.opens, shared.closes]).toEqual([2, 1])
    expect(drawing.mode.value).toBe('live')
    drawing.close()
  })

  it('keeps the last scene and pauses editing when the merged scene cannot be drawn', async () => {
    const doc = new Y.Doc()
    shared.doc = doc
    const geometry = { x: 0, y: 0, width: 10, height: 10, rotation: 0, cornerRadius: 0 }
    doc.getMap('rectangles').set(...box('kept', geometry))
    const drawing = createLiveDrawing(session())
    const shown: unknown[] = []
    drawing.attach({
      scene: () => ({ rectangles: [], lines: [] }),
      show: (scene) => shown.push(scene),
      isBusy: () => false,
    })
    await drawing.open()
    expect([drawing.editable.value, shown.length]).toEqual([true, 2])

    const remote = new Y.Doc()
    Y.applyUpdate(remote, Y.encodeStateAsUpdate(doc))
    remote.getMap('rectangles').set(...box('broken', { ...geometry, x: 'left' }))
    Y.applyUpdate(doc, Y.encodeStateAsUpdate(remote), 'remote')

    expect([drawing.editable.value, drawing.isUnreadable.value, shown.length]).toEqual([
      false,
      true,
      2,
    ])
    drawing.close()
  })

  it('keeps readability and committed shapes across edit -> view -> edit with a real room', async () => {
    shared.doc = null
    document.cookie = 'user_id=member%40example.com; path=/'
    const doc = new Y.Doc()
    const g = { x: 10, y: 20, width: 40, height: 30, rotation: 0, cornerRadius: 0 }
    doc.getMap('rectangles').set(...box('rect-1', { id: 'rect-1', ...g }))
    const frame = (header: unknown, cp: Uint8Array = new Uint8Array()) => {
      const h = new TextEncoder().encode(JSON.stringify(header))
      const out = new Uint8Array(12 + h.length + cp.length)
      const view = new DataView(out.buffer)
      view.setUint32(0, h.length)
      view.setUint32(4 + h.length, cp.length)
      out.set(h, 4)
      out.set(cp, 8 + h.length)
      return new Response(out)
    }
    let [rev, refuse] = [0, false]
    const open = { proto: 1, state: 'live', lineage: 'L', can_write: true, client_id: 2 }
    const fetch = async (url: string, init?: RequestInit) => {
      if (refuse) return new Response(JSON.stringify({ collab: 'not_found' }), { status: 404 })
      if (url.endsWith('/document')) return frame(open, Y.encodeStateAsUpdate(doc))
      if (init?.method !== 'POST') return frame({ proto: 1, state: 'live' })
      const body = new Uint8Array(await new Response(init.body).arrayBuffer())
      const len = new DataView(body.buffer).getUint32(0)
      const { to } = JSON.parse(new TextDecoder().decode(body.subarray(4, 4 + len)))
      Y.applyUpdate(doc, body.subarray(4 + len))
      return new Response(JSON.stringify({ rev: ++rev, head: rev, acked: to }))
    }
    const access = ref({ role: 40 })
    let onRefresh = (_fresh: { state: 'Active'; role: number }) => {}
    const drawing = createLiveDrawing(
      session({
        access,
        credentials: fromPartial({ fetch }),
        onAccessRefresh: (fn) => ((onRefresh = fn), () => {}),
      }),
    )
    let shown: Scene = { rectangles: [], lines: [] }
    const host = { scene: () => shown, show: (s: Scene) => (shown = s), isBusy: () => false }
    let detach = drawing.attach(host)
    await drawing.open()

    shown = {
      rectangles: [...shown.rectangles, { id: 'ellipse-1', kind: 'ellipse', ...g }],
      lines: [],
    }
    drawing.commit()
    await drawing.flush()
    const rotate = async (role: number) => {
      refuse = true
      await drawing.room.value!.pull()
      expect(drawing.readable.value).toBe(true)
      refuse = false
      onRefresh({ state: 'Active', role })
      access.value = { role }
    }
    await rotate(10)
    await vi.waitFor(() => expect(drawing.room.value!.status.blockReason).toBeNull())
    expect(drawing.editable.value).toBe(false)
    detach()
    detach = drawing.attach(host)
    expect(shown.rectangles.map((s) => s.id).sort()).toEqual(['ellipse-1', 'rect-1'])

    await rotate(40)
    await vi.waitFor(() => expect(drawing.editable.value).toBe(true))
    await drawing.flush()
    expect([...doc.getMap('rectangles').keys()].sort()).toEqual(['ellipse-1', 'rect-1'])
    detach()
    drawing.close()
  })
})
