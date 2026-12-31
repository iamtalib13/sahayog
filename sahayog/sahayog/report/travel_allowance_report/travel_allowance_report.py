# Copyright (c) 2026, Developer Team and contributors
# For license information, please see license.txt

import time

import frappe
from frappe import _
from frappe.utils import cint, now_datetime

from sahayog.sahayog.doctype.ta_rule_config.ta_rule_config import get_ta_rule_config

TA_BACKGROUND_EXPORT_REPORT = "Travel Allowance Report"
TA_BACKGROUND_EXPORT_STATUS_TTL = 3600


def _export_status_key(export_id):
	return "ta_report_export_status:{0}".format(export_id)


def _set_export_status(export_id, user, payload):
	frappe.cache.set_value(
		_export_status_key(export_id),
		payload,
		user=user,
		expires_in_sec=TA_BACKGROUND_EXPORT_STATUS_TTL,
	)


def _parse_json_arg(value, default):
	if value is None:
		return default
	if isinstance(value, str):
		return frappe.parse_json(value)
	return value


@frappe.whitelist()
def start_background_export(
	report_name,
	file_format_type="Excel",
	filters=None,
	applied_filters=None,
	visible_idx=None,
	custom_columns=None,
	include_indentation=0,
	include_filters=0,
	csv_delimiter=",",
	csv_quoting=2,
	row_count=0,
):
	if report_name != TA_BACKGROUND_EXPORT_REPORT:
		frappe.throw(_("Background export is not available for this report."))

	from frappe.desk.query_report import get_report_doc
	from frappe.permissions import can_export

	report_doc = get_report_doc(report_name)
	can_export(report_doc.ref_doctype, raise_exception=True)

	file_format_type = file_format_type or "Excel"
	if file_format_type not in ("Excel", "CSV"):
		frappe.throw(_("Unsupported export format: {0}").format(file_format_type))

	filters = _parse_json_arg(filters, {})
	applied_filters = _parse_json_arg(applied_filters, {})
	visible_idx = _parse_json_arg(visible_idx, [])
	custom_columns = _parse_json_arg(custom_columns, [])
	if not isinstance(filters, dict):
		filters = {}
	if not isinstance(applied_filters, dict):
		applied_filters = {}
	if not isinstance(visible_idx, list):
		visible_idx = []
	if not isinstance(custom_columns, list):
		custom_columns = []

	from frappe.desk.utils import pop_csv_params

	csv_params = pop_csv_params(
		{
			"csv_delimiter": csv_delimiter or ",",
			"csv_quoting": 2 if csv_quoting in (None, "") else csv_quoting,
		}
	)

	export_id = frappe.generate_hash(length=16)
	requested_by = frappe.session.user
	row_count = max(cint(row_count), 0)
	_set_export_status(
		export_id,
		requested_by,
		{"status": "queued", "row_count": row_count},
	)

	form_params = {
		"report_name": report_name,
		"file_format_type": file_format_type,
		"custom_columns": custom_columns,
		"include_indentation": cint(include_indentation),
		"include_filters": cint(include_filters),
		"visible_idx": visible_idx,
		"filters": filters,
		"applied_filters": applied_filters,
	}

	frappe.enqueue(
		"sahayog.sahayog.report.travel_allowance_report.travel_allowance_report.generate_background_export_file",
		queue="long",
		export_id=export_id,
		requested_by=requested_by,
		report_name=report_name,
		form_params=form_params,
		csv_params=csv_params,
		row_count=row_count,
	)
	return {"export_id": export_id, "status": "queued"}


def generate_background_export_file(
	export_id,
	requested_by,
	report_name,
	form_params,
	csv_params,
	row_count,
):
	start_time = time.monotonic()
	if requested_by and frappe.session.user != requested_by:
		frappe.set_user(requested_by)
	_set_export_status(export_id, requested_by, {"status": "running", "row_count": row_count})

	try:
		from frappe.desk.query_report import _export_query
		from frappe.desk.utils import (
			EXPORTED_REPORT_FOLDER_PATH,
			create_exported_report_folder_if_not_exists,
		)

		title, file_extension, content = _export_query(
			frappe._dict(form_params),
			csv_params,
			populate_response=False,
		)
		if not content:
			raise frappe.ValidationError(_("No data available to export."))

		create_exported_report_folder_if_not_exists()
		timestamp = now_datetime().strftime("%Y%m%d-%H%M%S")
		safe_title = (title or report_name).replace("/", "-").replace("\\", "-")
		file_name = "{0} {1}.{2}".format(safe_title, timestamp, file_extension)
		file_doc = frappe.get_doc(
			{
				"doctype": "File",
				"file_name": file_name,
				"attached_to_doctype": "Report",
				"attached_to_name": report_name,
				"content": content,
				"is_private": 1,
				"folder": EXPORTED_REPORT_FOLDER_PATH,
			}
		)
		file_doc.save(ignore_permissions=True)
		frappe.db.commit()
		_set_export_status(
			export_id,
			requested_by,
			{
				"status": "success",
				"row_count": row_count,
				"file_name": file_doc.file_name,
				"file_url": file_doc.unique_url,
				"elapsed_seconds": round(time.monotonic() - start_time, 1),
			},
		)
	except Exception:
		frappe.db.rollback()
		frappe.log_error(title="TA report background export failed", message=frappe.get_traceback())
		_set_export_status(
			export_id,
			requested_by,
			{
				"status": "failed",
				"row_count": row_count,
				"message": _("Unable to generate the report file. Please try again."),
			},
		)


@frappe.whitelist()
def get_background_export_status(export_id):
	if not export_id:
		frappe.throw(_("Export id is required."))
	status = frappe.cache.get_value(
		_export_status_key(export_id),
		user=frappe.session.user,
		expires=True,
	)
	return status or {"status": "unknown"}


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
