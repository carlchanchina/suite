<template>
  <div class="space-y-4 border-t border-outline-gray-2 pt-4 mt-4">
    <h3 class="font-semibold text-md">Stirling-PDF</h3>
    <p v-if="overridden" class="text-ink-gray-6 text-base">{{ __('Site configuration overrides these PDF tools settings.') }}</p>
    <FormControl v-model="enabled" type="checkbox" :label="__('Enable Stirling-PDF')" />
    <FormControl v-model="serverURL" :label="__('Stirling-PDF Server URL')" placeholder="https://pdf.example.com" />
    <FormControl v-model="apiKey" type="password" :label="__('Stirling-PDF API Key')"
      :description="keyConfigured ? __('A key is configured. Leave empty to keep it.') : __('The key is only sent to your Suite server.')" />
    <div class="flex gap-2">
      <Button :label="__('Save PDF settings')" :loading="save.loading" @click="saveConfig" />
      <Button :label="__('Test connection')" :loading="test.loading" @click="testConnection" />
    </div>
    <p v-if="message" role="status" class="text-base text-ink-gray-7">{{ message }}</p>
  </div>
</template>
<script setup>
import { ref, onMounted } from 'vue'
import { FormControl, Button, createResource } from 'frappe-ui'
import { pdfToolsConfig } from '@/apps/drive/resources/permissions'
import { translate as __ } from '@/boot/translation'
const enabled = ref(false), serverURL = ref(''), apiKey = ref(''), keyConfigured = ref(false), overridden = ref(false), message = ref('')
const read = createResource({ url: 'suite.drive.api.stirling_pdf.get_settings', method: 'GET' })
const save = createResource({ url: 'suite.drive.api.stirling_pdf.save_settings', method: 'POST' })
const test = createResource({ url: 'suite.drive.api.stirling_pdf.test_connection', method: 'POST' })
async function load() {
  const config = await read.fetch()
  enabled.value = config.enabled
  serverURL.value = config.server_url
  keyConfigured.value = config.key_configured
  overridden.value = config.overridden
}
onMounted(async () => { try { await load() } catch { message.value = __('Could not load PDF tools settings') } })
async function saveConfig() {
  try {
    await save.submit({ enabled: enabled.value, server_url: serverURL.value.trim(), api_key: apiKey.value })
    apiKey.value = ''
    await load()
    await pdfToolsConfig.fetch()
    message.value = __('PDF tools settings saved')
  } catch { message.value = __('Could not save PDF tools settings') }
}
async function testConnection() {
  try {
    const result = await test.submit()
    message.value = __('Connection successful: {0}', [result.version])
  } catch { message.value = __('Connection failed. Check the server URL, API Key and network.') }
}
</script>
