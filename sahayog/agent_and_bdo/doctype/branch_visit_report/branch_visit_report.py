# Copyright (c) 2026, Sahayog and contributors
# For license information, please see license.txt

from datetime import timedelta

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import getdate, nowdate

from sahayog.agent_and_bdo.branch_visit_spec import canon_geo, seed_details


class BranchVisitReport(Document):
	def get_sections(self):
		"""Form sections for print / export (spec merged with saved rows)."""
		from sahayog.agent_and_bdo.branch_visit_spec import build_sections

		return build_sections(self)

	def before_insert(self):
		if self.status not in ("Draft", "Submitted"):
			self.status = "Draft"
		if not self.details:
			self.set("details", seed_details(self.division))

	def validate(self):
		self.set_branch_details()
		self.validate_division_change()
		self.validate_dates()
		self.set_branch_manager()
		self.set_trainer_name()
		self.set_team_vintage()
		self.set_head_count()
		self.set_staff_auto()
		if self.status not in ("Draft", "Submitted"):
			self.status = "Draft"
		self.set_follow_up_status()
		if self.status == "Submitted":
			self.validate_submission()

	def set_team_vintage(self):
		# RBB Team Vintage auto-fill (see branch_visit_api.compute_team_vintage).
		# Only empty rows are filled — typed values are never overwritten.
		if self.division != "Retail Branch Banking" or not self.branch_code:
			return
		rows = {r.label: r for r in self.details or [] if r.section == "Team Vintage"}
		if not rows:
			return
		from sahayog.agent_and_bdo.branch_visit_api import compute_team_vintage

		values = compute_team_vintage(self.branch_code, self.visit_from_date)
		for label, row in rows.items():
			if values.get(label) and not (row.value or "").strip():
				row.value = values[label]

	def set_head_count(self):
		# JLL Sec 3 auto counts: branch + report-division employees (Active).
		# Actual Head Count = total matched; New Joiners = joined in the
		# 30 days up to the visit date. Only empty rows are filled.
		if not self.branch_code:
			return
		targets = {
			r.label: r
			for r in self.details or []
			if r.section == "3. Employee / Manpower Status"
			and r.label in ("Actual Head Count (EMP)", "New Joiners")
		}
		if not targets:
			return
		filters = {"sol_id": self.branch_code}
		if frappe.db.has_column("Employee", "status"):
			filters["status"] = "Active"
		has_div = frappe.db.has_column("Employee", "custom_division")
		fields = ["date_of_joining"]
		if has_div:
			fields.append("custom_division")
		emps = frappe.get_all(
			"Employee", filters=filters, fields=fields, limit_page_length=0
		)
		matched = []
		for e in emps:
			div = (e.custom_division or "").strip() if has_div else ""
			if not has_div or div == self.division:
				matched.append(e)

		row = targets.get("Actual Head Count (EMP)")
		if row and not (row.value or "").strip():
			row.value = str(len(matched))

		row = targets.get("New Joiners")
		if row and not (row.value or "").strip():
			visit = getdate(self.visit_from_date) if self.visit_from_date else getdate(nowdate())
			from_date = visit - timedelta(days=30)
			count = 0
			for e in matched:
				d = getdate(e.date_of_joining) if e.date_of_joining else None
				if d and from_date <= d <= visit:
					count += 1
			row.value = str(count)

	def set_staff_auto(self):
		# JLL Sec 3: pre-fill staff table from Employee master when empty.
		if self.division != "JLL" or not self.branch_code or self.staff:
			return
		from sahayog.agent_and_bdo.branch_visit_api import get_branch_staff

		for r in get_branch_staff(self.branch_code, self.division, self.visit_from_date):
			self.append(
				"staff",
				{
					"employee_name": r["employee_name"],
					"designation": r["designation"],
					"tenure": r["tenure"],
				},
			)

	def set_follow_up_status(self):
		# Auto-derived (read-only in the portal): first draft save -> Open,
		# later draft saves -> In Progress, submit -> Closed.
		if self.status == "Submitted":
			self.follow_up_status = "Closed"
		elif self.is_new():
			self.follow_up_status = "Open"
		elif self.follow_up_status != "Closed":
			self.follow_up_status = "In Progress"

	def validate_division_change(self):
		if self.is_new() or not self.has_value_changed("division"):
			return
		previous = self.get_doc_before_save()
		if previous and previous.division != self.division:
			frappe.throw(_("Division cannot be changed after the report is created."))

	def validate_dates(self):
		if self.visit_from_date and self.visit_to_date:
			if getdate(self.visit_to_date) < getdate(self.visit_from_date):
				frappe.throw(_("Visit To Date cannot be before Visit From Date."))
		if not self.visit_to_date:
			self.visit_to_date = self.visit_from_date

	def set_branch_details(self):
		if not self.branch:
			return
		info = frappe.db.get_value(
			"Sahayog Branch",
			self.branch,
			["branch", "sol_id", "district", "zone", "region"],
			as_dict=True,
		)
		if not info:
			return
		self.branch_name = info.branch
		self.branch_code = info.sol_id
		self.district = info.district
		self.zone = canon_geo(info.zone)
		self.region = canon_geo(info.region)

	def set_branch_manager(self):
		if self.branch_manager or not self.branch or not self.branch_code:
			return
		name = None
		if self.division == "JLL":
			name = frappe.db.get_value(
				"Employee",
				{"sol_id": self.branch_code, "designation": "BRANCH MANAGER JLL"},
				"employee_name",
			)
			if not name:
				for r in frappe.get_all(
					"Employee",
					filters={
						"sol_id": self.branch_code,
						"designation": ["like", "%BRANCH MANAGER%"],
					},
					fields=["designation", "employee_name"],
					limit_page_length=0,
				):
					if "JLL" in (r.designation or "").upper():
						name = r.employee_name
						break
		else:
			for ds in ["BRANCH MANAGER", "Sr. Branch Manager"]:
				name = frappe.db.get_value(
					"Employee",
					{"sol_id": self.branch_code, "designation": ds},
					"employee_name",
				)
				if name:
					break
		if name:
			self.branch_manager = name

	def set_trainer_name(self):
		if not self.trainer:
			return
		self.trainer_name = frappe.db.get_value("Employee", self.trainer, "employee_name")

	def validate_submission(self):
		missing = []
		if not self.division:
			missing.append(_("Division"))
		if not self.branch:
			missing.append(_("Branch"))
		if not self.trainer:
			missing.append(_("Trainer / Facilitator"))
		if not self.visit_from_date:
			missing.append(_("Visit From Date"))
		if not self.purpose:
			missing.append(_("Purpose of Visit"))
		if missing:
			frappe.throw(
				_("Please fill the following before submitting: {0}").format(", ".join(missing))
			)

		filled = any(
			(row.value or "").strip()
			or (row.status or "").strip()
			or (row.remarks or "").strip()
			or (row.responsible or "").strip()
			for row in self.details or []
		)
		if not filled:
			frappe.throw(_("Please fill at least one checkpoint before submitting."))
