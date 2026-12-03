import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields


def execute():
    fields = {
        "Stock Entry": [
            {
                "fieldname": "custom_target_warehouse_expense_gl",
                "label": "Target Warehouse Expense GL",
                "fieldtype": "Link",
                "options": "Account",
                "insert_after": "section_break_19",
            },
            {
                "fieldname": "custom_source_warehouse_expense_gl",
                "label": "Source Warehouse Expense GL",
                "fieldtype": "Link",
                "options": "Account",
                "insert_after": "column_break_22",
            },
        ],
    }
    create_custom_fields(fields)
