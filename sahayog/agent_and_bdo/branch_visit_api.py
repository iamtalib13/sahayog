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
	DIVISIONS,
	FOLLOW_UPS,
	PURPOSES,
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
MANAGER_ROLES = {"L&D Manager"}
EDITOR_ROLES = ADMIN_ROLES | TRAINER_ROLES | MANAGER_ROLES
ALL_VIEW_ROLES = EDITOR_ROLES | VIEWER_ROLES
# Full visibility (every report) — L&D team only. Trainers and L&D Managers
# are scoped (managers to their reportees at all hierarchy levels).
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
	"branch_manager",
	"trainer",
	"visit_from_date",
	"visit_to_date",
	"purpose",
	"follow_up_status",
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


def _reportee_tree_ids(user=None):
	"""All reportees under the user's employee (all levels, any status), cycle-safe."""
	user = user or frappe.session.user
	emp = _my_employee(user)
	if not emp:
		return []
	root = emp.get("name")
	if not root:
		return []
	rows = frappe.db.get_all(
		"Employee", fields=["name", "reports_to"], limit_page_length=0
	)
	children = {}
	for r in rows:
		if r.reports_to:
			children.setdefault(r.reports_to, []).append(r.name)
	seen = {root}
	out = []
	stack = list(children.get(root, []))
	while stack:
		eid = stack.pop()
		if eid in seen:
			continue
		seen.add(eid)
		out.append(eid)
		stack.extend(children.get(eid, []))
	return out


def _manager_team_scope(user=None):
	"""Cached ids / names / user_ids of an L&D Manager's reportees."""
	user = user or frappe.session.user
	cache_key = "_bv_manager_team_scope_" + str(user)
	if hasattr(frappe.local, cache_key):
		return getattr(frappe.local, cache_key)
	ids = _reportee_tree_ids(user)
	names = []
	user_ids = []
	if ids:
		rows = frappe.db.get_all(
			"Employee",
			filters={"name": ["in", ids]},
			fields=["name", "employee_name", "user_id"],
			limit_page_length=0,
		)
		for r in rows:
			if r.employee_name and r.employee_name not in names:
				names.append(r.employee_name)
			if r.user_id and r.user_id not in user_ids:
				user_ids.append(r.user_id)
	scope = {
		"ids": list(ids),
		"names": names,
		"user_ids": user_ids,
		"keys": list(dict.fromkeys(list(ids) + names)),
	}
	setattr(frappe.local, cache_key, scope)
	return scope


def _manager_can_view_report(user, trainer, trainer_name=None, owner=None):
	"""L&D Manager visibility: own reports + reportee-created/trainer reports."""
	if owner and owner == user:
		return True
	scope = _manager_team_scope(user)
	keys = set(scope.get("keys") or [])
	user_ids = set(scope.get("user_ids") or [])
	if not keys and not user_ids:
		return False
	return bool(
		(owner and owner in user_ids)
		or (trainer and trainer in keys)
		or (trainer_name and trainer_name in keys)
	)


def _can_edit_doc(doc, roles, user):
	if user == "Administrator" or roles & ADMIN_ROLES:
		return True
	if roles & MANAGER_ROLES:
		if doc.owner == user:
			return True
		return _manager_can_view_report(
			user, doc.get("trainer"), doc.get("trainer_name"), doc.get("owner")
		)
	if doc.status == "Submitted":
		return False
	if doc.owner == user:
		return True
	emp = _my_employee(user)
	return bool(emp and doc.trainer == emp.get("name"))


def _date_str(value):
	return str(value) if value else ""


def _derive_follow_up(rec):
	# Safety net for docs saved before the auto follow-up logic existed.
	fu = rec.get("follow_up_status")
	if fu:
		return fu
	return "Closed" if rec.get("status") == "Submitted" else "Open"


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
		"follow_up_status": _derive_follow_up(doc),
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

	bm_exact, bm_jll, bm_sr, bm_jll_any = {}, {}, {}, {}
	for emp in frappe.get_all(
		"Employee",
		filters={"designation": ["like", "%BRANCH MANAGER%"]},
		fields=["sol_id", "designation", "employee_name"],
		limit_page_length=0,
	):
		if not emp.sol_id or not emp.employee_name:
			continue
		ds = (emp.designation or "").strip()
		if ds == "BRANCH MANAGER":
			bm_exact.setdefault(emp.sol_id, emp.employee_name)
		elif ds == "BRANCH MANAGER JLL":
			bm_jll.setdefault(emp.sol_id, emp.employee_name)
		elif ds == "Sr. Branch Manager":
			bm_sr.setdefault(emp.sol_id, emp.employee_name)
		if "JLL" in ds.upper():
			bm_jll_any.setdefault(emp.sol_id, emp.employee_name)
	for b in branches:
		sol = b.get("sol_id") or b.get("name")
		rbb_name = bm_exact.get(sol) or bm_sr.get(sol) or ""
		jll_name = bm_jll.get(sol) or bm_jll_any.get(sol) or ""
		b["branch_manager_rbb"] = rbb_name
		b["branch_manager_jll"] = jll_name
		b["branch_manager"] = rbb_name or jll_name

	hc_where = "sol_id is not null and sol_id != ''"
	if frappe.db.has_column("Employee", "status"):
		hc_where += " and status = 'Active'"
	has_div_col = frappe.db.has_column("Employee", "custom_division")
	div_expr = "coalesce(custom_division, '')" if has_div_col else "''"
	hc_raw = {}
	for r in frappe.db.sql(
		f"select sol_id, {div_expr} as divn, count(*) as c from tabEmployee where {hc_where} group by sol_id, divn",
		as_dict=True,
	):
		hc_raw.setdefault(r.sol_id, {})[r.divn or ""] = r.c
	for b in branches:
		raw = hc_raw.get(b.get("sol_id") or b.get("name"), {})
		if has_div_col:
			eff = {d: c for d, c in raw.items() if d}
			for d in ("JLL", "Retail Branch Banking"):
				eff.setdefault(d, 0)
		else:
			total = raw.get("", 0)
			eff = {"JLL": total, "Retail Branch Banking": total}
		b["head_count_by_division"] = eff
	for b in branches:
		b["zone"] = canon_geo(b.get("zone"))
		b["region"] = canon_geo(b.get("region"))

	return {
		"divisions": division_choices(),
		"purposes": list(PURPOSES),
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


def _tenure_months(doj, visit):
	d = getdate(doj) if doj else None
	if not d or d > visit:
		return None
	m = (visit.year - d.year) * 12 + (visit.month - d.month)
	if visit.day < d.day:
		m -= 1
	return m


def _fmt_tenure(months):
	if months is None:
		return ""
	yrs, mos = divmod(months, 12)
	if yrs and mos:
		return f"{yrs} yrs {mos} mos"
	if yrs:
		return f"{yrs} yrs"
	return f"{mos} mos"


def compute_team_vintage(sol_id, visit_date=None):
	"""Team Vintage values (BM/BOM/BCM/Overall) from Employee date_of_joining."""
	if not sol_id:
		return {}
	visit = getdate(visit_date) if visit_date else getdate(nowdate())

	def months_between(doj):
		return _tenure_months(doj, visit)

	fmt = _fmt_tenure

	def find_emp(designations):
		for ds in designations:
			row = frappe.db.get_value(
				"Employee",
				{"sol_id": sol_id, "designation": ds},
				["name", "date_of_joining"],
				as_dict=True,
			)
			if row:
				return row
		return None

	out = {}
	found = {}
	for label, designations in (
		("BM", ["BRANCH MANAGER", "BRANCH MANAGER JLL", "Sr. Branch Manager"]),
		("BOM", ["Branch Operation Manager"]),
		("BCM", ["Branch Credit Manager", "Credit Manager", "Team Leader"]),
	):
		emp = find_emp(designations)
		found[label] = emp
		if emp:
			out[label] = fmt(months_between(emp.date_of_joining))

	exclude = {e["name"] for e in found.values() if e}
	months = []
	for e in frappe.get_all(
		"Employee",
		filters={"sol_id": sol_id},
		fields=["name", "date_of_joining"],
		limit_page_length=0,
	):
		if e.name in exclude:
			continue
		m = months_between(e.date_of_joining)
		if m is not None:
			months.append(m)
	if months:
		out["Overall Vintage of Other Resources"] = fmt(round(sum(months) / len(months)))
	return out


@frappe.whitelist()
def get_team_vintage(branch, visit_from_date=None):
	_require_user()
	return compute_team_vintage(branch, visit_from_date)


@frappe.whitelist()
def get_branch_staff(branch, division=None, visit_from_date=None):
	"""Active employees of a branch+division with computed tenure (for JLL Sec 3 auto-fill)."""
	_require_user()
	if not branch:
		return []
	visit = getdate(visit_from_date) if visit_from_date else getdate(nowdate())
	filters = {"sol_id": branch}
	if frappe.db.has_column("Employee", "status"):
		filters["status"] = "Active"
	if division and frappe.db.has_column("Employee", "custom_division"):
		filters["custom_division"] = division
	emps = frappe.get_all(
		"Employee",
		filters=filters,
		fields=["employee_name", "designation", "date_of_joining"],
		order_by="employee_name asc",
		limit_page_length=0,
	)
	return [
		{
			"employee_name": e.employee_name or "",
			"designation": e.designation or "",
			"tenure": _fmt_tenure(_tenure_months(e.date_of_joining, visit)),
		}
		for e in emps
	]


@frappe.whitelist()
def get_new_joiners_count(branch, division=None, visit_from_date=None):
	"""New Joiners: branch+division employees who joined in the 30 days up to the visit date."""
	_require_user()
	if not branch:
		return {"new_joiners": 0}
	from datetime import timedelta

	visit = getdate(visit_from_date) if visit_from_date else getdate(nowdate())
	from_date = visit - timedelta(days=30)
	filters = [
		["sol_id", "=", branch],
		["date_of_joining", ">=", str(from_date)],
		["date_of_joining", "<=", str(visit)],
	]
	if frappe.db.has_column("Employee", "status"):
		filters.append(["status", "=", "Active"])
	if division and frappe.db.has_column("Employee", "custom_division"):
		filters.append(["custom_division", "=", division])
	return {"new_joiners": frappe.db.count("Employee", filters)}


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
			"follow_up_status",
			"modified",
		],
		order_by="visit_from_date desc, modified desc",
		limit_page_length=500,
	)
	for row in rows:
		row["follow_up_status"] = _derive_follow_up(row)
	return {"rows": rows, "total": len(rows)}

# ---------------------------------------------------------------------------
# Excel export (single report, mirrors the print format)
# ---------------------------------------------------------------------------
@frappe.whitelist()
def export_report(name):
	_require_user()
	try:
		from openpyxl import Workbook
		from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
	except Exception:
		frappe.throw(_("Excel export is not available right now."))

	doc = frappe.get_doc(DOC, name)
	if not frappe.has_permission(DOC, "read", doc=doc):
		frappe.throw(
			_("Not permitted to export this Branch Visit Report."),
			frappe.PermissionError,
		)

	def fmt_date(value):
		if not value:
			return ""
		if hasattr(value, "strftime"):
			return value.strftime("%d-%m-%Y")
		return str(value)

	HDR = {
		"value": "Value / Current Status",
		"status": "Status / Rating",
		"responsible": "Responsible",
		"row_date": "Date",
		"remarks": "Remarks",
	}
	thin = Side(style="thin", color="B7C3D6")
	border = Border(left=thin, right=thin, top=thin, bottom=thin)
	title_fill = PatternFill("solid", fgColor="1F3864")
	head_fill = PatternFill("solid", fgColor="EEF2F9")

	wb = Workbook()
	ws = wb.active
	ws.title = "Branch Visit Report"
	for col, width in zip("ABCDEF", [34, 26, 20, 24, 14, 38]):
		ws.column_dimensions[col].width = width

	def put(row, col, value, bold=False, fill=None):
		cell = ws.cell(row=row, column=col, value=value)
		cell.border = border
		cell.alignment = Alignment(vertical="center", wrap_text=True)
		if bold or fill:
			cell.font = Font(bold=bold, size=11)
		if fill:
			cell.fill = fill
		return cell

	r = 1
	ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=6)
	c = ws.cell(row=r, column=1, value="BRANCH VISIT REPORT")
	c.font = Font(bold=True, size=15, color="1F3864")
	r += 1
	ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=6)
	ws.cell(row=r, column=1, value=doc.division or "").font = Font(bold=True, size=11, color="1F3864")
	r += 2

	visit_date = fmt_date(doc.visit_from_date)
	if doc.visit_to_date and doc.visit_to_date != doc.visit_from_date:
		visit_date += " to " + fmt_date(doc.visit_to_date)
	for row in [
		("Branch Name", doc.branch_name or doc.branch or "", "Branch Code", doc.branch_code or ""),
		("District", doc.district or "", "Region / Zone", "{} / {}".format(doc.region or "", doc.zone or "")),
		("Branch Manager", doc.branch_manager or "", "Trainer", doc.trainer_name or doc.trainer or ""),
		("Visit Date", visit_date, "Purpose of Visit", doc.purpose or ""),
		("Report No.", doc.name, "Status", doc.status or ""),
	]:
		put(r, 1, row[0], bold=True, fill=head_fill)
		put(r, 2, row[1])
		if len(row) > 2:
			put(r, 3, row[2], bold=True, fill=head_fill)
			put(r, 4, row[3])
		r += 1
	r += 1

	def section_title(title, ncols):
		nonlocal r
		ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=ncols)
		c = ws.cell(row=r, column=1, value=title)
		c.font = Font(bold=True, size=11, color="FFFFFF")
		c.fill = title_fill
		r += 1

	def grid(headers, rows):
		nonlocal r
		for ci, h in enumerate(headers, start=1):
			put(r, ci, h, bold=True, fill=head_fill)
		r += 1
		if rows:
			for row in rows:
				for ci, v in enumerate(row, start=1):
					put(r, ci, v)
				r += 1
		else:
			ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=len(headers))
			c = ws.cell(row=r, column=1, value="Not recorded")
			c.border = border
			c.font = Font(italic=True, color="888888")
			r += 1
		r += 1

	for sec in build_sections(doc):
		fields = [f for f in sec.get("fields") or [] if f != "label"]
		headers = ["Parameter" if "label" in (sec.get("fields") or []) else "Particulars"] + [
			HDR.get(f, f) for f in fields
		]
		section_title(sec.get("title") or "", len(headers))
		rows = []
		for row in sec.get("rows") or []:
			vals = [row.get("label") or ""]
			for f in fields:
				v = row.get(f)
				vals.append(fmt_date(v) if f == "row_date" else (v or ""))
			rows.append(vals)
		grid(headers, rows)

		if (sec.get("title") or "").startswith("3."):
			if doc.staff:
				section_title("Employee / Manpower Status", 5)
				grid(
					["Employee Name", "Designation", "Tenure", "Key Strength", "Training Required"],
					[
						[x.employee_name or "", x.designation or "", x.tenure or "", x.key_strength or "", x.training_required or ""]
						for x in doc.staff
					],
				)
			if doc.center_visits:
				section_title("Center / Field Visit Observation", 5)
				grid(
					["Activity", "Center Name / ID", "Total / Present Client", "As Per Process", "Observation"],
					[
						[x.activity_type or "", x.center_name or "", x.clients or "", x.as_per_process or "", x.remarks or ""]
						for x in doc.center_visits
					],
				)

	section_title("Training Requirement & Recommendation", 2)
	for label, value in [
		("Training Requirements", doc.training_requirements or ""),
		("Recommendation by the Trainer", doc.trainer_recommendation or ""),
	]:
		put(r, 1, label, bold=True, fill=head_fill)
		ws.merge_cells(start_row=r, start_column=2, end_row=r, end_column=6)
		c = ws.cell(row=r, column=2, value=value)
		c.border = border
		c.alignment = Alignment(vertical="center", wrap_text=True)
		r += 1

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

	if roles & MANAGER_ROLES:
		scope = _manager_team_scope(user)
		keys = scope.get("keys") or []
		user_ids = scope.get("user_ids") or []
		if keys:
			escaped = ", ".join(frappe.db.escape(k) for k in keys)
			conds.append(f"{t}.trainer in ({escaped})")
			conds.append(f"{t}.trainer_name in ({escaped})")
		if user_ids:
			escaped_users = ", ".join(frappe.db.escape(u) for u in user_ids)
			conds.append(f"{t}.owner in ({escaped_users})")
		return "(" + " or ".join(conds) + ")"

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

	if roles & MANAGER_ROLES:
		return _manager_can_view_report(
			user, _get("trainer"), _get("trainer_name"), _get("owner")
		)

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
