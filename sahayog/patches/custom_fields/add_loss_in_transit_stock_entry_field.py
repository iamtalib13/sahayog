import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields


def execute():
    fields = {
        "Stock Entry": [
            {
                "fieldname": "custom_loss_in_transit_stock_entry",
                "label": "Loss in Transit Stock Entry",
                "fieldtype": "Link",
                "options": "Stock Entry",
                "insert_after": "posting_time",
            },
        ],
    }
    create_custom_fields(fields)
