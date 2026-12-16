# Copyright (c) 2026, Sahayog and contributors
# For license information, please see license.txt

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
		if self.status not in ("Draft", "Submitted"):
			self.status = "Draft"
		self.set_follow_up_status()
		if self.status == "Submitted":
			self.validate_submission()

	def set_team_vintage(self):
		# RBB Team Vintage auto-fill from Employee date_of_joining (org joining;
		# branch posting date is not tracked). Only empty rows are filled — a
		# value typed by the trainer is never overwritten.
		if self.division != "Retail Branch Banking" or not self.branch_code:
			return
		rows = {r.label: r for r in self.details or [] if r.section == "Team Vintage"}
		if not rows:
			return
		visit = getdate(self.visit_from_date) if self.visit_from_date else getdate(nowdate())

		def months_between(doj):
			d = getdate(doj) if doj else None
			if not d or d > visit:
				return None
			m = (visit.year - d.year) * 12 + (visit.month - d.month)
			if visit.day < d.day:
				m -= 1
			return m

		def fmt(months):
			if months is None:
				return ""
			yrs, mos = divmod(months, 12)
			if yrs and mos:
				return f"{yrs} yrs {mos} mos"
			if yrs:
				return f"{yrs} yrs"
			return f"{mos} mos"

		def find_emp(designations):
			for ds in designations:
				row = frappe.db.get_value(
					"Employee",
					{"sol_id": self.branch_code, "designation": ds},
					["name", "date_of_joining"],
					as_dict=True,
				)
				if row:
					return row
			return None

		found = {}
		for label, designations in (
			("BM", ["BRANCH MANAGER", "BRANCH MANAGER JLL", "Sr. Branch Manager"]),
			("BOM", ["Branch Operation Manager"]),
			("BCM", ["Branch Credit Manager", "Credit Manager"]),
		):
			emp = find_emp(designations)
			found[label] = emp
			row = rows.get(label)
			if emp and row and not (row.value or "").strip():
				row.value = fmt(months_between(emp.date_of_joining))

		row = rows.get("Overall Vintage of Other Resources")
		if row and not (row.value or "").strip():
			exclude = {e["name"] for e in found.values() if e}
			months = []
			for e in frappe.get_all(
				"Employee",
				filters={"sol_id": self.branch_code},
				fields=["name", "date_of_joining"],
				limit_page_length=0,
			):
				if e.name in exclude:
					continue
				m = months_between(e.date_of_joining)
				if m is not None:
					months.append(m)
			if months:
				row.value = fmt(round(sum(months) / len(months)))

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
		self.branch_manager = frappe.db.get_value(
			"Employee",
			{"sol_id": self.branch_code, "designation": "BRANCH MANAGER"},
			"employee_name",
		)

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
