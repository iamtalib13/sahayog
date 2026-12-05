import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields


def execute():
    fields = {
        "Stock Entry": [
            {
                "fieldname": "custom_target_warehouse_expense_amount",
                "label": "Target Warehouse Expense Amount",
                "fieldtype": "Currency",
                "insert_after": "custom_target_warehouse_expense_gl",
            },
            {
                "fieldname": "custom_source_warehouse_expense_amount",
                "label": "Source Warehouse Expense Amount",
                "fieldtype": "Currency",
                "insert_after": "custom_source_warehouse_expense_gl",
            },
            {
                "fieldname": "custom_input_gst_mh_amount",
                "label": "Input GST MH Amount",
                "fieldtype": "Currency",
                "insert_after": "custom_input_gst_mh_gl",
            },
            {
                "fieldname": "custom_input_gst_state_amount",
                "label": "Input GST State Amount",
                "fieldtype": "Currency",
                "insert_after": "custom_input_gst_state_gl",
            },
        ],
    }
    create_custom_fields(fields)

    # Keep MH GL adjacent after Source Warehouse Expense Amount
    if frappe.db.exists("Custom Field", "Stock Entry-custom_input_gst_mh_gl"):
        frappe.db.set_value(
            "Custom Field",
            "Stock Entry-custom_input_gst_mh_gl",
            "insert_after",
            "custom_source_warehouse_expense_amount",
        )
