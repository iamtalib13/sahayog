import re
from urllib.parse import quote

import frappe
from frappe.utils import fmt_money, nowdate

from sahayog.sahayog.doctype.ta_account_data.ta_account_data import (
	can_process_ta,
	normalize_role,
	parse_ta_month,
)

_MONTH_RE = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")


def _normalize_month(value):
	value = str(value or "").strip()
	return value if _MONTH_RE.match(value) else None


def _latest_ta_month():
	months = []
	for doctype in ("TA Account Data", "TA Employee Statement"):
		result = frappe.db.sql(
			"select max(ta_month) from `tab{0}` where ta_month is not null and ta_month != ''".format(
				doctype
			)
		)
		if result and result[0][0]:
			month = _normalize_month(result[0][0])
			if month:
				months.append(month)
	return max(months) if months else None


def _resolve_month(requested):
	return _normalize_month(requested) or _latest_ta_month() or nowdate()[:7]


def _money(value):
	return fmt_money(float(value or 0), currency="INR")


def _date_display(value):
	return str(value) if value else "—"


def _status_class(value):
	cleaned = re.sub(r"[^a-z0-9]+", "-", str(value or "").lower()).strip("-")
	return cleaned or "neutral"


def _manager_role_label(user):
	if user == "Administrator":
		return "Administrator"
	roles = frappe.get_roles(user)
	for role in ("TA Manager", "MIS User", "System Manager"):
		if role in roles:
			return role
	return "TA Manager"


def _manager_workflow(row):
	status = row.status or "Pending"
	if int(row.docstatus or 0) == 0:
		return "Draft · {0}".format(status), "draft"
	if status == "Paid":
		return "Paid", "paid"
	if status == "Payable":
		return "Submitted · Payable", "payable"
	if status == "Not Eligible":
		return "Submitted · Not Eligible", "neutral"
	return "Submitted · {0}".format(status), "neutral"


def _get_manager_context(user, requested_month):
	selected_month = _resolve_month(requested_month)
	_, month_end = parse_ta_month(selected_month)

	account_data_count = frappe.db.count(
		"TA Account Data", {"ta_month": selected_month}
	)
	summaries = frappe.get_all(
		"TA Employee Statement",
		filters={"ta_month": selected_month, "docstatus": ["!=", 2]},
		fields=[
			"name",
			"employee_code",
			"employee_name",
			"role",
			"branch",
			"district",
			"region",
			"dd_ac",
			"rd_ac",
			"smbg_ac",
			"total_ac",
			"eligible_ac",
			"demand_amount",
			"collection_amount",
			"collection_pct",
			"total_ta",
			"status",
			"paid_date",
			"docstatus",
		],
		order_by="employee_code asc, employee_name asc",
		limit_page_length=0,
	)

	draft_count = sum(1 for row in summaries if int(row.docstatus or 0) == 0)
	submitted_rows = [row for row in summaries if int(row.docstatus or 0) == 1]
	submitted_count = len(submitted_rows)
	payable_rows = [row for row in submitted_rows if row.status == "Payable"]
	paid_rows = [row for row in submitted_rows if row.status == "Paid"]
	not_eligible_rows = [row for row in summaries if (row.status or "") == "Not Eligible"]
	payable_amount = sum(float(row.total_ta or 0) for row in payable_rows)
	total_employees = len(summaries)
	eligible_employees = len([row for row in summaries if (row.status or "") == "Payable"])
	not_eligible_employees = len(not_eligible_rows)

	if submitted_count:
		hint = (
			"Submitted statements exist for {0}. Calculation is locked until submitted statements are cancelled."
		).format(selected_month)
		next_action = "Export TTUM" if payable_rows else "Review submitted statements"
	elif account_data_count == 0:
		hint = "No account details fetched for {0} yet. Start by fetching account details.".format(
			selected_month
		)
		next_action = "Fetch Account Details"
	elif not summaries:
		hint = "Account details are ready for {0}. Calculate TA to create employee statements.".format(
			selected_month
		)
		next_action = "Calculate TA"
	elif draft_count:
		hint = (
			"Draft statements are ready for {0}. Review employee details, then submit them."
		).format(selected_month)
		next_action = "Submit TA"
	else:
		hint = "Review the employee statements for {0}.".format(selected_month)
		next_action = "Review Employee Summary"

	workflow = [
		{
			"step": 1,
			"label": "Fetch Account Details",
			"status": "Completed" if account_data_count else "Pending",
			"detail": "{0} account records".format(account_data_count) if account_data_count else "No data fetched yet",
		},
		{
			"step": 2,
			"label": "Calculate TA",
			"status": "Completed" if summaries else ("Ready" if account_data_count else "Waiting"),
			"detail": "{0} employee statements".format(total_employees) if summaries else "No statements created",
		},
		{
			"step": 3,
			"label": "Review Employee Statements",
			"status": "Completed" if submitted_count else ("Ready" if summaries else "Waiting"),
			"detail": "Review counts, amounts and status" if summaries else "Available after calculation",
		},
		{
			"step": 4,
			"label": "Submit TA",
			"status": "Completed" if submitted_count else ("Ready" if draft_count else "Waiting"),
			"detail": "{0} draft(s) pending".format(draft_count) if draft_count else ("{0} submitted".format(submitted_count) if submitted_count else "No drafts to submit"),
		},
		{
			"step": 5,
			"label": "Export TTUM",
			"status": "Ready" if (submitted_count and payable_rows) else ("Waiting" if not submitted_count else "No Payable Records"),
			"detail": "{0} payable record(s)".format(len(payable_rows)) if payable_rows else "Available after payable submissions",
		},
	]

	manager_rows = []
	for row in summaries:
		workflow_label, workflow_class = _manager_workflow(row)
		is_bde = row.role == "BDE"
		manager_rows.append(
			{
				"name": row.name,
				"employee_code": row.employee_code or "—",
				"employee_name": row.employee_name or row.employee_code or "—",
				"role": row.role or "—",
				"location": row.branch or row.district or row.region or "—",
				"dd_ac": row.dd_ac or 0,
				"rd_ac": row.rd_ac or 0,
				"smbg_ac": row.smbg_ac or 0,
				"total_ac": row.total_ac or 0,
				"eligible_ac": row.eligible_ac or 0,
				"demand_display": _money(row.demand_amount) if is_bde else "—",
				"collection_display": (
					_money(row.collection_amount) if is_bde else "—"
				),
				"collection_pct_display": (
					"{0:.2f}%".format(float(row.collection_pct or 0))
					if is_bde
					else "—"
				),
				"total_ta_display": _money(row.total_ta),
				"total_ta_value": float(row.total_ta or 0),
				"workflow_label": workflow_label,
				"workflow_class": workflow_class,
				"status": row.status or "",
				"paid_date": _date_display(row.paid_date),
			}
		)

	month_query = quote(selected_month, safe="")
	travel_report_url = (
		"/app/query-report/{0}?ta_month={1}".format(
			quote("Travel Allowance Report", safe=""), month_query
		)
	)
	paid_report_url = (
		"/app/query-report/{0}?ta_month={1}".format(
			quote("Location Wise TA Paid Report", safe=""), month_query
		)
	)

	return {
		"role_label": _manager_role_label(user),
		"month": selected_month,
		"month_label": month_end.strftime("%B %Y"),
		"month_short_label": month_end.strftime("%b-%y"),
		"account_data_count": account_data_count,
		"draft_count": draft_count,
		"submitted_count": submitted_count,
		"payable_count": len(payable_rows),
		"eligible_employees": eligible_employees,
		"not_eligible_employees": not_eligible_employees,
		"total_employees": total_employees,
		"payable_amount": _money(payable_amount),
		"paid_count": len(paid_rows),
		"calculation_locked": bool(submitted_count),
		"can_calculate": bool(account_data_count) and not submitted_count,
		"can_submit": bool(draft_count),
		"can_export": bool(payable_rows),
		"hint": hint,
		"next_action": next_action,
		"workflow": workflow,
		"rows": manager_rows,
		"travel_report_url": travel_report_url,
		"paid_report_url": paid_report_url,
	}


def _get_employee_context(employee):
	if not employee:
		return None, []

	employee_role = normalize_role(employee.designation)
	records = frappe.get_all(
		"TA Employee Statement",
		filters={"employee": employee.name, "docstatus": 1},
		fields=[
			"ta_month",
			"month_label",
			"role",
			"dd_ac",
			"rd_ac",
			"smbg_ac",
			"total_ac",
			"eligible_ac",
			"demand_amount",
			"collection_amount",
			"collection_pct",
			"total_ta",
			"status",
			"paid_date",
		],
		order_by="ta_month desc",
		limit_page_length=0,
	)

	rows = []
	for row in records:
		status = row.status or ""
		rows.append(
			{
				"ta_month": row.ta_month,
				"month_display": row.month_label or row.ta_month,
				"role": row.role or "",
				"dd_ac": row.dd_ac or 0,
				"rd_ac": row.rd_ac or 0,
				"smbg_ac": row.smbg_ac or 0,
				"total_ac": row.total_ac or 0,
				"eligible_ac": row.eligible_ac or 0,
				"demand_display": _money(row.demand_amount),
				"collection_display": _money(row.collection_amount),
				"collection_pct_display": "{0:.2f}%".format(
					float(row.collection_pct or 0)
				),
				"total_ta_display": _money(row.total_ta),
				"status": status,
				"status_class": _status_class(status),
				"paid_date": _date_display(row.paid_date),
			}
		)

	role_label = employee_role if employee_role in ("BDO", "BDE") else "Employee"
	return role_label, rows


def get_context(context):
	if frappe.session.user == "Guest":
		frappe.local.flags.redirect_location = "/login"
		raise frappe.Redirect

	user = frappe.session.user
	can_process = can_process_ta(user)
	employee = frappe.db.get_value(
		"Employee",
		{"user_id": user},
		["name", "employee_name", "designation", "employee_number"],
		as_dict=True,
	)

	context.no_cache = 1
	context.full_width = 1
	context.show_sidebar = False
	context.no_breadcrumbs = True
	context.parents = []
	context.title = "Travel Allowance"
	context.can_process = can_process
	context.manager = (
		_get_manager_context(user, frappe.form_dict.get("ta_month"))
		if can_process
		else None
	)
	context.employee = employee
	context.employee_role, context.employee_rows = _get_employee_context(employee)
