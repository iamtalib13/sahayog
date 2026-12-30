# Copyright (c) 2026, Developer Team and contributors
# For license information, please see license.txt

import frappe

# Columns shown in the report, in order. Repeated "Stock Entry" entries in the
# requested layout are grouping headers; "Loss in Transit" + "Stock Entry" is
# the Loss in Transit Stock Entry link.
REPORT_COLUMNS = [
	("custom_material_request", "Request ID"),
	("name", "Stock Entry"),
	("posting_date", "Posting Date"),
	("posting_time", "Posting Time"),
	("custom_loss_in_transit_stock_entry", "Loss in Transit Stock Entry"),
	("from_warehouse", "Default Source Warehouse"),
	("to_warehouse", "Default Target Warehouse"),
	("custom_target_warehouse_expense_gl", "Target Warehouse Expense GL"),
	("custom_target_warehouse_expense_amount", "Target Warehouse Expense Amount"),
	("total_outgoing_value", "Total Outgoing Value (Consumption)"),
	("custom_source_warehouse_expense_gl", "Source Warehouse Expense GL"),
	("custom_source_warehouse_expense_amount", "Source Warehouse Expense Amount"),
	("custom_input_gst_mh_gl", "Input GST MH GL"),
	("custom_input_gst_mh_amount", "Input GST MH Amount"),
	("custom_input_gst_state_gl", "Input GST State GL"),
	("custom_input_gst_state_amount", "Input GST State Amount"),
	("total_incoming_value", "Total Incoming Value (Receipt)"),
	("value_difference", "Total Value Difference (Incoming - Outgoing)"),
	("total_additional_costs", "Total Additional Costs"),
	("total_amount", "Total Amount"),
]

COLUMN_WIDTHS = {
	"name": 170,
	"custom_material_request": 150,
	"posting_date": 110,
	"posting_time": 100,
	"default_source_warehouse": 160,
	"default_target_warehouse": 160,
	"from_warehouse": 160,
	"to_warehouse": 160,
}


def warehouse_display(wh):
	"""Return a readable warehouse name like `1000 - GONDIA HO`.
	If the value is already a full name, return it unchanged."""
	if not wh:
		return ""
	wh = str(wh).strip()
	if " - " in wh:
		return wh
	branch = frappe.db.get_value("Sahayog Branch", wh, "branch")
	if branch:
		return f"{wh} - {branch}"
	return wh


def get_columns():
	meta = frappe.get_meta("Stock Entry")
	existing_columns = set(frappe.db.get_table_columns("Stock Entry"))

	columns = []
	for fieldname, label in REPORT_COLUMNS:
		if fieldname not in existing_columns:
			continue
		field = meta.get_field(fieldname)
		fieldtype = field.fieldtype if field else "Data"
		if fieldname == "name":
			fieldtype = "Link"
		column = {
			"label": label,
			"fieldname": fieldname,
			"fieldtype": fieldtype,
			"width": COLUMN_WIDTHS.get(fieldname, 140),
		}
		if fieldname == "name":
			column["options"] = "Stock Entry"
		elif field and field.options:
			column["options"] = field.options
		columns.append(column)
	return columns


def execute(filters=None):
	filters = filters or {}
	columns = get_columns()
	data_fields = [column["fieldname"] for column in columns]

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

	# Show the warehouse as "1000 - GONDIA HO" instead of just "1000"
	for row in data:
		if row.get("from_warehouse"):
			row["from_warehouse"] = warehouse_display(row["from_warehouse"])
		if row.get("to_warehouse"):
			row["to_warehouse"] = warehouse_display(row["to_warehouse"])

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
