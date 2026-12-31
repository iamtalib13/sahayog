# Copyright (c) 2026, Developer Team and contributors
# For license information, please see license.txt

import frappe


def _ensure_index(doctype, fields, index_name):
	if not frappe.db.table_exists(doctype):
		return
	try:
		frappe.db.add_index(doctype, fields, index_name=index_name)
	except Exception:
		frappe.log_error(
			title="Failed to add TA incentive index {0}".format(index_name),
			message=frappe.get_traceback(),
		)


def _ensure_unique_constraint(doctype, fields, constraint_name):
	if not frappe.db.table_exists(doctype):
		return
	try:
		field_sql = ", ".join("`{0}`".format(field) for field in fields)
		duplicates = frappe.db.sql(
			"SELECT {0} FROM `tab{1}` GROUP BY {0} HAVING COUNT(*) > 1 LIMIT 1".format(
				field_sql, doctype
			),
			as_dict=True,
		)
		if duplicates:
			frappe.log_error(
				title="Skipped TA unique index {0}".format(constraint_name),
				message="Duplicate values found for {0} in {1}: {2}".format(
					fields, doctype, duplicates
				),
			)
			return
		frappe.db.add_unique(doctype, fields, constraint_name=constraint_name)
	except Exception:
		frappe.log_error(
			title="Failed to add TA unique index {0}".format(constraint_name),
			message=frappe.get_traceback(),
		)


def execute():
	_ensure_index("TA Account Data", ["employee"], "ta_account_employee_index")
	_ensure_index("TA Account Data", ["ta_month"], "ta_account_month_index")
	_ensure_unique_constraint(
		"TA Account Data",
		["ta_month", "account_no"],
		"unique_ta_account_month_account_no",
	)
	_ensure_index(
		"TA Employee Statement",
		["ta_month", "docstatus"],
		"ta_statement_month_docstatus_index",
	)
