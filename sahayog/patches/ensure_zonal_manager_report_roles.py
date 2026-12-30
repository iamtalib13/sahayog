import frappe

# SS reports that zonal managers (zone-scoped portal users) may open.
# Salary Register is intentionally excluded (HR-only).
ZONAL_REPORTS = [
    "SS Employee Master Report",
    "SS Monthly Attendance Report",
    "SS Leave Balance Report",
    "SS Leave Transaction Report",
    "SS Attendance Regularization and In Out Report",
    "SS Branch-wise Attendance Report",
]


def execute():
    # Report JSON role sync does not reliably pick up these roles on every
    # site, so ensure the DB rows directly (idempotent).
    if not frappe.db.exists("Role", "Zonal Manager"):
        return

    for report in ZONAL_REPORTS:
        if not frappe.db.exists("Report", report):
            continue
        exists = frappe.db.exists(
            "Has Role",
            {"parent": report, "parenttype": "Report", "role": "Zonal Manager"},
        )
        if not exists:
            frappe.get_doc(
                {
                    "doctype": "Has Role",
                    "parent": report,
                    "parenttype": "Report",
                    "parentfield": "roles",
                    "role": "Zonal Manager",
                }
            ).insert(ignore_permissions=True)

    frappe.db.commit()

    # Query reports also require "report" permission on their ref doctypes
    # (Leave Balance -> Leave Allocation, Leave Transaction -> Leave Ledger
    # Entry), otherwise Desk throws "You don't have permission to get a
    # report on: ...".
    for doctype in ("Leave Allocation", "Leave Ledger Entry"):
        perm = frappe.db.get_value(
            "DocPerm",
            {"parent": doctype, "parenttype": "DocType", "role": "Zonal Manager"},
            ["name", "read", "report"],
            as_dict=True,
        )
        if not perm:
            frappe.get_doc(
                {
                    "doctype": "DocPerm",
                    "parent": doctype,
                    "parenttype": "DocType",
                    "parentfield": "permissions",
                    "role": "Zonal Manager",
                    "permlevel": 0,
                    "read": 1,
                    "report": 1,
                }
            ).insert(ignore_permissions=True)
        elif not (perm.read and perm.report):
            frappe.db.set_value(
                "DocPerm", perm.name, {"read": 1, "report": 1}, update_modified=False
            )
        frappe.clear_cache(doctype=doctype)

    frappe.db.commit()
