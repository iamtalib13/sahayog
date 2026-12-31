import frappe


def execute():
    # Enable Version history for regularization and leave documents so the
    # SS Audit Trail Report can track who changed what and when.
    for doctype in ("Attendance Correction", "Leave Application"):
        existing = frappe.db.exists(
            "Property Setter",
            {
                "doctype_or_field": "DocType",
                "doc_type": doctype,
                "property": "track_changes",
            },
        )
        if not existing:
            frappe.get_doc(
                {
                    "doctype": "Property Setter",
                    "doctype_or_field": "DocType",
                    "doc_type": doctype,
                    "property": "track_changes",
                    "property_type": "Check",
                    "value": "1",
                }
            ).insert(ignore_permissions=True)
        frappe.clear_cache(doctype=doctype)

    frappe.db.commit()
