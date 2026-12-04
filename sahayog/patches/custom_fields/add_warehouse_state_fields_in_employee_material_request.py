import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields


def execute():
    fields = {
        "Employee Material Request": [
            {
                "fieldname": "custom_source_warehouse_state",
                "label": "Source Warehouse State",
                "fieldtype": "Data",
                "insert_after": "source_warehouse",
                "read_only": 1,
            },
            {
                "fieldname": "custom_target_warehouse_state",
                "label": "Target Warehouse State",
                "fieldtype": "Data",
                "insert_after": "target_warehouse",
                "read_only": 1,
            },
        ],
    }
    create_custom_fields(fields)
