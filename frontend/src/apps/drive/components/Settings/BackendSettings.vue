<template>
  <AppSettingsHeader :title="__('Storage')">
    <template #actions>
      <Button :label="__('Sync')" @click="confirmSync" />
    </template>
  </AppSettingsHeader>
  <AppSettingsBody>
    <div v-if="getDiskSettings.loading" class="flex flex-col gap-4">
      <div v-for="i in 4" :key="i" class="flex flex-col gap-1.5">
        <Skeleton class="h-3 rounded-4 w-24" />
        <Skeleton class="h-7 rounded-4 w-full" />
      </div>
    </div>
    <div v-else class="flex flex-col gap-4">
      <FormControl
        v-model="generalSettings.root_folder"
        :label="__('Root Folder Name')"
        placeholder="/"
        description="Where to store Drive files, defaults to the root folder."
      />
      <FormControl
        v-model="generalSettings.backend_type"
        type="select"
        :label="__('Backend Type')"
        :options="[
          { label: __('Disk'), value: 'disk' },
          { label: 'S3', value: 's3' },
        ]"
        description="Whether to store on disk or on an S3 bucket."
      />
      <div v-if="generalSettings.backend_type === 's3'" class="flex flex-col gap-4 mt-2">
        <h3 class="font-semibold text-md">{{ __("S3 Settings") }}</h3>
        <FormControl
          v-model="s3Settings.aws_key"
          :label="__('AWS Key')"
          required
          :placeholder="__('Enter AWS Key')"
        />
        <FormControl
          v-model="s3Settings.aws_secret"
          :label="__('AWS Secret')"
          required
          :placeholder="__('Enter AWS Secret')"
          description="This isn't shown after you submit it."
          type="password"
        />
        <FormControl
          v-model="s3Settings.bucket"
          required
          :label="__('S3 Bucket')"
          placeholder="bucket.example"
        />
        <FormControl
          v-model="s3Settings.endpoint_url"
          :label="__('Endpoint URL')"
          :placeholder="__('Enter Endpoint URL')"
          description="Optional, only if using a custom endpoint."
        />
        <FormControl
          v-model="s3Settings.signature_version"
          :label="__('Signature Version')"
          placeholder="s3v4"
          description="Optional. Some providers only support 's3'."
        />
      </div>
      <StirlingPDFSettings />
      <h3 class="font-semibold text-md mt-4">{{ __("ONLYOFFICE") }}</h3>
      <FormControl
        v-model="onlyofficeSettings.onlyoffice_server_url"
        :label="__('Document Server URL')"
        placeholder="http://192.168.10.120:8084"
        description="Open and edit Office documents in ONLYOFFICE instead of the Microsoft preview. Leave empty to keep the default."
      />
      <FormControl
        v-model="onlyofficeSettings.onlyoffice_jwt_secret"
        :label="__('JWT Secret')"
        type="password"
        :placeholder="__('Enter JWT Secret')"
        description="The JWT_SECRET shared with the Document Server. Not shown after saving; leave empty to keep the current value."
      />
      <Button
        :label="__('Update')"
        variant="solid"
        :disabled="!edited"
        :loading="updateSettings.isLoading || saveOfficeSettings.isLoading"
        class="mt-4"
        @click="submitSettings"
      />
    </div>
  </AppSettingsBody>
</template>

<script setup>
import { translate as __ } from '@/boot/translation'
import { ref, reactive, watch, markRaw, onMounted } from 'vue'
import {
  FormControl,
  Button,
  createResource,
  Skeleton,
} from 'frappe-ui'
import AppSettingsHeader from '@/components/settings/AppSettingsHeader.vue'
import AppSettingsBody from '@/components/settings/AppSettingsBody.vue'
import { toast } from '@/apps/drive/utils/toasts'
import { createDialog } from '@/apps/drive/utils/dialogs'
import { getDiskSettings } from '@/apps/drive/resources/permissions'
import StirlingPDFSettings from './StirlingPDFSettings.vue'
import SyncBreakdown from '@/apps/drive/components/SyncBreakdown.vue'

const edited = ref(false)
const loaded = ref(false)

const generalSettings = reactive({
  root_folder: '',
  backend_type: 'disk',
})
const s3Settings = reactive({
  aws_key: '',
  aws_secret: '',
  bucket: '',
  endpoint_url: '',
  signature_version: '',
})
const onlyofficeSettings = reactive({
  onlyoffice_server_url: '',
  onlyoffice_jwt_secret: '',
})

watch(
  [generalSettings, s3Settings, onlyofficeSettings],
  () => {
    if (loaded.value) edited.value = true
  },
  {
    deep: true,
  }
)

function confirmSync() {
  createDialog({
    title: __('Sync files from S3'),
    component: markRaw(SyncBreakdown),
  })
}

const officeSettings = createResource({
  url: 'suite.drive.api.integration_settings.get_settings',
  method: 'GET',
})

const saveOfficeSettings = createResource({
  url: 'suite.drive.api.integration_settings.save_settings',
  method: 'POST',
})

onMounted(async () => {
  const [disk, office] = await Promise.all([
    getDiskSettings.fetch(),
    officeSettings.fetch(),
  ])
  delete disk.aws_secret
  for (const [key, value] of Object.entries(disk)) {
    if (key in generalSettings) generalSettings[key] = value
    if (key in s3Settings) s3Settings[key] = value
  }
  generalSettings.backend_type = disk.enabled ? 's3' : 'disk'
  onlyofficeSettings.onlyoffice_server_url = office.onlyoffice_server_url || ''
  loaded.value = true
  edited.value = false
})

const updateSettings = createResource({
  url: 'suite.drive.api.product.disk_settings',
  method: 'PUT',
  makeParams: () => ({ ...generalSettings, ...s3Settings }),
})

async function submitSettings() {
  await updateSettings.submit()
  await saveOfficeSettings.submit({
    onlyoffice_server_url: onlyofficeSettings.onlyoffice_server_url,
    onlyoffice_jwt_secret: onlyofficeSettings.onlyoffice_jwt_secret,
  })
  onlyofficeSettings.onlyoffice_jwt_secret = ''
  edited.value = false
  toast.success(__('Settings updated successfully'))
}
</script>