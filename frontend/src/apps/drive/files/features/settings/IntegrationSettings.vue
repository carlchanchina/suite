<template>
  <SettingsPage
    :title="__('Integrations')"
    :description="__('Office editing and PDF tools for Drive files.')"
  >
    <div class="flex flex-col gap-10">
      <SettingsSection :title="__('ONLYOFFICE')">
        <div class="flex flex-col gap-4">
          <FormControl
            v-model="onlyofficeServerUrl"
            :label="__('Document Server URL')"
            :placeholder="onlyofficePlaceholder"
            :description="
              __(
                'Open and edit Office documents in ONLYOFFICE. Leave empty to keep the default preview.',
              )
            "
          />
          <FormControl
            v-model="onlyofficeJwtSecret"
            type="password"
            :label="__('JWT Secret')"
            :description="
              jwtConfigured
                ? __('A secret is configured. Leave empty to keep it.')
                : __('The JWT_SECRET shared with the Document Server.')
            "
          />
        </div>
      </SettingsSection>

      <SettingsSection :title="__('Stirling-PDF')">
        <div class="flex flex-col gap-4">
          <FormControl
            v-model="stirlingEnabled"
            type="checkbox"
            :label="__('Enable Stirling-PDF')"
          />
          <FormControl
            v-model="stirlingServerUrl"
            :label="__('Stirling-PDF Server URL')"
            :placeholder="stirlingPlaceholder"
          />
          <FormControl
            v-model="stirlingApiKey"
            type="password"
            :label="__('Stirling-PDF API Key')"
            :description="
              stirlingKeyConfigured
                ? __('A key is configured. Leave empty to keep it.')
                : __('The key is only sent to your Suite server.')
            "
          />
          <div class="flex gap-2">
            <Button
              variant="solid"
              :label="__('Save settings')"
              :loading="saving"
              @click="saveSettings"
            />
            <Button :label="__('Test connection')" :loading="testing" @click="testConnection" />
          </div>
        </div>
      </SettingsSection>

      <p v-if="message" role="status" class="text-base text-ink-gray-7">{{ message }}</p>
    </div>
  </SettingsPage>
</template>

<script setup lang="ts">
import { Button, FormControl } from 'frappe-ui'
import { onMounted, ref } from 'vue'

import SettingsPage from '@/platform/settings/SettingsPage.vue'
import SettingsSection from '@/platform/settings/SettingsSection.vue'
import { translate as __ } from '@/platform/translation'

import {
  getIntegrationSettings,
  saveIntegrationSettings,
  testStirlingConnection,
} from '../integrations/api'

const onlyofficeServerUrl = ref('')
const onlyofficeJwtSecret = ref('')
const jwtConfigured = ref(false)
const stirlingEnabled = ref(false)
const stirlingServerUrl = ref('')
const stirlingApiKey = ref('')
const stirlingKeyConfigured = ref(false)
const saving = ref(false)
const testing = ref(false)
const message = ref('')
const onlyofficePlaceholder = 'http://192.168.10.120:8084'
const stirlingPlaceholder = 'https://pdf.example.com'

async function loadSettings() {
  try {
    const settings = await getIntegrationSettings()
    onlyofficeServerUrl.value = settings.onlyoffice_server_url || ''
    jwtConfigured.value = Boolean(settings.onlyoffice_jwt_secret)
    stirlingEnabled.value = Boolean(settings.stirling_pdf_enabled)
    stirlingServerUrl.value = settings.stirling_pdf_server_url || ''
    stirlingKeyConfigured.value = Boolean(settings.stirling_pdf_api_key)
  } catch {
    message.value = __('Could not load integration settings')
  }
}

onMounted(() => void loadSettings())

async function saveSettings() {
  saving.value = true
  message.value = ''
  try {
    await saveIntegrationSettings({
      onlyoffice_server_url: onlyofficeServerUrl.value.trim(),
      onlyoffice_jwt_secret: onlyofficeJwtSecret.value,
      stirling_pdf_enabled: stirlingEnabled.value,
      stirling_pdf_server_url: stirlingServerUrl.value.trim(),
      stirling_pdf_api_key: stirlingApiKey.value,
    })
    onlyofficeJwtSecret.value = ''
    stirlingApiKey.value = ''
    await loadSettings()
    message.value = __('Settings updated successfully')
  } catch (error) {
    message.value =
      error instanceof Error ? error.message : __('Could not save integration settings')
  } finally {
    saving.value = false
  }
}

async function testConnection() {
  testing.value = true
  message.value = ''
  try {
    const result = await testStirlingConnection()
    message.value = __('Connection successful: {0}', [result.version])
  } catch {
    message.value = __('Connection failed. Check the server URL, API Key and network.')
  } finally {
    testing.value = false
  }
}
</script>
