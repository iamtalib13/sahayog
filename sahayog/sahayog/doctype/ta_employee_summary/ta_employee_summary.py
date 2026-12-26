# Copyright (c) 2026, Developer Team and contributors
# For license information, please see license.txt

from io import BytesIO

import frappe
from frappe import _
from frappe.model.document import Document

from sahayog.sahayog.doctype.ta_account_snapshot.ta_account_snapshot import (
	_numeric_code,
	get_cost_code_map,
	get_employee_fields,
	get_employee_map,
	is_active_as_on,
	normalize_role,
	parse_ta_month,
	resolve_employee,
)

TA_RATE = 66.66
TA_MIN_ACCOUNTS = 15
TA_MAX_AMOUNT = 4000

_ALLOWED_CATEGORIES = {"BDO": {"RD", "SMBG"}, "BDE": {"DD"}}


class TAEmployeeSummary(Document):
	def validate(self):
		if frappe.db.exists(
			"TA Employee Summary",
			{
				"ta_month": self.ta_month,
				"employee": self.employee,
				"name": ["!=", self.name],
			},
		):
			frappe.throw(
				_("TA summary already exists for employee {0} in month {1}.").format(
					self.employee, self.ta_month
				)
			)


def _can_process(user=None):
	user = user or frappe.session.user
	if user == "Administrator":
		return True
	roles = frappe.get_roles(user)
	return "System Manager" in roles or "MIS User" in roles


def _get_employee_name_for_user(user):
	return frappe.db.get_value("Employee", {"user_id": user}, "name")


def get_permission_query_conditions(user=None):
	user = user or frappe.session.user
	if _can_process(user):
		return ""
	employee = _get_employee_name_for_user(user)
	if not employee:
		return "1 = 0"
	return "(`tabTA Employee Summary`.`employee` = {0})".format(frappe.db.escape(employee))


def has_permission(doc, ptype="read", user=None):
	user = user or frappe.session.user
	if _can_process(user):
		return True
	employee = _get_employee_name_for_user(user)
	return bool(employee) and doc.employee == employee


@frappe.whitelist()
def calculate_ta(ta_month):
	"""Run eligibility + TA calculation from TA Account Snapshot for the month."""
	if not _can_process():
		frappe.throw(_("Only System Manager / MIS User can calculate TA."))

	_month_start, month_end = parse_ta_month(ta_month)

	snapshots = frappe.get_all(
		"TA Account Snapshot",
		filters={"ta_month": ta_month},
		fields=[
			"name",
			"account_no",
			"cif_id",
			"acct_cls_flg",
			"ta_category",
			"schm_code",
			"month_end_balance",
			"coll_percent",
			"auth_id",
			"employee",
		],
		order_by="acct_opn_date asc, account_no asc",
		limit_page_length=0,
	)
	if not snapshots:
		frappe.throw(
			_("No TA Account Snapshot data for {0}. Fetch Finacle data first.").format(
				ta_month
			)
		)

	employee_map = get_employee_map()
	cost_code_map = get_cost_code_map()
	seen_dedup = set()
	summary = {}

	for row in snapshots:
		employee_doc = resolve_employee(row.auth_id, employee_map)
		if not employee_doc and row.employee:
			employee_doc = frappe.db.get_value(
				"Employee", row.employee, get_employee_fields(), as_dict=True
			)

		employee_name = employee_doc["name"] if employee_doc else None
		role = normalize_role(employee_doc.get("designation")) if employee_doc else "Other"
		category = row.ta_category or "Other"

		reason = ""
		opened_counts = False  # counts towards DD/RD/SMBG/Total columns
		eligible = False

		if not employee_doc:
			reason = "Employee Not Mapped"
		elif not is_active_as_on(employee_doc, month_end):
			reason = "Employee Inactive"
		elif role not in _ALLOWED_CATEGORIES:
			reason = "Role Not Eligible"
		elif category not in _ALLOWED_CATEGORIES[role]:
			reason = "Category Not Eligible"
		elif str(row.acct_cls_flg or "").strip().upper() == "Y":
			reason = "Closed Account"
		else:
			opened_counts = True
			balance = float(row.month_end_balance or 0)
			if balance <= 0:
				reason = "Zero Balance"
			elif role == "BDE" and (row.coll_percent is None or float(row.coll_percent) <= 25):
				reason = "Collection Below 25%"
			else:
				# Same employee + same CIF + same scheme code = 1 account.
				# Different scheme code (e.g. RD-12 vs RD-24) = separate count.
				dedup_key = (
					employee_name,
					str(row.cif_id or "").strip() or row.account_no,
					str(row.schm_code or "").strip() or (row.ta_category or "").strip(),
				)
				if dedup_key in seen_dedup:
					reason = "Duplicate"
				else:
					seen_dedup.add(dedup_key)
					eligible = True

		frappe.db.set_value(
			"TA Account Snapshot",
			row.name,
			{
				"employee": employee_name,
				"is_eligible": 1 if eligible else 0,
				"exclusion_reason": reason or None,
			},
			update_modified=False,
		)

		if employee_doc and role in _ALLOWED_CATEGORIES and opened_counts:
			entry = summary.setdefault(
				employee_name, {"employee_doc": employee_doc, "role": role, "counts": {}, "eligible": 0}
			)
			entry["counts"][category] = entry["counts"].get(category, 0) + 1
			if eligible:
				entry["eligible"] += 1

	frappe.db.delete("TA Employee Summary", {"ta_month": ta_month})

	for employee_name, entry in summary.items():
		employee_doc = entry["employee_doc"]
		counts = entry["counts"]
		eligible_ac = entry["eligible"]
		total_ta = (
			min(round(eligible_ac * TA_RATE, 2), TA_MAX_AMOUNT)
			if eligible_ac >= TA_MIN_ACCOUNTS
			else 0
		)
		frappe.get_doc(
			{
				"doctype": "TA Employee Summary",
				"ta_month": ta_month,
				"employee": employee_name,
				"employee_code": employee_doc.get("employee_number"),
				"employee_name": employee_doc.get("employee_name"),
				"role": entry["role"],
				"zone": employee_doc.get("custom_zone"),
				"region": employee_doc.get("custom_region"),
				"district": employee_doc.get("custom_district"),
				"branch": employee_doc.get("sahayog_branch"),
				"dd_ac": counts.get("DD", 0),
				"rd_ac": counts.get("RD", 0),
				"smbg_ac": counts.get("SMBG", 0),
				"total_ac": counts.get("DD", 0) + counts.get("RD", 0) + counts.get("SMBG", 0),
				"eligible_ac": eligible_ac,
				"total_ta": total_ta,
				"status": "Payable" if total_ta > 0 else "Not Eligible",
				"credit_ac_no": employee_doc.get("bank_ac_no"),
				"cc_code": employee_doc.get("cost_code")
				or cost_code_map.get(employee_name)
				or cost_code_map.get(_numeric_code(employee_doc.get("employee_number"))),
			}
		).insert(ignore_permissions=True)

	frappe.db.commit()
	return {"status": "success", "ta_month": ta_month, "employees": len(summary)}


@frappe.whitelist()
def export_ttum(ta_month):
	"""Download TTUM Excel (BRD format) for Payable employees of the month."""
	if not _can_process():
		frappe.throw(_("Only System Manager / MIS User can export TTUM."))

	_month_start, month_end = parse_ta_month(ta_month)
	rows = frappe.get_all(
		"TA Employee Summary",
		filters={"ta_month": ta_month, "status": "Payable"},
		fields=["employee_name", "total_ta", "credit_ac_no", "cc_code"],
		order_by="employee_code asc",
		limit_page_length=0,
	)
	if not rows:
		frappe.throw(_("No Payable TA records found for {0}.").format(ta_month))

	from openpyxl import Workbook

	workbook = Workbook()
	sheet = workbook.active
	sheet.title = "TTUM"
	sheet.append(
		[
			"Sr No",
			"Debit Ac number",
			"Credit ac No",
			"Employee_Name",
			"Amount",
			"Narration",
			"CC CODE",
			"UNIT TYPE",
		]
	)
	narration = "TA for month of {0}".format(month_end.strftime("%b-%y"))
	for index, row in enumerate(rows, start=1):
		credit_ac = str(row.credit_ac_no or "").strip()
		debit_ac = "{0}01850190001".format(credit_ac[:4]) if len(credit_ac) >= 4 else ""
		sheet.append(
			[
				index,
				debit_ac,
				credit_ac,
				row.employee_name,
				round(float(row.total_ta or 0)),
				narration,
				row.cc_code or "",
				"RRCDM",
			]
		)

	buffer = BytesIO()
	workbook.save(buffer)

	frappe.response["type"] = "binary"
	frappe.response["filename"] = "TA_TTUM_{0}.xlsx".format(ta_month)
	frappe.response["filecontent"] = buffer.getvalue()
	frappe.response["content_type"] = (
		"application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
	)
