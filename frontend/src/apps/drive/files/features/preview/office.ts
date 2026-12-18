export type DocsEditor = { destroyEditor(): void }
export type DocsApi = { DocEditor: new (id: string, config: Record<string, unknown>) => DocsEditor }

declare global {
  interface Window {
    DocsAPI?: DocsApi
  }
}
