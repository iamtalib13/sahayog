# Copyright (c) 2026, Developer Team and contributors
# For license information, please see license.txt



import frappe
from frappe import _
import csv
import io


ALLOWED_ROLES = {"IT Asset Admin"}


def _has_report_access(user):
	roles = set(frappe.get_roles(user))
	if user == "Administrator" or "System Manager" in roles or bool(roles & ALLOWED_ROLES):
		return True
	return False


def execute(filters=None):
	filters = filters or {}
	return get_columns(), get_data(filters)


def get_columns():
	return [
		{"label": "Employee Number", "fieldname": "employee_name", "fieldtype": "Data", "width": 140},
		{"label": "Employee Name", "fieldname": "employee_full_name", "fieldtype": "Data", "width": 180},
		{"label": "Designation", "fieldname": "designation", "fieldtype": "Data", "width": 150},
		{"label": "Gender", "fieldname": "gender", "fieldtype": "Data", "width": 90},
		{"label": "Branch", "fieldname": "branch", "fieldtype": "Data", "width": 150},
		{"label": "SOL ID", "fieldname": "sol_id", "fieldtype": "Data", "width": 90},
		{"label": "Date of Birth", "fieldname": "date_of_birth", "fieldtype": "Date", "width": 110},
		{"label": "Mobile", "fieldname": "cell_number", "fieldtype": "Data", "width": 120},
		{"label": "Relieving Date", "fieldname": "relieving_date", "fieldtype": "Date", "width": 130},
		{"label": "Status", "fieldname": "status", "fieldtype": "Data", "width": 130},
		{"label": "Resignation Letter Date", "fieldname": "resignation_letter_date", "fieldtype": "Date", "width": 130},
		{"label": "Date of Joining", "fieldname": "date_of_joining", "fieldtype": "Date", "width": 120},
	]


def get_data(filters):
	if not _has_report_access(frappe.session.user):
		frappe.throw(_("You don't have permission to get a report on: Employee"))

	conditions = []
	if filters.get("from_date"):
		conditions.append("e.date_of_joining >= %(from_date)s")
	if filters.get("to_date"):
		conditions.append("e.date_of_joining <= %(to_date)s")
	if filters.get("relieving_date"):
		conditions.append("e.relieving_date = %(relieving_date)s")
	if filters.get("status"):
		conditions.append("e.status = %(status)s")
	if filters.get("branch"):
		conditions.append("e.branch = %(branch)s")
	if filters.get("department"):
		conditions.append("e.department = %(department)s")
	if filters.get("designation"):
		conditions.append("e.designation = %(designation)s")
	if filters.get("employee"):
		conditions.append("e.name = %(employee)s")

	where_clause = " AND ".join(conditions) if conditions else "1=1"

	return frappe.db.sql(
		f"""SELECT e.employee_name, e.employee_full_name, e.designation, e.gender, e.branch, e.sol_id, e.date_of_birth,
			e.cell_number, e.relieving_date, e.status, e.resignation_letter_date, e.date_of_joining
		FROM `tabEmployee` e
		WHERE {where_clause}
		ORDER BY e.relieving_date DESC, e.date_of_joining DESC""",
		filters,
		as_dict=True,
	)

@frappe.whitelist()
def download_csv(filters=None):
	if not _has_report_access(frappe.session.user):
		frappe.throw(_("You don't have permission to get a report on: Employee"))

	filters = frappe.parse_json(filters) if isinstance(filters, str) else (filters or {})
	data = get_data(filters)
	columns = [c["fieldname"] for c in get_columns()]
	headers = [c["label"] for c in get_columns()]

	output = io.StringIO()
	writer = csv.writer(output)
	writer.writerow(headers)
	for row in data:
		writer.writerow([row.get(col, "") for col in columns])

	return output.getvalue()
