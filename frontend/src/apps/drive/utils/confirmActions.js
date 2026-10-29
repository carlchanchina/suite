import { translate as __ } from '@/boot/translation'
import { dialog, call, toast } from 'frappe-ui'
import { useTimeAgo } from '@vueuse/core'
import { getTrash, toggleFav, clearRecent, clearTrash } from '@/apps/drive/resources/files.js'
import { sortEntities } from '@/apps/drive/utils/files.js'

function itemString(entities) {
  return entities.length === 1 ? __('an item') : __('{0} items', [entities.length])
}

function entityLabel(entities) {
  return entities.length > 1 ? __('These items') : `"${entities[0].file_name}"`
}

function entityNames(entities) {
  return JSON.stringify(entities.map((entity) => entity.name))
}

export function confirmRestore(entities, { onSuccess } = {}) {
  const label = itemString(entities)
  dialog.confirm({
    title: __('Restore {0}', [label]),
    message: __('{0} will be restored to {1}.', [entityLabel(entities),
      entities.length === 1 ? __('its original location') : __('their original locations')
    ]),
    confirmLabel: __('Restore'),
    onConfirm: async () => {
      await call('suite.drive.api.files.remove_or_restore', {
        entity_names: entityNames(entities),
      })
      const names = entities.map((entity) => entity.name)
      getTrash.setData((d) => (d ?? []).filter((k) => !names.includes(k.name)))
      toast.success(__('Restored {0}.', [label]))
      onSuccess?.()
    },
  })
}

export function confirmRemove(entities, { onSuccess } = {}) {
  const label = itemString(entities)
  dialog.confirm({
    title: __('Move {0} to Trash', [label]),
    message: __('{0} will be moved to Trash. Items in trash are deleted forever after 30 days.', [entityLabel(entities)]),
    confirmLabel: __('Move to Trash'),
    theme: 'red',
    onConfirm: async () => {
      await call('suite.drive.api.files.remove_or_restore', {
        entity_names: entityNames(entities),
      })
      // Only patch the trash cache if it was ever fetched — `data` is null
      // until the user opens Trash, and spreading that throws.
      if (getTrash.data)
        getTrash.setData(
          sortEntities([
            ...getTrash.data,
            ...entities.map((entity) => {
              entity.modified = Date()
              entity.relativeModified = useTimeAgo(entity.modified)
              return entity
            }),
          ]),
        )
      toast.success(__('Moved {0} to Trash.', [label]))
      onSuccess?.()
    },
  })
}

export function confirmDeleteForever(entities, { onSuccess } = {}) {
  const label = itemString(entities)
  dialog.danger({
    title: __('Delete {0}', [label]),
    message: __('{0} will be deleted — you can no longer access it. This is an irreversible action.', [entityLabel(entities)]),
    confirmLabel: __('Delete forever'),
    onConfirm: async () => {
      await call('suite.drive.api.files.delete_entities', {
        entity_names: entityNames(entities),
      })
      toast.success(__('Deleted {0}.', [label]))
      onSuccess?.()
    },
  })
}

export function confirmClearRecents() {
  dialog.confirm({
    title: __('Are you sure?'),
    message: __('All your recently viewed files will be cleared.'),
    confirmLabel: __('Clear'),
    onConfirm: async () => {
      await clearRecent.submit()
    },
  })
}

export function confirmClearFavourites() {
  dialog.confirm({
    title: __('Are you sure?'),
    message: __('All your favourite items will be cleared.'),
    confirmLabel: __('Clear'),
    onConfirm: async () => {
      await toggleFav.submit()
    },
  })
}

export function confirmClearTrash() {
  dialog.danger({
    title: __('Clear your Trash'),
    message: __('All items in your Trash will be deleted forever. This is an irreversible process.'),
    confirmLabel: __('Delete'),
    onConfirm: async () => {
      await clearTrash.submit()
    },
  })
}
