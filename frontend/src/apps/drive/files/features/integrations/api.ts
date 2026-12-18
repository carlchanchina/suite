import { api, client } from '@/api'
import type {
  IntegrationsGetOutput,
  IntegrationsUpdateInput,
  OnlyofficeConfigOutput,
  PdfCapabilitiesOutput,
  PdfGetJobOutput,
  PdfStartJobInput,
} from '@/apps/drive/client/generated'

export type IntegrationSettings = IntegrationsGetOutput
export type PdfCapabilities = PdfCapabilitiesOutput
export type PdfJob = PdfGetJobOutput

export function getIntegrationSettings(): Promise<IntegrationSettings> {
  return client.query(api.drive.integrations.getSettings, {})
}

export function saveIntegrationSettings(
  params: IntegrationsUpdateInput,
): Promise<{ saved: boolean }> {
  return client.mutation(api.drive.integrations.updateSettings, params)
}

export function getPdfCapabilities(): Promise<PdfCapabilities> {
  return client.query(api.drive.pdf.capabilities, {})
}

export function testStirlingConnection(): Promise<{ version: string; status: string }> {
  return client.mutation(api.drive.integrations.testStirling, {})
}

export function startPdfJob(params: PdfStartJobInput): Promise<{ name: string; status: string }> {
  return client.mutation(api.drive.pdf.startJob, params)
}

export function getPdfJob(jobName: string): Promise<PdfJob> {
  return client.query(api.drive.pdf.getJob, { job_name: jobName })
}

export function getOnlyOfficeConfig(
  entityName: string,
  editorType: 'desktop' | 'mobile',
): Promise<OnlyofficeConfigOutput> {
  return client.query(api.drive.onlyoffice.getConfig, {
    entity_name: entityName,
    editor_type: editorType,
  })
}
