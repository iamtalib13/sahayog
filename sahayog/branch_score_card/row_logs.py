import frappe
from frappe.utils import now_datetime

_META_FIELDS = {
    "name",
    "owner",
    "creation",
    "modified",
    "modified_by",
    "parent",
    "parentfield",
    "parenttype",
    "idx",
    "doctype",
    "docstatus",
    "logs",
}


def format_row_log(action):
    """Build a standardized row-level audit log string with user and timestamp."""
    user = frappe.session.user or "System"
    ts = now_datetime().strftime("%d-%m-%Y %H:%M:%S")
    return f"{action} by {user} at {ts}"


def _row_changed(old_row, new_row):
    """Return True if any non-metadata field value differs between old_row and new_row."""
    for df in new_row.meta.fields:
        fname = df.fieldname
        if fname in _META_FIELDS:
            continue
        old_val = old_row.get(fname)
        new_val = new_row.get(fname)
        if str(old_val or "") != str(new_val or ""):
            return True
    return False


def stamp_manual_row_logs(doc, table_fields):
    """Stamp row-level logs for manual UI additions/edits unless triggered by Excel upload."""
    if doc.flags.get("from_excel_upload"):
        return

    old_doc = doc.get_doc_before_save() if not doc.is_new() else None

    for fieldname in table_fields:
        old_map = {r.name: r for r in (old_doc.get(fieldname) or [])} if old_doc else {}
        for row in doc.get(fieldname) or []:
            old_row = old_map.get(row.name)
            if not old_row:
                if not row.get("logs"):
                    row.logs = format_row_log("Added manually")
            elif not row.get("logs"):
                row.logs = format_row_log("Added manually")
            elif _row_changed(old_row, row):
                row.logs = format_row_log("Updated manually")
