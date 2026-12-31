# Copyright (c) 2026, Developer Team and contributors
# For license information, please see license.txt

import frappe

from sahayog.sahayog.doctype.ta_rule_config.ta_rule_config import get_ta_rule_config


def _own_employee(user):
	return frappe.db.get_value("Employee", {"user_id": user}, "name")


def _resolve_ta_month(filters):
	year = str(filters.get("year") or "").strip()
	month = str(filters.get("month") or "").strip()
	if year and month:
		try:
			year_value = int(year)
			month_value = int(month)
		except (TypeError, ValueError):
			return None
		if year_value < 1 or not 1 <= month_value <= 12:
			return None
		return "{0:04d}-{1:02d}".format(year_value, month_value)
	ta_month = str(filters.get("ta_month") or "").strip()
	return ta_month or None


def _not_eligible_reason(row, min_required, exclusion_map):
	eligible = int(row.get("eligible_ac") or 0)
	reason = "Only {0} eligible accounts (minimum {1} required)".format(
		eligible, min_required
	)
	exclusions = exclusion_map.get(row.get("employee")) or []
	if exclusions:
		reason += "; Excluded: " + ", ".join(
			"{0} ({1})".format(item["exclusion_reason"], item["count"])
			for item in exclusions
		)
	return reason


def execute(filters=None):
	filters = filters or {}

	columns = [
		{"label": "Zone", "fieldname": "zone", "fieldtype": "Link", "options": "Zone", "width": 110},
		{"label": "Region", "fieldname": "region", "fieldtype": "Link", "options": "Region", "width": 110},
		{"label": "District", "fieldname": "district", "fieldtype": "Data", "width": 130},
		{"label": "Branch", "fieldname": "branch", "fieldtype": "Link", "options": "Sahayog Branch", "width": 150},
		{"label": "Emp Code", "fieldname": "employee_code", "fieldtype": "Data", "width": 100},
		{"label": "Employee Name", "fieldname": "employee_name", "fieldtype": "Data", "width": 180},
		{"label": "Role", "fieldname": "role", "fieldtype": "Data", "width": 80},
		{"label": "DD AC", "fieldname": "dd_ac", "fieldtype": "Int", "width": 80},
		{"label": "RD AC", "fieldname": "rd_ac", "fieldtype": "Int", "width": 80},
		{"label": "SMBG AC", "fieldname": "smbg_ac", "fieldtype": "Int", "width": 90},
		{"label": "Total AC", "fieldname": "total_ac", "fieldtype": "Int", "width": 90},
		{"label": "Eligible TA Accounts", "fieldname": "eligible_ac", "fieldtype": "Int", "width": 150},
		{"label": "Total TA (INR)", "fieldname": "total_ta", "fieldtype": "Currency", "width": 120},
		{"label": "Status", "fieldname": "status", "fieldtype": "Data", "width": 110},
		# {"label": "Paid Date", "fieldname": "paid_date", "fieldtype": "Date", "width": 110},  # on hold
		{"label": "Reason", "fieldname": "reason", "fieldtype": "Data", "width": 300},
	]

	ta_month = _resolve_ta_month(filters)
	if not ta_month:
		return columns, []

	summary_filters = {"ta_month": ta_month}
	for fieldname in ("zone", "region", "district", "branch", "role", "status", "employee"):
		if filters.get(fieldname):
			summary_filters[fieldname] = filters[fieldname]

	# Employees see only their own TA (TA Manager / System Manager / MIS User see all).
	user = frappe.session.user
	roles = frappe.get_roles(user)
	if (
		user != "Administrator"
		and "System Manager" not in roles
		and "MIS User" not in roles
		and "TA Manager" not in roles
	):
		employee = _own_employee(user)
		if not employee:
			return columns, []
		summary_filters["employee"] = employee
		summary_filters["docstatus"] = 1

	data = frappe.get_all(
		"TA Employee Statement",
		filters=summary_filters,
		fields=[
			"employee",
			"zone",
			"region",
			"district",
			"branch",
			"employee_code",
			"employee_name",
			"role",
			"dd_ac",
			"rd_ac",
			"smbg_ac",
			"total_ac",
			"eligible_ac",
			"total_ta",
			"status",
			# "paid_date",  # on hold
		],
		order_by="zone asc, region asc, district asc, branch asc, employee_code asc",
		limit_page_length=0,
	)

	not_eligible_employees = [
		row.get("employee") for row in data if row.get("status") == "Not Eligible" and row.get("employee")
	]
	exclusion_map = {}
	if not_eligible_employees:
		exclusion_rows = frappe.db.sql(
			"""
			SELECT employee, exclusion_reason, COUNT(*) AS count
			FROM `tabTA Account Data`
			WHERE ta_month = %(ta_month)s
				AND employee IN %(employees)s
				AND IFNULL(exclusion_reason, '') != ''
			GROUP BY employee, exclusion_reason
			ORDER BY employee, count DESC, exclusion_reason ASC
			""",
			{
				"ta_month": ta_month,
				"employees": tuple(set(not_eligible_employees)),
			},
			as_dict=True,
		)
		for item in exclusion_rows:
			exclusion_map.setdefault(item["employee"], []).append(
				{"exclusion_reason": item["exclusion_reason"], "count": item["count"]}
			)

	min_required = int(get_ta_rule_config()["min_eligible_accounts"])
	for row in data:
		row["reason"] = (
			_not_eligible_reason(row, min_required, exclusion_map)
			if row.get("status") == "Not Eligible"
			else ""
		)

	return columns, data
