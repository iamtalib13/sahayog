# Copyright (c) 2026, Developer Team and contributors
# For license information, please see license.txt

import frappe


def _own_employee(user):
	return frappe.db.get_value("Employee", {"user_id": user}, "name")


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
		{"label": "Paid Date", "fieldname": "paid_date", "fieldtype": "Date", "width": 100},
	]

	if not filters.get("ta_month"):
		return columns, []

	summary_filters = {"ta_month": filters["ta_month"]}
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
			"paid_date",
		],
		order_by="zone asc, region asc, district asc, branch asc, employee_code asc",
		limit_page_length=0,
	)
	return columns, data
