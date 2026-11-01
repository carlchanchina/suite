# Drive Stirling-PDF V1 implementation plan

Goal: add the six requested PDF tools through a server-only adapter, preserving Drive storage and permissions. User's V1 request is the scope and acceptance specification; no production deployment.

1. Inspect deployed 3.2.2 health, OpenAPI, authentication and Suite network. Record only non-secret configuration.
2. Implement server-only configuration (Single Password field plus site overrides), bounded HTTP client, operation whitelist and validated binary/ZIP outputs. Verify error, timeout, redirection, invalid PDF and async polling behavior with independent tests.
3. Add a private durable Drive PDF Job record. Submit to Frappe long queue; recheck source read rights before every engine request and target upload/write before output. Persist new File IDs and source IDs, operation, actor and timestamps. Never persist engine temporary URLs or credentials.
4. Read all sources through FileManager and publish outputs through existing Drive upload logic with quota, upload validators and rollback cleanup. Test disk/S3, revocation and original SHA preservation.
5. Add configuration and connection test UI; PDF context submenu and multi-select merge dialog (ordering/output name). Use existing gettext and Chinese terminology. Add UI behavior tests.
6. Exercise all six operations using fictitious PDFs against deployed engine, including actual asynchronous protocol; run isolated frontend build and relevant Python/frontend suites. Record unavailable engine capabilities honestly.
7. Review scoped code, fix findings, commit only V1 files, push feature branch to personal origin and create PR against personal main. Do not merge or deploy production. Preserve unrelated Office audit file.
