"""Host adapter for self-contained Drive extensions (ONLYOFFICE / Stirling-PDF).

Everything in ``suite/drive/extensions`` talks to Drive through this module.
The extension packages keep no direct imports from Drive's API layer except here,
so they can be lifted into a private L3 app by replacing this adapter.
"""

from suite.drive.api.permissions import user_has_permission
from suite.drive.api.product import is_drive_site_admin
from suite.drive.api.storage import acquire_owner_storage_lock, validate_quota
from suite.drive.utils import (
    apply_file_size_delta,
    create_drive_file,
    get_new_file_name,
    get_user_folder,
)
from suite.drive.utils.files import FileManager, get_s3_key, get_s3_url


def overwrite_file(entity_name, scratch, *, actor, expected_modified, source):
    """Lazy proxy so tests and runtime can patch Drive's WebDAV entry point."""
    from suite.drive.webdav.put import overwrite_file as implement

    return implement(
        entity_name,
        scratch,
        actor=actor,
        expected_modified=expected_modified,
        source=source,
    )


__all__ = [
    "FileManager",
    "acquire_owner_storage_lock",
    "apply_file_size_delta",
    "create_drive_file",
    "get_new_file_name",
    "get_s3_key",
    "get_s3_url",
    "get_user_folder",
    "is_drive_site_admin",
    "overwrite_file",
    "user_has_permission",
    "validate_quota",
]