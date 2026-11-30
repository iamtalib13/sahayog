import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields


def execute():
    """Add role field to Employee DocType for ZingHR Role attribute."""
    if frappe.db.exists("Custom Field", "Employee-custom_role"):
        frappe.delete_doc("Custom Field", "Employee-custom_role", force=1)

    fields = {
        "Employee": [
            {
                "fieldname": "role",
                "fieldtype": "Data",
                "label": "Role",
                "insert_after": "designation",
                "reqd": 0,
            }
        ]
    }

    create_custom_fields(fields, update=True)
    frappe.db.commit()
