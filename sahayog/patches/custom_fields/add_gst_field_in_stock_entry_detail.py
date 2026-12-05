import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields


def execute():
    fields = {
        "Stock Entry Detail": [
            {
                "fieldname": "custom_gst",
                "label": "GST %",
                "fieldtype": "Percent",
                "insert_after": "basic_rate",
            },
        ],
    }
    create_custom_fields(fields)
