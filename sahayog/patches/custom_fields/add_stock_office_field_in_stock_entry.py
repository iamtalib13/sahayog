import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields


def execute():
	create_custom_fields(
		{
			"Stock Entry": [
				{
					"fieldname": "custom_stock_office",
					"label": "Stock Office",
					"fieldtype": "Select",
					"options": "\nMultistate-1138\nJLL-9901\nCHANDIGARH ZO-9009\nBHOPAL ZO-9010\nSHRINAGAR RO-9011\nHUBLI RO-9013",
					"insert_after": "custom_loss_in_transit_stock_entry",
				},
			],
		}
	)
