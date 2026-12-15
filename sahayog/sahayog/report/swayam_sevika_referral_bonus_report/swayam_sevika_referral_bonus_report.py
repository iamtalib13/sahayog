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
	child_doctype = "Swayam Sevika Referral Bonus Sub Field"
	child_meta = frappe.get_meta(child_doctype)
	existing_columns = set(frappe.db.get_table_columns(child_doctype))

	columns = [
		{
			"label": "Record Name",
			"fieldname": "name",
			"fieldtype": "Link",
			"options": "Swayam Sevika Referral Bonus",
			"width": 170,
		},
		{
			"label": "Maker ID",
			"fieldname": "maker_id",
			"fieldtype": "Link",
			"options": "Employee",
			"width": 150,
		},
		{
			"label": "Form Status",
			"fieldname": "form_status",
			"fieldtype": "Data",
			"width": 140,
		},
	]

	child_fields = []
	seen = set()
	for field in child_meta.fields:
		if not field.fieldname or field.fieldname in seen:
			continue
		if field.fieldtype in SKIP_FIELDTYPES:
			continue
		if field.fieldname not in existing_columns:
			continue
		seen.add(field.fieldname)
		child_fields.append(field.fieldname)
		column = {
			"label": field.label or field.fieldname,
			"fieldname": field.fieldname,
			"fieldtype": field.fieldtype,
			"width": 130,
		}
		if field.options:
			column["options"] = field.options
		columns.append(column)

	parent_filters = {}
	if filters.get("maker_id"):
		parent_filters["maker_id"] = filters["maker_id"]
	if filters.get("form_status"):
		parent_filters["form_status"] = filters["form_status"]

	# Zone / Region / District / Branch are child table fields
	child_extra_filters = {
		key: filters[key]
		for key in ("zone", "region", "district", "branch")
		if filters.get(key)
	}

	parents = frappe.get_all(
		"Swayam Sevika Referral Bonus",
		fields=["name", "maker_id", "form_status"],
		filters=parent_filters,
		order_by="creation desc",
		limit_page_length=0,
	)

	data = []
	for parent in parents:
		children = frappe.get_all(
			child_doctype,
			filters={
				"parent": parent.name,
				"parenttype": "Swayam Sevika Referral Bonus",
				**child_extra_filters,
			},
			fields=child_fields,
			order_by="idx",
			limit_page_length=0,
		)
		if children:
			for child in children:
				data.append({**parent, **child})
		elif not child_extra_filters:
			data.append({**parent})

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
