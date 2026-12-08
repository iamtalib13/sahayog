import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields


def execute():
    fields = {
        "Stock Entry": [
            {
                "fieldname": "custom_input_gst_mh_gl",
                "label": "Input GST MH GL",
                "fieldtype": "Link",
                "options": "Account",
                "insert_after": "custom_source_warehouse_expense_gl",
            },
            {
                "fieldname": "custom_input_gst_state_gl",
                "label": "Input GST State GL",
                "fieldtype": "Link",
                "options": "Account",
                "insert_after": "custom_input_gst_mh_gl",
            },
        ],
    }
    create_custom_fields(fields)
