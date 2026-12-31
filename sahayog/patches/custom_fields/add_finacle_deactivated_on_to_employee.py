from frappe.custom.doctype.custom_field.custom_field import create_custom_fields


def execute():
	"""Add custom_finacle_deactivated_on field to Employee."""
	custom_fields = {
		"Employee": [
			{
				"fieldname": "custom_finacle_deactivated_on",
				"fieldtype": "Datetime",
				"insert_after": "custom_finacle_synced",
				"label": "Finacle Deactivated On",
			}
		]
	}
	create_custom_fields(custom_fields, update=True)
