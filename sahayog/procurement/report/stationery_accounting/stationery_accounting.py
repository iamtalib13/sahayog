# Copyright (c) 2026, Developer Team and contributors
# For license information, please see license.txt

import frappe

SKIP_FIELDTYPES = {
	"Section Break",
	"Column Break",
	"Tab Break",
	"Button",
	"HTML",
	"Fold",
	"Heading",
	"Table",
	"Table MultiSelect",
}


def execute(filters=None):
	filters = filters or {}
	meta = frappe.get_meta("Stock Entry")

	columns = [
		{
			"label": "Stock Entry",
			"fieldname": "name",
			"fieldtype": "Link",
			"options": "Stock Entry",
			"width": 170,
		},
		{
			"label": "EMR Name",
			"fieldname": "custom_material_request",
			"fieldtype": "Link",
			"options": "Employee Material Request",
			"width": 150,
		},
	]
	data_fields = ["name", "custom_material_request"]
	seen = {"name", "custom_material_request"}
	# Only fields that really exist as columns in the database
	existing_columns = set(frappe.db.get_table_columns("Stock Entry"))

	# All fields of the Stock Entry doctype as report columns
	for field in meta.fields:
		if not field.fieldname or field.fieldname in seen:
			continue
		if field.fieldtype in SKIP_FIELDTYPES:
			continue
		if field.fieldname not in existing_columns:
			continue
		seen.add(field.fieldname)
		column = {
			"label": field.label or field.fieldname,
			"fieldname": field.fieldname,
			"fieldtype": field.fieldtype,
			"width": 120,
		}
		if field.options:
			column["options"] = field.options
		columns.append(column)
		data_fields.append(field.fieldname)

	conditions = {}
	if filters.get("company"):
		conditions["company"] = filters["company"]
	if filters.get("docstatus") not in (None, ""):
		conditions["docstatus"] = int(filters["docstatus"])
	else:
		conditions["docstatus"] = 1
	if filters.get("from_date") and filters.get("to_date"):
		conditions["posting_date"] = [
			"between",
			[filters["from_date"], filters["to_date"]],
		]
	elif filters.get("from_date"):
		conditions["posting_date"] = [">=", filters["from_date"]]
	elif filters.get("to_date"):
		conditions["posting_date"] = ["<=", filters["to_date"]]

	data = frappe.get_all(
		"Stock Entry",
		fields=data_fields,
		filters=conditions,
		order_by="posting_date desc, creation desc",
		limit_page_length=int(filters.get("limit") or 1000),
	)

	return columns, data


def execute_snapshot_report(filters: dict | None = None):
	"""Return columns and data for the report.

	This is the main entry point for snapshot report. When 'Synced
	Report' is enabled in report, framework will call this method
	every time the report is refreshed or a filter is updated. It
	accepts the same filters as normal execute. But a utility method -
	get_latest_sync, is also imported.

	"""
	from frappe.database.duckdb.database import get_latest_sync

	return execute(filters)
