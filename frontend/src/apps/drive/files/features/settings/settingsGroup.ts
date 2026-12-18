import { effectScope, shallowRef } from 'vue'

import { api, useQuery } from '@/api'
import { useSession } from '@/platform/session'
import { translate as __ } from '@/platform/translation'

import { locationLabel } from '../../internal/locations'

const webdavAnswer = shallowRef<ReturnType<typeof askWebdav>>()
const askWebdav = () => effectScope(true).run(() => useQuery(api.drive.webdav.get, {}))!

export const driveSettings = {
  label: () => __('Drive'),
  area: 'files',
  tabs: [
    {
      id: 'drive.external-access',
      label: () => __('External access'),
      icon: 'lucide-hard-drive',
      description: () =>
        __('Open your Drive files in Finder, Windows Explorer and other file apps.'),
      keywords: () => __('WebDAV, API key'),
      condition: () => Object.keys(webdavAnswer.value?.data ?? {}).length > 0,
      body: () => import('./ExternalAccessSettings.vue'),
      sections: [
        {
          id: 'connect',
          label: () => __('Connect file apps'),
          description: () =>
            __('Uses WebDAV. Shows My files, not {0}.', [locationLabel('organization')]),
        },
      ],
    },
    {
      id: 'drive.integrations',
      label: () => __('Integrations'),
      icon: 'lucide-plug',
      description: () => __('Office editing and PDF tools for Drive files.'),
      keywords: () => __('ONLYOFFICE, Stirling-PDF, Office, PDF'),
      condition: () => !!useSession().capabilities.value.suiteAdmin,
      body: () => import('./IntegrationSettings.vue'),
      sections: [
        {
          id: 'integrations',
          label: () => __('Integrations'),
          description: () => __('Office editing and PDF tools for Drive files.'),
        },
      ],
    },
  ],
  refresh: async () => {
    if (webdavAnswer.value) await webdavAnswer.value.refetch()
    else webdavAnswer.value = askWebdav()
  },
} as const
