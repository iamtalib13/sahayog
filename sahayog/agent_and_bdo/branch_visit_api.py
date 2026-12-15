# Copyright (c) 2026, Sahayog and contributors
# For license information, please see license.txt
#
# Branch Visit Report — backend API (frontend: sahayog/www/training.html).
# Kept intentionally small: one parent DocType + one generic checklist table,
# with the paper form defined in branch_visit_spec.py.

import json

import frappe
from frappe import _
from frappe.utils import getdate, nowdate

from sahayog.agent_and_bdo.branch_visit_spec import (
	BRANCH_RATINGS,
	DIVISIONS,
	FOLLOW_UPS,
	PURPOSES,
	RATINGS,
	build_sections,
	canon_geo,
	division_choices,
	get_spec,
	seed_details,
)

DOC = "Branch Visit Report"

ADMIN_ROLES = {"Administrator", "System Manager", "L&D Admin"}
VIEWER_ROLES = {"L&D Viewer"}
TRAINER_ROLES = {"Trainer", "Trainer Head"}
EDITOR_ROLES = ADMIN_ROLES | TRAINER_ROLES
ALL_VIEW_ROLES = EDITOR_ROLES | VIEWER_ROLES
# Full visibility (every report) — L&D team only. Trainers are scoped.
FULL_VISIBILITY_ROLES = ADMIN_ROLES | VIEWER_ROLES

LEADERSHIP_DESIGNATIONS = {
	"Cluster Head",
	"Regional Head (RH)",
	"Zonal Head (ZH)",
	"Regional Head",
	"Zonal Head",
	"Cluster Operations Manager",
	"Regional Operations Manager",
}

PARENT_SCALARS = (
	"division",
	"branch",
	"trainer",
	"visit_from_date",
	"visit_to_date",
	"purpose",
	"overall_rating",
	"branch_rating",
	"follow_up_status",
	"next_review_date",
	"training_requirements",
	"trainer_recommendation",
)


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------
def _roles(user=None):
	return set(frappe.get_roles(user or frappe.session.user))


def _is_guest(user=None):
	return (user or frappe.session.user) == "Guest"


def _my_employee(user=None):
	user = user or frappe.session.user
	if user == "Guest":
		return None
	return frappe.db.get_value(
		"Employee",
		{"user_id": user},
		["name", "employee_name", "designation", "custom_zone", "custom_region"],
		as_dict=True,
	)


def _require_user():
	if _is_guest():
		frappe.throw(_("Please login to access Branch Visit Reports."), frappe.PermissionError)


def _can_edit_doc(doc, roles, user):
	if user == "Administrator" or roles & ADMIN_ROLES:
		return True
	if doc.status == "Submitted":
		return False
	if doc.owner == user:
		return True
	emp = _my_employee(user)
	return bool(emp and doc.trainer == emp.get("name"))


def _date_str(value):
	return str(value) if value else ""


def _serialize(doc):
	return {
		"name": doc.name,
		"owner": doc.owner,
		"division": doc.division,
		"branch": doc.branch,
		"branch_name": doc.branch_name,
		"branch_code": doc.branch_code,
		"district": doc.district,
		"zone": doc.zone,
		"region": doc.region,
		"branch_manager": doc.branch_manager,
		"trainer": doc.trainer,
		"trainer_name": doc.trainer_name,
		"visit_from_date": _date_str(doc.visit_from_date),
		"visit_to_date": _date_str(doc.visit_to_date),
		"purpose": doc.purpose,
		"status": doc.status,
		"overall_rating": doc.overall_rating,
		"branch_rating": doc.branch_rating,
		"follow_up_status": doc.follow_up_status,
		"next_review_date": _date_str(doc.next_review_date),
		"training_requirements": doc.training_requirements,
		"trainer_recommendation": doc.trainer_recommendation,
		"details": [
			{
				"section": r.section,
				"label": r.label,
				"value": r.value,
				"status": r.status,
				"responsible": r.responsible,
				"row_date": _date_str(r.row_date),
				"remarks": r.remarks,
			}
			for r in doc.details or []
		],
		"staff": [
			{
				"employee_name": r.employee_name,
				"designation": r.designation,
				"tenure": r.tenure,
				"key_strength": r.key_strength,
				"training_required": r.training_required,
			}
			for r in doc.staff or []
		],
		"center_visits": [
			{
				"activity_type": r.activity_type,
				"center_name": r.center_name,
				"clients": r.clients,
				"as_per_process": r.as_per_process,
				"remarks": r.remarks,
			}
			for r in doc.center_visits or []
		],
	}


# ---------------------------------------------------------------------------
# bootstrap / metadata
# ---------------------------------------------------------------------------
@frappe.whitelist()
def get_bootstrap():
	_require_user()
	roles = _roles()
	emp = _my_employee()

	branch_filters = {}
	if frappe.db.has_column("Sahayog Branch", "disabled"):
		branch_filters["disabled"] = ["!=", 1]
	branches = frappe.get_all(
		"Sahayog Branch",
		filters=branch_filters or None,
		fields=["name", "branch", "sol_id", "district", "zone", "region"],
		order_by="branch asc",
		limit_page_length=0,
	)

	return {
		"divisions": division_choices(),
		"purposes": list(PURPOSES),
		"ratings": list(RATINGS),
		"branch_ratings": list(BRANCH_RATINGS),
		"follow_ups": list(FOLLOW_UPS),
		"zones": sorted({canon_geo(b.get("zone")) for b in branches if canon_geo(b.get("zone"))}),
		"regions": sorted(
			{canon_geo(b.get("region")) for b in branches if canon_geo(b.get("region"))}
		),
		"branches": branches,
		"employee": {
			"name": emp.get("name") if emp else None,
			"employee_name": emp.get("employee_name") if emp else None,
		},
		"can_edit": bool(roles & EDITOR_ROLES),
		"can_view": bool(roles & ALL_VIEW_ROLES),
	}


@frappe.whitelist()
def get_form_spec(division):
	_require_user()
	if division not in DIVISIONS:
		frappe.throw(_("Invalid division."))
	return get_spec(division)


@frappe.whitelist()
def search_employees(txt=None):
	_require_user()
	txt = (txt or "").strip()
	filters = [["status", "=", "Active"]] if frappe.db.has_column("Employee", "status") else []
	or_filters = None
	if txt:
		like = f"%{txt}%"
		or_filters = [["name", "like", like], ["employee_name", "like", like]]
	return frappe.get_all(
		"Employee",
		filters=filters,
		or_filters=or_filters,
		fields=["name", "employee_name", "designation"],
		order_by="employee_name asc",
		limit_page_length=20,
	)


# ---------------------------------------------------------------------------
# CRUD
# ---------------------------------------------------------------------------
@frappe.whitelist()
def get_report(name):
	_require_user()
	doc = frappe.get_doc(DOC, name)
	if not frappe.has_permission(DOC, "read", doc=doc):
		frappe.throw(_("Not permitted to view this Branch Visit Report."), frappe.PermissionError)
	return _serialize(doc)


def _apply_rows(doc, data):
	if "details" in data:
		doc.set(
			"details",
			[
				{
					"section": (row.get("section") or "").strip(),
					"label": (row.get("label") or "").strip(),
					"value": row.get("value"),
					"status": row.get("status"),
					"responsible": row.get("responsible"),
					"row_date": row.get("row_date") or None,
					"remarks": row.get("remarks"),
				}
				for row in (data.get("details") or [])
			],
		)

	if "staff" in data:
		doc.set(
			"staff",
			[
				{
					"employee_name": row.get("employee_name"),
					"designation": row.get("designation"),
					"tenure": row.get("tenure"),
					"key_strength": row.get("key_strength"),
					"training_required": row.get("training_required"),
				}
				for row in (data.get("staff") or [])
			],
		)

	if "center_visits" in data:
		doc.set(
			"center_visits",
			[
				{
					"activity_type": row.get("activity_type"),
					"center_name": row.get("center_name"),
					"clients": row.get("clients"),
					"as_per_process": row.get("as_per_process"),
					"remarks": row.get("remarks"),
				}
				for row in (data.get("center_visits") or [])
			],
		)


@frappe.whitelist()
def save_report(payload):
	_require_user()
	data = frappe.parse_json(payload) if isinstance(payload, str) else (payload or {})
	user = frappe.session.user
	roles = _roles()

	name = (data.get("name") or "").strip()
	if name:
		doc = frappe.get_doc(DOC, name)
		if not _can_edit_doc(doc, roles, user):
			frappe.throw(
				_("You cannot edit this Branch Visit Report."),
				frappe.PermissionError,
			)
	else:
		if not roles & EDITOR_ROLES:
			frappe.throw(
				_("Only trainers / L&D can create Branch Visit Reports."),
				frappe.PermissionError,
			)
		doc = frappe.new_doc(DOC)

	for field in PARENT_SCALARS:
		if field in data:
			doc.set(field, data.get(field))

	if "status" in data:
		doc.status = "Submitted" if data.get("status") == "Submitted" else "Draft"

	if not doc.trainer:
		emp = _my_employee(user)
		doc.trainer = emp.get("name") if emp else None

	_apply_rows(doc, data)

	if doc.is_new() and not doc.details:
		doc.set("details", seed_details(doc.division))

	doc.save(ignore_permissions=True)
	return {"name": doc.name, "status": doc.status}


def _list_filters(
	division=None,
	zone=None,
	region=None,
	branch=None,
	trainer=None,
	from_date=None,
	to_date=None,
	rating=None,
	follow_up=None,
	status=None,
	**_ignored,
):
	filters = []
	if division:
		filters.append([DOC, "division", "=", division])
	if zone:
		filters.append([DOC, "zone", "=", zone])
	if region:
		filters.append([DOC, "region", "=", region])
	if branch:
		filters.append([DOC, "branch", "=", branch])
	if trainer:
		filters.append([DOC, "trainer", "=", trainer])
	if from_date:
		filters.append([DOC, "visit_from_date", ">=", from_date])
	if to_date:
		filters.append([DOC, "visit_from_date", "<=", to_date])
	if rating:
		filters.append([DOC, "overall_rating", "=", rating])
	if follow_up:
		filters.append([DOC, "follow_up_status", "=", follow_up])
	if status:
		filters.append([DOC, "status", "=", status])
	return filters


@frappe.whitelist()
def list_reports(**kwargs):
	_require_user()
	rows = frappe.get_list(
		DOC,
		filters=_list_filters(**kwargs),
		fields=[
			"name",
			"owner",
			"division",
			"branch",
			"branch_name",
			"branch_code",
			"zone",
			"region",
			"trainer",
			"trainer_name",
			"visit_from_date",
			"visit_to_date",
			"purpose",
			"status",
			"overall_rating",
			"branch_rating",
			"follow_up_status",
			"next_review_date",
			"modified",
		],
		order_by="visit_from_date desc, modified desc",
		limit_page_length=500,
	)
	return {"rows": rows, "total": len(rows)}


# ---------------------------------------------------------------------------
# Excel export (single report, full detail)
# ---------------------------------------------------------------------------
@frappe.whitelist()
def export_report(name):
	_require_user()
	try:
		from openpyxl import Workbook
	except Exception:
		frappe.throw(_("Excel export is not available right now."))

	doc = frappe.get_doc(DOC, name)
	if not frappe.has_permission(DOC, "read", doc=doc):
		frappe.throw(
			_("Not permitted to export this Branch Visit Report."),
			frappe.PermissionError,
		)

	wb = Workbook()

	# Sheet 1: report summary (key-value)
	ws = wb.active
	ws.title = "Visit Report"
	ws.append(["Field", "Detail"])
	for key, value in [
		("Report No.", doc.name),
		("Division", doc.division),
		("Branch Name", doc.branch_name or doc.branch),
		("Branch Code", doc.branch_code),
		("District", doc.district),
		("Zone", doc.zone),
		("Region", doc.region),
		("Branch Manager", doc.branch_manager),
		("Trainer", doc.trainer_name or doc.trainer),
		("Visit From", _date_str(doc.visit_from_date)),
		("Visit To", _date_str(doc.visit_to_date)),
		("Purpose of Visit", doc.purpose),
		("Status", doc.status),
		("Overall Rating", doc.overall_rating),
		("Branch Rating", doc.branch_rating),
		("Follow-up Status", doc.follow_up_status),
		("Next Review Date", _date_str(doc.next_review_date)),
		("Training Requirements", doc.training_requirements),
		("Trainer Recommendation", doc.trainer_recommendation),
	]:
		ws.append([key, value or ""])
	ws.column_dimensions["A"].width = 24
	ws.column_dimensions["B"].width = 52
	ws.freeze_panes = "A2"

	# Sheet 2: full checklist (spec sections + saved rows, form order)
	ws2 = wb.create_sheet("Checklist")
	ws2.append(
		["Section", "Particulars", "Value / Current Status", "Status / Rating", "Responsible / Target", "Date", "Remarks"]
	)
	for sec in build_sections(doc):
		for row in sec.get("rows") or []:
			ws2.append(
				[
					sec.get("title"),
					row.get("label") or "",
					row.get("value") or "",
					row.get("status") or "",
					row.get("responsible") or "",
					_date_str(row.get("row_date")),
					row.get("remarks") or "",
				]
			)
	for col, width in zip("ABCDEFG", [36, 54, 24, 18, 22, 12, 38]):
		ws2.column_dimensions[col].width = width
	ws2.freeze_panes = "A2"

	# Sheet 3: staff (JLL manpower) — only when present
	if doc.staff:
		ws3 = wb.create_sheet("Staff")
		ws3.append(["Employee Name", "Designation", "Tenure", "Key Strength", "Training Required"])
		for r in doc.staff:
			ws3.append(
				[r.employee_name or "", r.designation or "", r.tenure or "", r.key_strength or "", r.training_required or ""]
			)
		for col, width in zip("ABCDE", [24, 20, 14, 32, 32]):
			ws3.column_dimensions[col].width = width
		ws3.freeze_panes = "A2"

	# Sheet 4: center visits (JLL field visits) — only when present
	if doc.center_visits:
		ws4 = wb.create_sheet("Center Visits")
		ws4.append(["Activity", "Center Name / ID", "Total / Present Client", "As Per Process", "Remarks"])
		for r in doc.center_visits:
			ws4.append(
				[r.activity_type or "", r.center_name or "", r.clients or "", r.as_per_process or "", r.remarks or ""]
			)
		for col, width in zip("ABCDE", [26, 24, 20, 16, 38]):
			ws4.column_dimensions[col].width = width
		ws4.freeze_panes = "A2"

	from io import BytesIO

	from frappe.utils.file_manager import save_file

	buffer = BytesIO()
	wb.save(buffer)
	fname = doc.name + ".xlsx"
	file_doc = save_file(fname, buffer.getvalue(), None, None, is_private=0)
	return {"file_url": file_doc.file_url, "file_name": file_doc.file_name}


# ---------------------------------------------------------------------------
# permissions (registered in hooks.py)
# ---------------------------------------------------------------------------
def get_report_permission_query(user=None, doctype=None):
	"""List visibility: L&D / admin see all; trainers see their own reports;
	Branch Managers see their branch; Regional/Zonal heads see their area."""
	user = user or frappe.session.user
	if _is_guest(user):
		return "1=0"
	roles = _roles(user)
	if user == "Administrator" or roles & FULL_VISIBILITY_ROLES:
		return ""

	t = "`tabBranch Visit Report`"
	conds = [f"{t}.owner = {frappe.db.escape(user)}"]

	emp = _my_employee(user)
	if emp:
		conds.append(f"{t}.trainer = {frappe.db.escape(emp['name'])}")
		employee_name = (emp.get("employee_name") or "").strip()
		if employee_name:
			conds.append(f"{t}.branch_manager = {frappe.db.escape(employee_name)}")
		if (emp.get("designation") or "") in LEADERSHIP_DESIGNATIONS:
			region = canon_geo(emp.get("custom_region"))
			zone = canon_geo(emp.get("custom_zone"))
			if region:
				conds.append(
					f"replace(lower({t}.region), ' ', '') = {frappe.db.escape(region.lower())}"
				)
			if zone:
				conds.append(
					f"replace(lower({t}.zone), ' ', '') = {frappe.db.escape(zone.lower())}"
				)

	return "(" + " or ".join(conds) + ")"


def has_report_permission(doc, ptype=None, user=None):
	if ptype not in (None, "read"):
		return None
	user = user or frappe.session.user
	if _is_guest(user):
		return False
	roles = _roles(user)
	if user == "Administrator" or roles & FULL_VISIBILITY_ROLES:
		return True

	def _get(fieldname):
		return doc.get(fieldname) if hasattr(doc, "get") else getattr(doc, fieldname, None)

	if _get("owner") == user:
		return True

	emp = _my_employee(user)
	if not emp:
		return False
	if _get("trainer") == emp.get("name"):
		return True
	employee_name = (emp.get("employee_name") or "").strip()
	if employee_name and (_get("branch_manager") or "").strip() == employee_name:
		return True
	if (emp.get("designation") or "") in LEADERSHIP_DESIGNATIONS:
		region = canon_geo(emp.get("custom_region"))
		zone = canon_geo(emp.get("custom_zone"))
		if region and canon_geo(_get("region")) == region:
			return True
		if zone and canon_geo(_get("zone")) == zone:
			return True
	return False
