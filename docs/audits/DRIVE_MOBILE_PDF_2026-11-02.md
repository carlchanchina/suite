# Drive mobile editor and PDF verification — 2026-11-02

## Code changes (not deployed)

- Office preview requests `editor_type=mobile` on narrow screens, Android, iPhone/iPod/iPad, and touch-enabled Macintosh user agents used by iPadOS. Landscape phones keep mobile mode. Other desktops request desktop mode.
- The server validates the requested type and signs it into the editor JWT. Permission checks and desktop defaults remain intact.
- PDF workers receive `pdf_job_name`, avoiding Frappe enqueue's reserved `job_name` argument.

## Verification

- Office frontend: 9 tests passed, including iPhone portrait, Android landscape, iPad desktop user agent, desktop, readiness, disposal, and fallback behavior.
- Office backend: 32 isolated unit tests passed, including the signed mobile type and invalid types.
- PDF backend: 37 isolated unit tests passed. The new regression binds arguments against the real Frappe enqueue signature and then the worker signature; it failed before the fix with a missing worker argument.
- Frontend tests ran in a temporary server directory with existing dependencies and a temporary filesystem allowlist. Backend unit tests ran in an isolated Python process with Frappe initialized, without a database connection. These are not full bench integration tests.
- Code review found no actionable issues. `git diff --check` passed. No production code was changed.

## Production PDF smoke test

Saved Stirling-PDF configuration is enabled, has a key, and has no site configuration override. The authenticated connection check returned version 3.2.2, status UP. No secrets were printed or changed.

Independent synthetic engine inputs verified:

- Compression: a two-page PDF remained two pages with its expected text.
- Splitting: two single-page outputs with expected text.
- OCR: an image-only page returned searchable expected text.
- Word conversion: a valid DOCX archive containing Word document content.

A normal user then uploaded an image-only synthetic PDF through Drive's upload entry point and submitted OCR through `start_job`:

- Source: `966f05f6a9`, `PDF-OCR-验收-20261102.pdf`.
- Drive job: `7gg9ckh1vv`.
- RQ failed before entering the PDF worker: `TypeError: execute_job() missing 1 required positional argument: 'job_name'`. The Drive job remained Queued while the RQ failed registry recorded the exception. This is the observed cause of the stuck workflow, independently of engine connectivity.
- The same test job was explicitly processed through the existing worker entry point, with the normal user's permissions. This verified processing and storage separately from queue dispatch.
- Result: `bc4dbda9c3`, `PDF-OCR-验收结果-20261102.pdf`; job Completed. Independently reopening the stored output verified one page and the phrase `Drive PDF acceptance test`.

Synthetic source and result remain available in Drive. No pre-existing business files were modified. The successful explicit execution does not establish that automatic queue dispatch is repaired in production: the parameter fix still needs release.

## Remaining limits

The mobile change still needs release and testing on a real phone. It does not make a Tailnet-only Office service reachable from an unrelated network or grant browser local-network permission. Mobile editing availability also depends on the deployed ONLYOFFICE edition/license.

## PDF context menu follow-up

The production right-click menu reproduced the reported blank-looking PDF entry; clicking its submenu trigger dismissed the whole menu. The pinned Button API treats `icon` as icon-only, hiding the trigger label. PDF processing now uses a normal, translated `Process PDF` action and opens the existing dialog directly. All five operations remain available inside that dialog; merge remains a separate multi-file action.

Eight focused UI tests passed after the new visible-entry regression first failed. An isolated browser preview with the actual Frappe UI components verified the visible Chinese label, one-click dialog opening, all five options, and selecting OCR without dismissing the dialog. Code review found no actionable issues. These UI changes also remain undeployed.
