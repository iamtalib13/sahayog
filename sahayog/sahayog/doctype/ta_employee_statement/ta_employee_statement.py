# Copyright (c) 2026, Developer Team and contributors
# For license information, please see license.txt

import re
from decimal import Decimal, ROUND_HALF_UP
from io import BytesIO

import frappe
from frappe import _
from frappe.model.document import Document
# Mark Paid flow is currently on hold.
# from frappe.utils import getdate, today

from sahayog.sahayog.doctype.ta_account_data.ta_account_data import (
	_numeric_code,
	can_process_ta,
	get_cost_code_map,
	get_employee_fields,
	get_employee_map,
	is_active_as_on,
	normalize_role,
	parse_ta_month,
	resolve_employee,
)
from sahayog.sahayog.doctype.ta_rule_config.ta_rule_config import get_ta_rule_config

_ALLOWED_CATEGORIES = {"BDO": {"RD", "SMBG"}, "BDE": {"DD"}}


class TAEmployeeStatement(Document):
	def validate(self):
		duplicate_filters = {
			"ta_month": self.ta_month,
			"employee": self.employee,
			"name": ["!=", self.name],
			"docstatus": ["!=", 2],
		}
		if frappe.db.exists("TA Employee Statement", duplicate_filters):
			frappe.throw(
				_("TA statement already exists for employee {0} in month {1}.").format(
					self.employee, self.ta_month
				)
			)

		if self.ta_month:
			_, month_end = parse_ta_month(self.ta_month)
			if not self.month_label:
				self.month_label = month_end.strftime("%b-%y")
			if not self.narration and self.month_label:
				self.narration = "TA for month of {0}".format(self.month_label)
		if self.credit_ac_no and not self.debit_ac_no:
			self.debit_ac_no = _build_debit_ac_no(
				self.credit_ac_no, get_ta_rule_config()["debit_ac_suffix"]
			)


def _can_process(user=None):
	return can_process_ta(user)


def _round_ta_amount(raw_amount, round_to_rupee):
	amount = Decimal(str(raw_amount or 0))
	if round_to_rupee:
		return float(amount.quantize(Decimal("1"), rounding=ROUND_HALF_UP))
	return float(amount.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def _build_debit_ac_no(credit_ac_no, suffix):
	credit_ac = str(credit_ac_no or "").strip()
	suffix = str(suffix or "").strip()
	if len(credit_ac) >= 4 and suffix:
		return "{0}{1}".format(credit_ac[:4], suffix)
	return ""


def _normalize_link_key(value):
	return re.sub(r"\s+", "", str(value or "")).upper()


def _build_link_lookup(doctype):
	names = frappe.get_all(doctype, pluck="name", limit_page_length=0)
	exact = set(names)
	normalized = {}
	initials = {}
	for name in names:
		normalized.setdefault(_normalize_link_key(name), []).append(name)
		words = re.findall(r"[A-Za-z0-9]+", str(name))
		if len(words) > 1:
			key = "".join(word[0] for word in words).upper()
			initials.setdefault(key, []).append(name)
	return exact, normalized, initials


def _resolve_link_value(value, lookup):
	"""Resolve a legacy Link value to an existing record, or return None.

	Matches exact names, then whitespace/case-normalized names
	(e.g. ``ZONE-1`` -> ``Zone -1``), then unambiguous initials
	(e.g. ``HO`` -> ``Head Office``). Unknown values are dropped instead
	of failing the whole TA calculation on Link validation.
	"""
	raw = str(value or "").strip()
	if not raw:
		return None
	exact, normalized, initials = lookup
	if raw in exact:
		return raw
	key = _normalize_link_key(raw)
	matches = normalized.get(key) or []
	if len(matches) == 1:
		return matches[0]
	matches = initials.get(key) or []
	if len(matches) == 1:
		return matches[0]
	return None


def _get_employee_name_for_user(user):
	return frappe.db.get_value("Employee", {"user_id": user}, "name")


def get_permission_query_conditions(user=None):
	user = user or frappe.session.user
	if _can_process(user):
		return ""
	employee = _get_employee_name_for_user(user)
	if not employee:
		return "1 = 0"
	return (
		"(`tabTA Employee Statement`.`employee` = {0} "
		"AND `tabTA Employee Statement`.`docstatus` = 1)"
	).format(frappe.db.escape(employee))


def has_permission(doc, ptype="read", user=None):
	user = user or frappe.session.user
	if _can_process(user):
		return True
	employee = _get_employee_name_for_user(user)
	return (
		bool(employee)
		and doc.employee == employee
		and int(doc.docstatus or 0) == 1
	)


@frappe.whitelist()
def calculate_ta(ta_month):
	"""Run eligibility + TA calculation from TA Account Data for the month."""
	if not _can_process():
		frappe.throw(_("Only TA Manager / MIS User / System Manager can calculate TA."))

	_month_start, month_end = parse_ta_month(ta_month)
	if frappe.db.exists(
		"TA Employee Statement", {"ta_month": ta_month, "docstatus": 1}
	):
		frappe.throw(
			_(
				"Submitted TA statements exist for {0}. Cancel them before recalculating."
			).format(ta_month)
		)

	rule = get_ta_rule_config()
	allowed_schemes = {
		"BDO": set(rule["eligible_schemes_bdo"]),
		"BDE": set(rule["eligible_schemes_bde"]),
	}
	bde_min_collection_pct = rule["bde_min_collection_pct"]

	accounts = frappe.get_all(
		"TA Account Data",
		filters={"ta_month": ta_month},
		fields=[
			"name",
			"account_no",
			"cif_id",
			"acct_cls_flg",
			"ta_category",
			"schm_code",
			"month_end_balance",
			"demand",
			"coll_percent",
			"auth_id",
			"employee",
		],
		order_by="acct_opn_date asc, account_no asc",
		limit_page_length=0,
	)
	if not accounts:
		frappe.throw(
			_("No TA Account Data found for {0}. Fetch account details first.").format(
				ta_month
			)
		)

	employee_map = get_employee_map()
	cost_code_map = get_cost_code_map()
	seen_dedup = set()
	summary = {}
	account_updates = {}

	for row in accounts:
		employee_doc = resolve_employee(row.auth_id, employee_map)
		if not employee_doc and row.employee:
			employee_doc = frappe.db.get_value(
				"Employee", row.employee, get_employee_fields(), as_dict=True
			)

		employee_name = employee_doc["name"] if employee_doc else None
		role = normalize_role(employee_doc.get("designation")) if employee_doc else "Other"
		employee_code = _numeric_code(
			(employee_doc.get("employee_number") if employee_doc else None) or row.auth_id
		)
		if employee_code and employee_code in rule.get("force_bdo_employee_set", set()):
			role = "BDO"
		category = row.ta_category or "Other"
		scheme_code = str(row.schm_code or "").strip()

		reason = ""
		opened_counts = False  # counts towards DD/RD/SMBG/Total columns
		eligible = False

		if not employee_doc:
			reason = "Employee Not Mapped"
		elif not is_active_as_on(employee_doc, month_end):
			reason = "Employee Inactive"
		elif role not in _ALLOWED_CATEGORIES:
			reason = "Role Not Eligible"
		elif category not in _ALLOWED_CATEGORIES[role] or scheme_code not in allowed_schemes[role]:
			reason = "Category Not Eligible"
		elif str(row.acct_cls_flg or "").strip().upper() == "Y":
			reason = "Closed Account"
		else:
			opened_counts = True
			balance = float(row.month_end_balance or 0)
			if balance <= 0:
				reason = "Zero Balance"
			elif role == "BDE" and (
				row.coll_percent is None
				or float(row.coll_percent) <= bde_min_collection_pct
			):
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

		account_updates[row.name] = {
			"employee": employee_name,
			"employee_name": employee_doc.get("employee_name") if employee_doc else None,
			"eligibility_status": "Eligible" if eligible else "Not Eligible",
			"exclusion_reason": reason or None,
		}

		if employee_doc and role in _ALLOWED_CATEGORIES and opened_counts:
			entry = summary.setdefault(
				employee_name,
				{
					"employee_doc": employee_doc,
					"role": role,
					"counts": {},
					"eligible": 0,
					"demand_amount": 0.0,
					"collection_amount": 0.0,
				},
			)
			entry["counts"][category] = entry["counts"].get(category, 0) + 1
			if role == "BDE":
				entry["demand_amount"] += float(row.demand or 0)
				entry["collection_amount"] += float(row.month_end_balance or 0)
			if eligible:
				entry["eligible"] += 1

	if account_updates:
		frappe.db.bulk_update(
			"TA Account Data",
			account_updates,
			chunk_size=500,
			update_modified=False,
		)

	frappe.db.delete("TA Employee Statement", {"ta_month": ta_month})

	month_label = month_end.strftime("%b-%y")
	narration = "TA for month of {0}".format(month_label)
	link_lookups = {}

	def resolve_link(doctype, value):
		if doctype not in link_lookups:
			link_lookups[doctype] = _build_link_lookup(doctype)
		return _resolve_link_value(value, link_lookups[doctype])

	for employee_name, entry in summary.items():
		employee_doc = entry["employee_doc"]
		counts = entry["counts"]
		eligible_ac = entry["eligible"]
		role = entry["role"]
		if eligible_ac >= rule["min_eligible_accounts"]:
			raw_ta = min(
				Decimal(str(eligible_ac)) * Decimal(str(rule["per_account_rate"])),
				Decimal(str(rule["monthly_cap"])),
			)
			total_ta = _round_ta_amount(raw_ta, rule["round_ta_amount"])
		else:
			total_ta = 0

		demand_amount = entry["demand_amount"] if role == "BDE" else 0.0
		collection_amount = entry["collection_amount"] if role == "BDE" else 0.0
		collection_pct = (
			round((collection_amount / demand_amount) * 100, 2)
			if demand_amount
			else 0
		)
		credit_ac_no = employee_doc.get("bank_ac_no")
		frappe.get_doc(
			{
				"doctype": "TA Employee Statement",
				"ta_month": ta_month,
				"month_label": month_label,
				"employee": employee_name,
				"employee_code": employee_doc.get("employee_number"),
				"employee_name": employee_doc.get("employee_name"),
				"role": role,
				"zone": resolve_link("Zone", employee_doc.get("custom_zone")),
				"region": resolve_link("Region", employee_doc.get("custom_region")),
				"district": employee_doc.get("custom_district"),
				"branch": resolve_link(
					"Sahayog Branch", employee_doc.get("sahayog_branch")
				),
				"dd_ac": counts.get("DD", 0),
				"rd_ac": counts.get("RD", 0),
				"smbg_ac": counts.get("SMBG", 0),
				"total_ac": counts.get("DD", 0) + counts.get("RD", 0) + counts.get("SMBG", 0),
				"eligible_ac": eligible_ac,
				"demand_amount": demand_amount,
				"collection_amount": collection_amount,
				"collection_pct": collection_pct,
				"total_ta": total_ta,
				"status": "Payable" if total_ta > 0 else "Not Eligible",
				"credit_ac_no": credit_ac_no,
				"debit_ac_no": _build_debit_ac_no(
					credit_ac_no, rule["debit_ac_suffix"]
				),
				"cc_code": employee_doc.get("cost_code")
				or cost_code_map.get(employee_name)
				or cost_code_map.get(_numeric_code(employee_doc.get("employee_number"))),
				"narration": narration,
			}
		).insert(ignore_permissions=True)

	frappe.db.commit()
	return {"status": "success", "ta_month": ta_month, "employees": len(summary)}


@frappe.whitelist()
def submit_ta_summaries(ta_month):
	"""Submit all draft TA statements for the month.

	Submitted statements become visible to employees and Payable rows become
	eligible for TTUM export. Calculation is locked until they are cancelled.
	"""
	if not _can_process():
		frappe.throw(
			_("Only TA Manager / MIS User / System Manager can submit TA statements.")
		)

	parse_ta_month(ta_month)
	draft_names = frappe.get_all(
		"TA Employee Statement",
		filters={"ta_month": ta_month, "docstatus": 0},
		pluck="name",
		order_by="employee_code asc",
		limit_page_length=0,
	)
	if not draft_names:
		return {
			"status": "noop",
			"ta_month": ta_month,
			"submitted": 0,
			"payable": 0,
		}

	for name in draft_names:
		frappe.get_doc("TA Employee Statement", name).submit()

	frappe.db.commit()

	payable = frappe.db.count(
		"TA Employee Statement",
		{"ta_month": ta_month, "docstatus": 1, "status": "Payable"},
	)
	return {
		"status": "success",
		"ta_month": ta_month,
		"submitted": len(draft_names),
		"payable": payable,
	}


# Mark Paid flow is currently on hold.
# @frappe.whitelist()
# def mark_ta_paid(ta_month, paid_date=None):
# 	"""Mark all submitted Payable statements of a month as Paid."""
# 	if not _can_process():
# 		frappe.throw(
# 			_("Only TA Manager / MIS User / System Manager can mark TA as paid.")
# 		)
#
# 	parse_ta_month(ta_month)
# 	try:
# 		paid_on = getdate(paid_date) if paid_date else getdate(today())
# 	except Exception:
# 		frappe.throw(_("Invalid Paid Date: {0}").format(paid_date))
#
# 	rows = frappe.get_all(
# 		"TA Employee Statement",
# 		filters={"ta_month": ta_month, "status": "Payable", "docstatus": 1},
# 		fields=["name", "total_ta"],
# 		limit_page_length=0,
# 	)
# 	if not rows:
# 		return {
# 			"status": "noop",
# 			"ta_month": ta_month,
# 			"updated": 0,
# 			"total_amount": 0.0,
# 		}
#
# 	total_amount = 0.0
# 	for row in rows:
# 		frappe.db.set_value(
# 			"TA Employee Statement",
# 			row.name,
# 			{"status": "Paid", "paid_date": paid_on},
# 			update_modified=True,
# 		)
# 		total_amount += float(row.total_ta or 0)
#
# 	frappe.db.commit()
# 	return {
# 		"status": "success",
# 		"ta_month": ta_month,
# 		"updated": len(rows),
# 		"total_amount": round(total_amount, 2),
# 	}


@frappe.whitelist()
def export_ttum(ta_month):
	"""Download TTUM Excel (BRD format) for Payable/Paid employees of the month."""
	if not _can_process():
		frappe.throw(_("Only TA Manager / MIS User / System Manager can export TTUM."))

	_month_start, month_end = parse_ta_month(ta_month)
	rule = get_ta_rule_config()
	rows = frappe.get_all(
		"TA Employee Statement",
		filters={
			"ta_month": ta_month,
			"status": ["in", ["Payable", "Paid"]],
			"docstatus": 1,
		},
		fields=[
			"name",
			"employee",
			"employee_name",
			"month_label",
			"total_ta",
			"credit_ac_no",
			"debit_ac_no",
			"cc_code",
			"narration",
		],
		order_by="employee_code asc",
		limit_page_length=0,
	)
	if not rows:
		frappe.throw(
			_(
				"No submitted Payable/Paid TA records found for {0}. Submit calculated records first."
			).format(ta_month)
		)

	# Statements may have been calculated before bank details were synced from
	# ZingHR. Fill missing credit/debit account numbers from Employee master so
	# TTUM always carries the latest synced bank account.
	missing_bank_rows = [
		row
		for row in rows
		if row.employee and (not str(row.credit_ac_no or "").strip() or not str(row.debit_ac_no or "").strip())
	]
	if missing_bank_rows:
		employee_names = list({row.employee for row in missing_bank_rows})
		employee_banks = {
			emp.name: str(emp.bank_ac_no or "").strip()
			for emp in frappe.get_all(
				"Employee",
				filters={"name": ["in", employee_names]},
				fields=["name", "bank_ac_no"],
				limit_page_length=0,
			)
		}
		updated_statements = False
		for row in missing_bank_rows:
			credit_ac = str(row.credit_ac_no or "").strip() or employee_banks.get(row.employee, "")
			debit_ac = str(row.debit_ac_no or "").strip() or _build_debit_ac_no(
				credit_ac, rule["debit_ac_suffix"]
			)
			if credit_ac != str(row.credit_ac_no or "").strip() or debit_ac != str(row.debit_ac_no or "").strip():
				row.credit_ac_no = credit_ac
				row.debit_ac_no = debit_ac
				frappe.db.set_value(
					"TA Employee Statement",
					row.name,
					{"credit_ac_no": credit_ac, "debit_ac_no": debit_ac},
					update_modified=False,
				)
				updated_statements = True
		if updated_statements:
			frappe.db.commit()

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
	default_month_label = month_end.strftime("%b-%y")
	for index, row in enumerate(rows, start=1):
		credit_ac = str(row.credit_ac_no or "").strip()
		debit_ac = str(row.debit_ac_no or "").strip() or _build_debit_ac_no(
			credit_ac, rule["debit_ac_suffix"]
		)
		narration = row.narration or "TA for month of {0}".format(
			row.month_label or default_month_label
		)
		sheet.append(
			[
				index,
				debit_ac,
				credit_ac,
				row.employee_name,
				round(float(row.total_ta or 0), 2),
				narration,
				row.cc_code or "",
				rule["unit_type"],
			]
		)

	column_widths = {
		"A": 8,
		"B": 22,
		"C": 22,
		"D": 34,
		"E": 14,
		"F": 30,
		"G": 14,
		"H": 14,
	}
	for column, width in column_widths.items():
		sheet.column_dimensions[column].width = width

	buffer = BytesIO()
	workbook.save(buffer)

	frappe.response["type"] = "binary"
	frappe.response["filename"] = "TA_TTUM_{0}.xlsx".format(ta_month)
	frappe.response["filecontent"] = buffer.getvalue()
	frappe.response["content_type"] = (
		"application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
	)
