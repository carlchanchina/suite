<template>
  <div
    ref="tile"
    class="relative flex flex-col overflow-hidden rounded-6 bg-surface-base text-ink-gray-8"
    :data-content-share="share.name"
  >
    <div
      class="flex h-10 shrink-0 items-center gap-2 border-b border-outline-gray-1 px-3"
      :class="{ 'pointer-events-auto': isPinned }"
    >
      <span class="size-4 shrink-0 text-ink-gray-6" :class="icon" aria-hidden="true" />
      <span class="min-w-0 truncate text-base font-medium" :title="share.title">
        {{ share.title || __('Untitled') }}
      </span>
      <span
        v-if="!controller?.isSharer.value"
        class="shrink-0 truncate rounded-full bg-surface-gray-2 px-2 py-0.5 text-xs text-ink-gray-6"
      >
        {{ share.sharer_name }}
      </span>
      <span class="min-w-0 flex-1" />
      <Badge
        v-if="isEncryptedCall"
        variant="subtle"
        theme="amber"
        size="sm"
        :label="__('Not end-to-end encrypted')"
      />
      <Button
        v-if="interactive && !isPinned"
        size="sm"
        variant="ghost"
        icon="lucide-pin"
        :tooltip="__('Pin document')"
        :aria-label="__('Pin document')"
        @click="togglePin"
      />
      <template v-if="isPinned && interactive">
        <div
          v-if="followablePeers.length"
          class="flex items-center"
          role="group"
          :aria-label="__('Follow')"
        >
          <Tooltip v-for="peer in shownPeers" :key="peer.id" :text="followLabel(peer)">
            <button
              type="button"
              class="flex rounded-full p-0.5"
              :class="
                peer.id === followedUser
                  ? 'ring-2 ring-inset ring-outline-gray-5'
                  : 'opacity-60 hover:opacity-100'
              "
              :aria-label="followLabel(peer)"
              :aria-pressed="peer.id === followedUser"
              @click="toggleFollow(peer.id)"
            >
              <MeetAvatar :image="peer.avatar" :label="peer.name" size="sm" />
            </button>
          </Tooltip>
          <Dropdown v-if="hiddenPeers.length && !isFullscreen" :options="hiddenFollowOptions">
            <button
              type="button"
              class="flex size-6 items-center justify-center rounded-full bg-surface-gray-2 text-xs text-ink-gray-6"
              :aria-label="__('Follow someone else')"
            >
              +{{ hiddenPeers.length }}
            </button>
          </Dropdown>
        </div>
        <Button
          v-if="controller?.canStop.value"
          size="sm"
          variant="subtle"
          :label="__('Stop sharing')"
          @click="controller.stop()"
        />
        <Button
          v-if="isFullscreen"
          size="sm"
          variant="ghost"
          icon-left="lucide-minimize-2"
          :label="__('Exit fullscreen')"
          @click="toggleFullscreen"
        />
        <Dropdown v-else :options="moreOptions" placement="right">
          <Button
            size="sm"
            variant="ghost"
            icon="lucide-ellipsis"
            :tooltip="__('More actions')"
            :aria-label="__('More actions')"
          />
        </Dropdown>
      </template>
    </div>
    <div
      class="relative flex min-h-0 flex-1"
      :data-content-share-document="share.name"
      :inert="!isPinned || !interactive || undefined"
    >
      <component
        :is="surface"
        v-if="surface && session"
        :key="session.nodeId"
        :session="session"
        focused
        :follow="followedUser"
        class="h-full min-h-0 w-full min-w-0"
        @update:follow="followedUser = $event"
      />
      <div v-else-if="failure" class="m-auto max-w-sm px-6 text-center" role="status">
        <span class="lucide-lock-keyhole mx-auto block size-6 text-ink-gray-5" aria-hidden="true" />
        <p class="mt-2 text-p-sm text-ink-gray-6">{{ failure }}</p>
      </div>
      <div
        v-else
        class="m-auto text-sm text-ink-gray-5"
        role="status"
        :aria-label="__('Opening document')"
      >
        <span class="lucide-loader-circle size-5 animate-spin" aria-hidden="true" />
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { useEventListener } from '@vueuse/core'
import { Badge, Button, Tooltip } from 'frappe-ui'
import {
  computed,
  inject,
  nextTick,
  onBeforeUnmount,
  ref,
  shallowRef,
  watch,
  type Component,
} from 'vue'

import {
  driveNodeRoute,
  openDocumentSession,
  rememberDriveLink,
  type DocumentSession,
} from '@/apps/drive'
import { DOCUMENT_TYPES_KEY } from '@/platform/contracts'
import { Dropdown, toast } from '@/platform/feedback'
import { translate as __ } from '@/platform/translation'
import { TransportError } from '@/platform/transport'

import { useContentShare, type ContentShare } from '../composables/useContentShare'
import { useE2EEState } from '../composables/useE2EEState'
import { useMeetingContext } from '../composables/useMeetingContext'
import { useMeetingStage } from '../composables/useMeetingStage'
import MeetAvatar from './MeetAvatar.vue'

const props = withDefaults(
  defineProps<{
    share: ContentShare
    pinned: boolean
    interactive?: boolean
  }>(),
  { interactive: true },
)

const controller = useContentShare()
const meetingCtx = useMeetingContext()
const stage = useMeetingStage()
const grid = stage?.grid ?? meetingCtx?.gridLayout
const isEncryptedCall = useE2EEState().isContextReady
const documentTypes = inject(DOCUMENT_TYPES_KEY, [])
const tile = ref<HTMLElement | null>(null)
const isFullscreen = ref(false)
const session = shallowRef<DocumentSession | null>(null)
const surface = shallowRef<Component | null>(null)
const failure = ref('')
let opening = 0

const ICONS = new Map([
  ['Writer Document', 'lucide-file-text'],
  ['Sheet', 'lucide-sheet'],
  ['Presentation', 'lucide-presentation'],
  ['Drawing', 'lucide-pen-tool'],
])
const icon = computed(() => ICONS.get(props.share.content_doctype) ?? 'lucide-file')
type FollowablePeer = { id: string; name: string; avatar?: string | null }
const followedUser = ref<string | null>(null)
watch(
  () => props.share.name,
  () => {
    followedUser.value = controller?.isSharer.value ? null : props.share.sharer
  },
  { immediate: true },
)
const localUserId = computed(() => {
  const local = stage?.local?.value ?? meetingCtx?.currentUser?.currentUser?.value
  return local?.user_id ? String(local.user_id) : null
})
const followablePeers = computed(() => {
  const byId = new Map<string, FollowablePeer>()
  if (!controller?.isSharer.value && props.share.sharer) {
    byId.set(props.share.sharer, { id: props.share.sharer, name: props.share.sharer_name })
  }
  const participants =
    stage?.participants?.value ?? meetingCtx?.participantStore?.participants ?? {}
  for (const participant of Object.values(participants)) {
    if (!participant.user_id || participant.is_guest || participant.user_id === localUserId.value)
      continue
    const known = byId.get(participant.user_id)
    byId.set(participant.user_id, {
      id: participant.user_id,
      name: known?.name || participant.user_name || participant.user_id,
      avatar: participant.avatar,
    })
  }
  return [...byId.values()]
})
watch(followablePeers, (peers) => {
  if (followedUser.value && !peers.some((peer) => peer.id === followedUser.value)) {
    followedUser.value = null
  }
})
const SHOWN_PEERS = 3
const shownPeers = computed(() => {
  const peers = followablePeers.value
  const shown = peers.slice(0, SHOWN_PEERS)
  const followed = peers.find((peer) => peer.id === followedUser.value)
  if (followed && !shown.includes(followed)) shown[SHOWN_PEERS - 1] = followed
  return shown
})
const hiddenPeers = computed(() =>
  followablePeers.value.filter((peer) => !shownPeers.value.includes(peer)),
)
const hiddenFollowOptions = computed(() =>
  hiddenPeers.value.map((peer) => ({
    label: peer.name,
    onClick: () => toggleFollow(peer.id),
  })),
)
function followLabel(peer: FollowablePeer) {
  return peer.id === followedUser.value
    ? __('Stop following {0}', [peer.name])
    : __('Follow {0}', [peer.name])
}
function toggleFollow(id: string) {
  followedUser.value = followedUser.value === id ? null : id
}
const isPinned = computed(() =>
  grid
    ? grid.pinnedTiles.value.some((tile) => tile.type === 'content' && tile.id === props.share.name)
    : props.pinned,
)
const moreOptions = computed(() => {
  const options = [
    {
      icon: 'lucide-maximize-2',
      label: __('Fullscreen'),
      onClick: () => void toggleFullscreen(),
    },
    {
      icon: 'lucide-external-link',
      label: __('Open in a new tab'),
      onClick: openInTab,
    },
    {
      icon: 'lucide-pin-off',
      label: __('Unpin document'),
      onClick: togglePin,
    },
  ]
  if (controller?.isSharer.value && props.share.granted) {
    options.unshift(
      props.share.role === 'edit'
        ? {
            icon: 'lucide-eye',
            label: __('Switch to view only'),
            onClick: () => void controller.setRole('view'),
          }
        : {
            icon: 'lucide-pencil',
            label: __('Allow everyone to edit'),
            onClick: () => void controller.setRole('edit'),
          },
    )
  }
  return options
})

useEventListener(document, 'fullscreenchange', () => {
  isFullscreen.value = !!tile.value && document.fullscreenElement === tile.value
})

async function toggleFullscreen() {
  const el = tile.value
  if (!el) return
  try {
    if (document.fullscreenElement === el) {
      await document.exitFullscreen()
    } else {
      await el.requestFullscreen()
    }
  } catch (err) {
    toast.error(err instanceof Error ? err.message : __('Failed to toggle fullscreen'))
  }
}

function present(next: DocumentSession | null, nextSurface: Component | null) {
  const previous = session.value
  session.value = next
  surface.value = nextSurface
  if (previous && previous !== next) void nextTick(() => previous.dispose())
}

function openInTab() {
  window.open(driveNodeRoute(props.share.node, props.share.title).path, '_blank', 'noopener')
}

function togglePin() {
  if (!grid) return
  if (isPinned.value) {
    if (tile.value && document.fullscreenElement === tile.value) {
      void document.exitFullscreen?.().catch(() => {})
    }
    grid.unpinTile('content', props.share.name)
  } else grid.pinTile('content', props.share.name)
}

watch(
  [() => props.share.node, () => props.share.role, () => props.share.token],
  ([node, role, token], previous) => {
    if (token) rememberDriveLink(token, node)
    const rotated = Boolean(token && previous?.[2] && token !== previous[2])
    const refused = failure.value || session.value?.state.value === 'Refused'
    const moved = node !== previous?.[0] || role !== previous?.[1]
    if (moved || rotated || (token && refused)) void openShared()
  },
  { immediate: true },
)

async function openShared() {
  const node = props.share.node
  const request = ++opening
  present(null, null)
  failure.value = ''
  const definition = documentTypes.find(
    (type) => type.focusable && type.contentDoctype === props.share.content_doctype,
  )
  if (!definition) {
    failure.value = __('This document can’t be shown in a call')
    return
  }
  try {
    const opened = await openDocumentSession(node)
    const loaded = await definition.loadSurface().catch((reason: unknown) => {
      opened.dispose()
      throw reason
    })
    if (request !== opening) {
      opened.dispose()
      return
    }
    present(opened, loaded)
  } catch (reason) {
    if (request !== opening) return
    failure.value =
      reason instanceof TransportError && [401, 403, 404, 410].includes(reason.status)
        ? __('Ask {0} for access to see this document', [props.share.sharer_name])
        : __('Could not open this document')
  }
}

onBeforeUnmount(() => {
  if (tile.value && document.fullscreenElement === tile.value) {
    void document.exitFullscreen?.().catch(() => {})
  }
  opening += 1
  present(null, null)
})
</script>
