import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields


def execute():
    fields = {
        "Purchase Receipt": [
            {
                "fieldname": "custom_stationery_accounting_section",
                "label": "Stationery Accounting",
                "fieldtype": "Section Break",
                "insert_after": "rounded_total",
            },
            {
                "fieldname": "custom_stationery_stock_gl",
                "label": "Stationery Stock GL",
                "fieldtype": "Link",
                "options": "Account",
                "insert_after": "custom_stationery_accounting_section",
            },
            {
                "fieldname": "custom_stationery_stock_amount",
                "label": "Stationery Stock Amount",
                "fieldtype": "Currency",
                "insert_after": "custom_stationery_stock_gl",
            },
            {
                "fieldname": "custom_stationery_accounting_cb1",
                "label": "",
                "fieldtype": "Column Break",
                "insert_after": "custom_stationery_stock_amount",
            },
            {
                "fieldname": "custom_input_gst_mh_gl",
                "label": "Input GST MH GL",
                "fieldtype": "Link",
                "options": "Account",
                "insert_after": "custom_stationery_accounting_cb1",
            },
            {
                "fieldname": "custom_input_gst_amount",
                "label": "Input GST Amount",
                "fieldtype": "Currency",
                "insert_after": "custom_input_gst_mh_gl",
            },
            {
                "fieldname": "custom_stationery_accounting_cb2",
                "label": "",
                "fieldtype": "Column Break",
                "insert_after": "custom_input_gst_amount",
            },
            {
                "fieldname": "custom_vendor_control_gl",
                "label": "Vendor Control GL",
                "fieldtype": "Link",
                "options": "Account",
                "insert_after": "custom_stationery_accounting_cb2",
            },
            {
                "fieldname": "custom_vendor_control_amount",
                "label": "Vendor Control Amount",
                "fieldtype": "Currency",
                "insert_after": "custom_vendor_control_gl",
            },
        ],
        "Purchase Receipt Item": [
            {
                "fieldname": "custom_gst",
                "label": "GST %",
                "fieldtype": "Percent",
                "insert_after": "rate",
            },
            {
                "fieldname": "custom_calculated_amount",
                "label": "Amount (Incl. GST)",
                "fieldtype": "Currency",
                "insert_after": "custom_gst",
            },
        ],
    }
    create_custom_fields(fields)
    frappe.db.commit()
    frappe.clear_cache()
