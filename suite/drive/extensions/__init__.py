"""Self-contained Drive extensions prepared for optional L3 extraction.

- ``office``: ONLYOFFICE sessions, Office upload conversion audit
- ``pdf``: Stirling-PDF HTTP contract, PDF jobs, manual edit and page workspace

Public Frappe endpoints stay under ``suite.drive.api.*`` as thin re-export
facades so existing frontend URLs, hooks and site data keep working.
"""