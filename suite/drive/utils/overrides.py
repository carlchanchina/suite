import frappe
from frappe.permissions import SYSTEM_USER_ROLE, get_doctypes_with_read

from suite.drive.utils import get_principals, principal_list
from frappe.database.query import RawCriterion


def file_permission_criterion(user=None, table=None):
    user = user or frappe.session.user
    roles = frappe.get_roles(user)
    if user == "Administrator" or "Suite Admin" in roles:
        return None

    file = table or frappe.qb.DocType("File")
    file_sql = file.get_sql() if hasattr(file, "get_sql") else str(file)
    criteria = [
        f"`{file_sql}`.`is_private` = 0",
        f"`{file_sql}`.`owner` = {frappe.db.escape(user)}",
        f"`{file_sql}`.`name` IN (SELECT `entity` FROM `tabDrive Permission` WHERE `user` IN ({principal_list(user)}) AND `read` = 1 AND `deny` = 0)",
        f"`{file_sql}`.`name` IN (SELECT `share_name` FROM `tabDocShare` WHERE `share_doctype` = 'File' AND `user` = {frappe.db.escape(user)} AND `read` = 1)",
    ]
    if SYSTEM_USER_ROLE in roles:
        read_doctypes = get_doctypes_with_read(user) or [""]
        criteria.append(
            f"`{file_sql}`.`attached_to_doctype` IN ({', '.join(frappe.db.escape(dt) for dt in read_doctypes)})"
        )
    return RawCriterion("(" + " or ".join(criteria) + ")")


def filter_file(user=None):
    """Replaces the framework's File query conditions (skipped because of the
    `ignore_file_permissions` hook). Conservative: owner, direct Drive grants,
    public files, DocShares, and readable attachments — folder-inherited access
    needs Drive's recursive path traversal, impractical in SQL, so it's left to
    `has_permission`."""
    return file_permission_criterion(user)


def common_filters(func):
    def decorator(user):
        user = user or frappe.session.user
        if user == "Administrator" or "Suite Admin" in frappe.get_roles(user):
            return ""
        return func(user)

    return decorator


@common_filters
def filter_drive_permission(user):
    user = frappe.db.escape(user)
    return f"""(`tabDrive Permission`.`owner` = {user} or `tabDrive Permission`.user = {user})"""


@common_filters
def filter_drive_settings(user):
    return f"(`tabDrive Settings`.`user` = {frappe.db.escape(user)})"


@common_filters
def filter_drive_invitation(user):
    return f"(`tabDrive User Invitation`.`email` = {frappe.db.escape(user)})"


@common_filters
def filter_activity_log(user):
    escaped = frappe.db.escape(user)
    return (
        f"(`tabDrive Entity Activity Log`.`entity` IN ("
        f"SELECT `name` FROM `tabFile` WHERE `owner` = {escaped}"
        f" UNION SELECT `entity` FROM `tabDrive Permission`"
        f" WHERE `user` IN ({principal_list(user)}) AND `read` = 1 AND `deny` = 0))"
    )


@common_filters
def filter_drive_favourite(user):
    return f"""(`tabDrive Favourite`.`user` = {frappe.db.escape(user)})"""


@common_filters
def filter_drive_recent(user):
    return f"""(`tabDrive Entity Log`.`user` = {frappe.db.escape(user)})"""


@common_filters
def filter_drive_notif(user):
    user = frappe.db.escape(user)
    return f"(`tabDrive Notification`.to_user = {user} or `tabDrive Notification`.from_user = {user})"
