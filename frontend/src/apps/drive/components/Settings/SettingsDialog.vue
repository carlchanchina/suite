<template>
  <SuiteSettingsDialog v-model:open="open" v-model:tab="activeTab" :groups="groups" />
</template>

<script setup lang="ts">
import { translate as __ } from '@/boot/translation'
import { computed, markRaw, ref, watch } from 'vue'
import {
  ChartBar,
  CloudCog,
  HardDrive,
  RefreshCw,
} from 'lucide-vue-next'

import BackendSettings from '@/apps/drive/components/Settings/BackendSettings.vue'
import OfficeConversionSettings from '@/apps/drive/components/Settings/OfficeConversionSettings.vue'
import StorageSettings from '@/apps/drive/components/Settings/StorageSettings.vue'
import WebDAVSettings from '@/apps/drive/components/Settings/WebDAVSettings.vue'
import { isAdmin, webdavConfig } from '@/apps/drive/resources/permissions'
import type { SettingsGroup } from '@/components/settings/types'
import SuiteSettingsDialog from '@/shell/settings/SuiteSettingsDialog.vue'

const props = defineProps<{
  suggestedTab?: string | number
}>()

const open = defineModel<boolean>('open', { default: false })
const activeTab = ref('profile')

if (!isAdmin.data) isAdmin.fetch()
if (!webdavConfig.data) webdavConfig.fetch()

const groups = computed<SettingsGroup[]>(() => [
  {
    id: 'drive',
    label: __('Drive'),
    items: [
      {
        label: __('Statistics'),
        value: 'statistics',
        icon: ChartBar,
        component: markRaw(StorageSettings),
      },
      {
        label: __('External Access'),
        value: 'webdav',
        icon: HardDrive,
        component: markRaw(WebDAVSettings),
        condition: () => Boolean(webdavConfig.data && Object.keys(webdavConfig.data).length),
      },
      {
        // User-level preference: must stay visible to every Drive user, not
        // only to administrators (the Storage tab is admin-gated).
        label: __('Office Conversion'),
        value: 'conversion',
        icon: RefreshCw,
        component: markRaw(OfficeConversionSettings),
      },
    ],
  },
  {
    id: 'drive-administration',
    label: __('Administration'),
    condition: () => Boolean(isAdmin.data?.is_admin),
    items: [
      {
        label: __('Storage'),
        value: 'storage',
        icon: CloudCog,
        component: markRaw(BackendSettings),
      },
    ],
  },
])

const legacyTabs = ['profile', 'statistics', 'webdav', 'storage', 'conversion']

watch(
  () => props.suggestedTab,
  (suggestion) => {
    if (typeof suggestion === 'number') activeTab.value = legacyTabs[suggestion] ?? 'profile'
    else if (suggestion) activeTab.value = suggestion
  },
  { immediate: true },
)
</script>
