# Copyright (c) 2026, Sahayog and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import now_datetime

from sahayog.branch_visit_review.api import (
	VISIT_DETAILS_DESIGNATIONS,
	can_edit_visit_details,
	can_sign_branch_head,
	can_sign_visitor,
)

VISIT_DETAILS_FIELDS = (
	"branch",
	"branch_code",
	"district",
	"region",
	"zone",
	"visit_date",
	"visited_by",
	"branch_head",
	"visit_duration",
	"template",
)


class BranchVisitReview(Document):
	# begin: auto-generated types
	# This code is auto-generated. Do not modify anything in this block.

	from typing import TYPE_CHECKING

	if TYPE_CHECKING:
		from frappe.types import DF

		action_items: DF.Table[BranchVisitActionItem]
		areas_requiring_attention: DF.Data | None
		branch: DF.Link
		branch_code: DF.Data | None
		branch_head: DF.Data | None
		branch_head_signoff: DF.Check
		branch_head_signed_at: DF.Datetime | None
		district: DF.Data | None
		key_strengths: DF.Data | None
		leadership_remarks: DF.Text | None
		overall_assessment: DF.Literal["", "Excellent", "Good", "Average", "Satisfactory", "Needs Improvement"]
		region_zone: DF.Data | None
		responses: DF.Table[BranchVisitResponse]
		template: DF.Link | None
		visit_date: DF.Date | None
		visit_duration: DF.Literal["", "Full Day", "Half Day"]
		visited_by: DF.Link | None
		visitor_signoff: DF.Check
		visitor_name: DF.Data | None
		visitor_signed_at: DF.Datetime | None

	# end: auto-generated types

	def validate(self):
		self.set_district_from_sol_id()
		self.set_department_from_visited_by()
		self.format_numbered_fields()
		# self.validate_visited_by_designation()
		# self.validate_visit_details_edit()
		self.validate_record_edit_permission()
		self.validate_visitor_signoff()
		self.validate_branch_head_signoff()
		self.validate_admin_status_flow()
		self.validate_department_edit_access()
		self.validate_edit_allowed_for_status()

	def before_submit(self):
		self.validate_responses()
		self.validate_signoffs_before_submit()
		if self.is_admin_review() and (self.get("status") or "Draft") == "Draft":
			self.status = "Pending from BM"

	def on_submit(self):
		self.send_pending_from_bm_email_to_visitor()

	def before_update_after_submit(self):
		# Submitted docs saved via Update bypass validate(); enforce the
		# same edit locks here.
		self.validate_record_edit_permission()
		self.validate_department_edit_access()
		self.validate_edit_allowed_for_status()

	def send_pending_from_bm_email_to_visitor(self):
		if (self.get("status") or "") != "Pending from BM":
			return
		if not self.get("visited_by"):
			return

		try:
			visitor_employee = self._resolve_employee(self.get("visited_by")) or self.get("visited_by")
			employee = frappe.db.get_value(
				"Employee",
				visitor_employee,
				["employee_name", "company_email"],
				as_dict=True,
			)
			if not employee:
				return

			recipient = (employee.company_email or "").strip() or None
			if not recipient:
				frappe.log_error(
					title="Branch Visit Review visitor email missing",
					message=f"No company_email for visited_by Employee {visitor_employee} on {self.name}",
				)
				return

			branch_name = self.get("branch_name") or self.branch or ""
			visit_date = frappe.utils.format_date(self.visit_date) if self.get("visit_date") else ""
			doc_url = frappe.utils.get_url(f"/app/branch-visit-review/{self.name}")
			visitor_name = employee.employee_name or visitor_employee

			frappe.sendmail(
				recipients=[recipient],
				subject=_("Branch Visit Review {0} submitted — Pending from BM").format(self.name),
				message=f"""
					<div>
						<p>Dear {visitor_name},</p>
						<p>Branch Visit Review <b>{self.name}</b> has been submitted and is now
						<b>Pending from BM</b>.</p>
						<p>
							Branch: {branch_name}<br>
							Visit Date: {visit_date}<br>
							Visited By: {visitor_name}<br>
							Status: Pending from BM
						</p>
						<p><a href="{doc_url}">View Branch Visit Review</a></p>
					</div>
				""",
			)
		except Exception:
			frappe.log_error(
				title="Branch Visit Review visitor email failed",
				message=frappe.get_traceback(),
			)

	def validate_signoffs_before_submit(self):
		"""For non-admin reviews, both sign-offs are required before submission.
		For admin reviews, sign-offs are checked at the Pending from BM → Pending from CFO transition instead."""
		if self.is_admin_review():
			return
		if not self.visitor_signoff:
			frappe.throw(_("Visitor Sign-Off is required before submitting this review."))
		if not self.branch_head_signoff:
			frappe.throw(_("Branch Manager Sign-Off is required before submitting this review."))

	def validate_responses(self):
		if not self.responses:
			frappe.throw(_("At least one Review Response row is required before submission."))

		if not any((row.response or "").strip() for row in self.responses):
			frappe.throw(_("At least one Review Response row must have a Response filled before submission."))

	def is_admin_review(self):
		dept = (self.department or "").strip()
		if dept in ("Administration", "Admin"):
			return True
		if self.template:
			template_dept = frappe.db.get_value("Branch Visit Template", self.template, "department")
			return template_dept in ("Administration", "Admin")
		return False

	def validate_admin_status_flow(self):
		if not self.is_admin_review():
			return

		status = self.get("status") or "Draft"
		allowed = {"Draft", "Pending from BM", "Pending from CFO", "Accepted by CFO"}
		if status not in allowed:
			frappe.throw(_("Invalid Branch Visit Review status: {0}").format(status))

		if self.is_new():
			self.status = "Draft"
			return

		previous = self.get_doc_before_save()
		prev_status = (previous.get("status") if previous else None) or "Draft"

		if self.docstatus == 0:
			if status != "Draft":
				frappe.throw(_("Admin Branch Visit Review must remain in Draft until submitted."))
			self.status = "Draft"
			return

		if prev_status == status:
			return

		if prev_status == "Draft" and status == "Pending from BM":
			return

		if prev_status == "Pending from BM" and status == "Pending from CFO":
			if not self._can_bm_transition_status():
				frappe.throw(_("Only the Branch Manager can move this review to Pending from CFO."), frappe.PermissionError)
			if not self.visitor_signoff:
				frappe.throw(_("Visitor Sign-Off is required before moving this review to Pending from CFO."))
			if not self.branch_head_signoff:
				frappe.throw(_("Branch Manager Sign-Off is required before moving this review to Pending from CFO."))
			return

		if prev_status == "Pending from CFO" and status == "Accepted by CFO":
			if not self._can_cfo_transition_status():
				frappe.throw(_("Only CFO can move this review to Accepted by CFO."), frappe.PermissionError)
			return

		frappe.throw(
			_("Invalid status transition for Admin Branch Visit Review: {0} -> {1}.").format(
				prev_status, status
			)
		)

	def _can_bm_transition_status(self):
		return can_sign_branch_head(self.branch)

	def _can_cfo_transition_status(self):
		user = frappe.session.user
		return user == "Administrator" or "CFO" in frappe.get_roles(user)

	def validate_record_edit_permission(self):
		"""Only record creator, visited_by user, or Administrator/System Manager can edit."""
		if self.is_new():
			return
		user = frappe.session.user
		if user == "Administrator" or "System Manager" in frappe.get_roles(user):
			return
		if self.flags.get("ignore_department_edit_access"):
			return
		if self.owner == user:
			return
		if self.is_visitor_user():
			return
		if self.is_branch_head_user() and self._only_bm_input_changed():
			return
		frappe.throw(
			_("Only the record creator, Visited By, or Administrator can edit this Branch Visit Review."),
			frappe.PermissionError,
		)

	def validate_edit_allowed_for_status(self):
		"""Block editing once the doc is submitted and status has moved
		beyond Draft (Pending from BM / Pending from CFO / Accepted by CFO).
		Only Administrator, the visitor himself, and Administration users
		may save, and the latter two only for visitor-input changes. The
		status-transition method saving for BM/CFO bypasses this."""
		# Only applies to submitted docs
		if self.docstatus != 1:
			return

		# Skip when the status-transition method itself is saving
		if self.flags.get("ignore_department_edit_access"):
			return

		locked_statuses = {"Pending from BM", "Pending from CFO", "Accepted by CFO"}
		if (self.get("status") or "Draft") not in locked_statuses:
			return

		user = frappe.session.user
		if user == "Administrator":
			return

		# Visitor himself and Administration-department users may still
		# correct visitor input (response/observation) after submission.
		if (self._is_admin_department_user() or self.is_visitor_user()) and self._only_visitor_input_changed():
			return

		# Branch Manager may edit only BM Remark / BM Checklist columns.
		if self.is_branch_head_user() and self._only_bm_input_changed():
			return

		frappe.throw(
			_("This Branch Visit Review has been submitted and cannot be edited at status '{0}'.").format(
				self.status
			),
			frappe.PermissionError,
		)

	def _is_admin_department_user(self):
		user_dept = frappe.db.get_value(
			"Employee", {"user_id": frappe.session.user}, "department"
		)
		return user_dept in ("Administration", "Admin")

	@staticmethod
	def _values_equal(a, b):
		"""Browser saves arrive as JSON (strings) while the saved doc has
		DB types (date/datetime/decimal objects). Compare normalized."""
		import re
		from datetime import date, datetime

		def _norm(value):
			if value is None:
				return ""
			if isinstance(value, bool):
				return value
			if isinstance(value, (date, datetime)):
				return re.sub(r"\.0+$", "", str(value).strip())
			if isinstance(value, str):
				return re.sub(r"\.0+$", "", value.strip())
			return value

		if a == b:
			return True
		return _norm(a) == _norm(b) or str(_norm(a)) == str(_norm(b))

	def _parent_fields_unchanged(self, previous):
		ignored_parent_fields = {
			"name", "owner", "creation", "modified", "modified_by",
			"docstatus", "idx", "amended_from",
		}
		for df in self.meta.fields:
			if df.fieldtype in ("Section Break", "Column Break", "Tab Break", "Table", "HTML"):
				continue
			if df.fieldname in ignored_parent_fields or df.get("fetch_from"):
				continue
			if not self._values_equal(previous.get(df.fieldname), self.get(df.fieldname)):
				return False
		return True

	def _get_previous_doc_for_change_check(self):
		previous = self.get_doc_before_save()
		if not previous:
			# Outside a save flow _doc_before_save is not populated yet.
			try:
				previous = frappe.get_doc(self.doctype, self.name)
			except frappe.DoesNotExistError:
				return None
		return previous

	def _only_visitor_input_changed(self):
		"""True when the only changes vs the saved doc are visitor input
		(response/observation on Review Responses rows)."""
		if self.is_new():
			return True

		previous = self._get_previous_doc_for_change_check()
		if not previous:
			return False

		if not self._parent_fields_unchanged(previous):
			return False

		def _rows_as_tuples(rows, fields):
			return [
				tuple((row.get(field) or "") for field in fields)
				for row in (rows or [])
			]

		action_fields = self.meta.get_field("action_items").options if self.meta.get_field("action_items") else None
		if action_fields:
			action_fieldnames = [
				f.fieldname
				for f in frappe.get_meta(action_fields).fields
				if f.fieldname not in ("name", "idx", "parent", "parenttype", "parentfield", "creation", "modified", "modified_by", "owner")
			]
			if _rows_as_tuples(previous.get("action_items"), action_fieldnames) != _rows_as_tuples(self.get("action_items"), action_fieldnames):
				return False

		visitor_response_fields = ("response", "observation")
		other_response_fields = (
			"category", "parameter_name", "rating_score", "attachment",
			"admin_input", "review", "qty", "condition",
		)
		previous_by_name = {
			row.name: row
			for row in (previous.get("responses") or [])
			if getattr(row, "name", None)
		}
		for row in (self.get("responses") or []):
			previous_row = previous_by_name.get(getattr(row, "name", None))
			if previous_row:
				if any(not self._values_equal(previous_row.get(field), row.get(field)) for field in other_response_fields):
					return False
			else:
				# Added row: only visitor input fields may carry values.
				if any(row.get(field) for field in ("rating_score", "attachment", "admin_input", "review", "qty")):
					return False

		return True

	def _only_bm_input_changed(self):
		"""True when the only changes vs the saved doc are BM input:
		BM Observation (admin_input) and BM Remark (review) on Review
		Responses rows, plus Raise Ticket action items from the BM
		Checklist column. Parent fields and visitor input must be
		unchanged, and no response rows may be removed."""
		if self.is_new():
			return False

		previous = self._get_previous_doc_for_change_check()
		if not previous:
			return False

		if not self._parent_fields_unchanged(previous):
			return False

		previous_by_name = {
			row.name: row
			for row in (previous.get("responses") or [])
			if getattr(row, "name", None)
		}
		current_names = {
			getattr(row, "name", None)
			for row in (self.get("responses") or [])
		}
		if any(name not in current_names for name in previous_by_name):
			return False

		non_bm_response_fields = (
			"category", "parameter_name", "response", "observation",
			"rating_score", "attachment", "qty", "condition", "admin_input",
		)
		for row in (self.get("responses") or []):
			previous_row = previous_by_name.get(getattr(row, "name", None))
			if previous_row:
				if any(not self._values_equal(previous_row.get(field), row.get(field)) for field in non_bm_response_fields):
					return False
			else:
				# Added row: only BM Remark may carry values.
				if any(row.get(field) for field in ("response", "observation", "rating_score", "attachment", "qty", "admin_input")):
					return False

		return True

	def _bm_mismatch_detail(self):
		"""First non-BM change found vs saved doc, for error diagnostics."""
		previous = self._get_previous_doc_for_change_check()
		if not previous:
			return "no saved version found"

		for df in self.meta.fields:
			if df.fieldtype in ("Section Break", "Column Break", "Tab Break", "Table", "HTML"):
				continue
			if df.fieldname in ("name", "owner", "creation", "modified", "modified_by", "docstatus", "idx", "amended_from") or df.get("fetch_from"):
				continue
			if not self._values_equal(previous.get(df.fieldname), self.get(df.fieldname)):
				return f"parent field {df.fieldname}: {previous.get(df.fieldname)!r} -> {self.get(df.fieldname)!r}"

		previous_by_name = {
			row.name: row
			for row in (previous.get("responses") or [])
			if getattr(row, "name", None)
		}
		current_names = {getattr(row, "name", None) for row in (self.get("responses") or [])}
		for name in previous_by_name:
			if name not in current_names:
				return f"removed response row {name} ({previous_by_name[name].get('parameter_name')})"

		non_bm_fields = (
			"category", "parameter_name", "response", "observation",
			"rating_score", "attachment", "qty", "condition",
		)
		for row in (self.get("responses") or []):
			previous_row = previous_by_name.get(getattr(row, "name", None))
			if previous_row:
				for field in non_bm_fields:
					if not self._values_equal(previous_row.get(field), row.get(field)):
						return f"response[{row.get('parameter_name')}].{field}: {previous_row.get(field)!r} -> {row.get(field)!r}"
			else:
				for field in ("response", "observation", "rating_score", "attachment", "qty"):
					if row.get(field):
						return f"added row[{row.get('parameter_name')}].{field}={row.get(field)!r}"

		return "unknown mismatch"

	def validate_department_edit_access(self):
		if self.department not in ("Administration", "Admin"):
			return
		if self.flags.get("ignore_department_edit_access"):
			return

		user = frappe.session.user
		if user == "Administrator":
			return

		if self._is_admin_department_user():
			return

		# The visitor himself may edit, but only visitor input.
		if self.is_visitor_user():
			if self._only_visitor_input_changed():
				return
			frappe.throw(
				_("Visitor can edit only visitor input on an Administration Branch Visit Review."),
				frappe.PermissionError,
			)

		# Branch Manager may edit, but only BM input / BM Checklist columns.
		if self.is_branch_head_user():
			if self._only_bm_input_changed():
				return
			bm_detail = self._bm_mismatch_detail()
			frappe.log_error(
				title="BVR BM edit blocked mismatch",
				message=f"Record: {self.name}\nUser: {user}\nMismatch: {bm_detail}",
			)
			frappe.throw(
				_("Branch Manager can edit only BM Observation, BM Remark and BM Checklist columns on this Branch Visit Review. Changed: {0}").format(bm_detail),
				frappe.PermissionError,
			)

		frappe.throw(
				_("Only the visitor, Administrator, or users from the Administration department can edit this Branch Visit Review."),
				frappe.PermissionError,
			)

	@frappe.whitelist()
	def set_admin_review_status(self, status):
		if not self.is_admin_review():
			frappe.throw(_("Status flow applies only to Administration/Admin Branch Visit Reviews."))
		self.flags.ignore_department_edit_access = True
		self.status = status
		self.save(ignore_permissions=True)
		return self.get("status")

	def format_numbered_fields(self):
		if self.key_strengths:
			self.key_strengths = self._number_lines(self.key_strengths)

	@staticmethod
	def _number_lines(text: str) -> str:
		import re
		lines = [line.strip() for line in text.split("\n") if line.strip()]
		cleaned = []
		for line in lines:
			clean = re.sub(r"^\d+\.\s*", "", line).strip()
			if clean:
				cleaned.append(clean)
		return "\n".join(f"{idx + 1}. {item}" for idx, item in enumerate(cleaned))

	def set_department_from_visited_by(self):
		if not self.department and self.visited_by:
			self.department = frappe.db.get_value("Employee", self.visited_by, "department")

	def set_district_from_sol_id(self):
		if not self.district:
			if self.branch_code:
				self.district = frappe.db.get_value(
					"Sahayog Branch", {"sol_id": self.branch_code}, "district"
				)
			elif self.branch:
				self.district = frappe.db.get_value(
					"Sahayog Branch", self.branch, "district"
				)

	def validate_visited_by_designation(self):
		if not self.visited_by:
			return
		designation = frappe.db.get_value("Employee", self.visited_by, "designation")
		if designation not in VISIT_DETAILS_DESIGNATIONS:
			frappe.throw(
				_("Visited By must be a {0}.").format(
					", ".join(VISIT_DETAILS_DESIGNATIONS)
				),
				frappe.ValidationError,
			)

	def validate_visit_details_edit(self):
		if frappe.session.user == "Administrator":
			return

		if not any(self.has_value_changed(field) for field in VISIT_DETAILS_FIELDS):
			return

		if not can_edit_visit_details(self.visited_by):
			frappe.throw(
				_("Only the visitor (Visited By), Cluster Head, Regional Head (RH) or Zonal Head (ZH) can edit visit details."),
				frappe.PermissionError,
			)

	def validate_visitor_signoff(self):
		self._validate_signoff(
			"visitor_signoff",
			"visitor_signed_at",
			self.is_visitor_user,
			"Only the visitor (Visited By) or Administrator can check Visitor Sign-Off.",
		)

	def validate_branch_head_signoff(self):
		self._validate_signoff(
			"branch_head_signoff",
			"branch_head_signed_at",
			self.is_branch_head_user,
			"Only the branch manager of this branch or Administrator can check Branch Manager Sign-Off.",
		)

	def _validate_signoff(self, flag_field, time_field, is_allowed, message):
		if not self.has_value_changed(flag_field):
			return

		if not self.get(flag_field):
			self.set(time_field, None)
			return

		if not is_allowed():
			frappe.throw(_(message), frappe.PermissionError)

		self.set(time_field, now_datetime())

	def is_visitor_user(self) -> bool:
		return can_sign_visitor(self.visited_by)

	def is_branch_head_user(self) -> bool:
		user = frappe.session.user
		if user == "Administrator":
			return True
		emp = frappe.db.get_value("Employee", {"user_id": user}, "name")
		if emp and self.branch_head and emp == self.branch_head:
			return True
		return can_sign_branch_head(self.branch)

	def on_update(self):
		self.create_sahayog_tickets_for_actions()

	def create_sahayog_tickets_for_actions(self):
		if not frappe.db.exists("DocType", "Sahayog Ticket"):
			return
		if not self.action_items:
			return

		for row in self.action_items:
			if not row.action_item:
				continue

			# Do not trust only the in-memory/payload value: if this row
			# already got a ticket in a previous save, its sahayog_ticket
			# may be missing from a stale client payload. Always re-read
			# the saved value and skip rows that already have a ticket.
			if row.name and frappe.db.exists(row.doctype, row.name):
				saved_ticket = frappe.db.get_value(row.doctype, row.name, "sahayog_ticket")
				if saved_ticket:
					row.sahayog_ticket = saved_ticket
					continue

			if row.sahayog_ticket:
				continue
			if not row.responsible:
				continue

			base_date = frappe.utils.getdate(self.creation) if self.creation else frappe.utils.getdate()
			if not row.tat:
				row.tat = frappe.utils.add_days(base_date, 15)
				if row.name:
					frappe.db.set_value(row.doctype, row.name, "tat", row.tat, update_modified=False)
			if not getattr(row, "stage_2_tat", None) and row.tat:
				row.stage_2_tat = frappe.utils.add_days(row.tat, 4)
				if row.name and frappe.db.has_column(row.doctype, "stage_2_tat"):
					frappe.db.set_value(row.doctype, row.name, "stage_2_tat", row.stage_2_tat, update_modified=False)
			if not getattr(row, "stage_3_tat", None) and getattr(row, "stage_2_tat", None):
				row.stage_3_tat = frappe.utils.add_days(row.stage_2_tat, 4)
				if row.name and frappe.db.has_column(row.doctype, "stage_3_tat"):
					frappe.db.set_value(row.doctype, row.name, "stage_3_tat", row.stage_3_tat, update_modified=False)
			if not getattr(row, "stage_4_tat", None) and getattr(row, "stage_3_tat", None):
				row.stage_4_tat = frappe.utils.add_days(row.stage_3_tat, 4)
				if row.name and frappe.db.has_column(row.doctype, "stage_4_tat"):
					frappe.db.set_value(row.doctype, row.name, "stage_4_tat", row.stage_4_tat, update_modified=False)

			try:
				employee = self._resolve_employee(row.responsible)
				if not employee:
					continue

				# Ticket was already created for this action item but the
				# link on this row is missing: relink it instead of
				# creating a duplicate.
				existing_ticket = self._find_existing_ticket_for_action(row, employee)
				if existing_ticket:
					if row.name:
						frappe.db.set_value(row.doctype, row.name, "sahayog_ticket", existing_ticket, update_modified=False)
					row.sahayog_ticket = existing_ticket
					continue

				ticket_name = self._make_sahayog_ticket(row, employee)
				if ticket_name:
					frappe.db.set_value(row.doctype, row.name, "sahayog_ticket", ticket_name)
					row.sahayog_ticket = ticket_name
			except Exception:
				frappe.log_error(
					title="Sahayog Ticket creation failed for Branch Visit Review action item",
					message=frappe.get_traceback(),
				)

	def _find_existing_ticket_for_action(self, row, employee):
		"""Find a Sahayog Ticket already created for this BVR action item.

		Matches tickets created from this Branch Visit Review (source in
		description) for the same action item text, assigned to the same
		responsible employee, and not already linked to another action row.
		"""
		if not self.name or not row.action_item:
			return None

		import html as html_module

		responsible_user = frappe.db.get_value("Employee", employee, "user_id") if employee else None
		source_marker = f"<b>Source:</b> Branch Visit Review {self.name}"

		linked_tickets = set(
			frappe.get_all(
				"Branch Visit Action Item",
				filters={"parent": self.name},
				pluck="sahayog_ticket",
			)
			or []
		)
		linked_tickets.discard(None)
		linked_tickets.discard("")

		for action_text in {row.action_item, html_module.escape(row.action_item)}:
			escaped_text = (
				action_text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
			)
			candidates = frappe.db.sql(
				"""
				SELECT name, assigned_to
				FROM `tabSahayog Ticket`
				WHERE dept_name = %s
				  AND ticket_type = %s
				  AND description LIKE %s
				  AND description LIKE %s
				ORDER BY creation ASC
				""",
				[
					"Admin",
					"Branch Visit Review Queary",
					f"%{source_marker}%",
					f"{escaped_text}%",
				],
				as_dict=True,
			)
			for candidate in candidates:
				if candidate.name in linked_tickets:
					continue
				if responsible_user and candidate.assigned_to and candidate.assigned_to != responsible_user:
					continue
				return candidate.name

		return None

	def _resolve_employee(self, responsible):
		if not responsible:
			return None

		responsible = responsible.strip()
		if not responsible:
			return None

		if frappe.db.exists("Employee", responsible):
			return responsible

		# Name (EMP-001), Name(EMP-001), or EMP-001 saved in Responsible.
		if "(" in responsible and responsible.endswith(")"):
			name_part, _, id_part = responsible.rpartition("(")
			candidate = id_part[:-1].strip()
			if candidate and frappe.db.exists("Employee", candidate):
				return candidate

			name_part = name_part.strip()
			if name_part:
				name_match = frappe.db.get_value("Employee", {"employee_name": name_part}, "name")
				if name_match:
					return name_match

		for field in ("employee_name", "user_id", "employee_number", "sol_id"):
			match = frappe.db.get_value("Employee", {field: responsible}, "name")
			if match:
				return match

		return None

	def _make_sahayog_ticket(self, row, employee):
		from frappe.utils import add_days, getdate

		session_employee = frappe.db.get_value(
			"Employee", {"user_id": frappe.session.user}, "name"
		)
		responsible_user = frappe.db.get_value("Employee", employee, "user_id")

		employee_fields = [
			"employee_name",
			"designation",
			"department",
			"custom_division",
			"branch",
			"sol_id",
			"custom_zone",
			"custom_region",
			"custom_district",
		]

		def _employee_data(employee_name):
			if not employee_name:
				return {}
			return (
				frappe.db.get_value("Employee", employee_name, employee_fields, as_dict=True)
				or {}
			)

		visited_by_employee = self._resolve_employee(self.get("visited_by")) if self.get("visited_by") else None

		# Priority for ticket employee fields: employee selected as
		# Responsible first, then the visitor, then the session employee.
		candidate_names = []
		for candidate in (employee, visited_by_employee, session_employee):
			if candidate and candidate not in candidate_names:
				candidate_names.append(candidate)

		candidate_data = {name: _employee_data(name) for name in candidate_names}
		ticket_employee = employee or visited_by_employee or session_employee

		# Sahayog Ticket employee fields are fetch_from employee_id.*
		# (without fetch_if_empty), so Frappe overwrites manually set
		# values from ticket.employee_id during insert. Merge values
		# field-by-field here, selected employee first.
		def _merged(employee_field):
			for candidate in candidate_names:
				value = candidate_data.get(candidate, {}).get(employee_field)
				if value:
					return value
			return None

		employee_name = _merged("employee_name")
		designation = _merged("designation")
		emp_department = _merged("department")
		division = _merged("custom_division")
		branch = _merged("branch")
		sol_id = _merged("sol_id")
		zone = _merged("custom_zone")
		region = _merged("custom_region")
		district = _merged("custom_district")

		branch_data = {}
		if sol_id:
			branch_data = (
				frappe.db.get_value(
					"Sahayog Branch",
					{"sol_id": sol_id},
					["branch", "sol_id", "district", "zone", "region"],
					as_dict=True,
				)
				or {}
			)
		elif self.branch:
			branch_data = (
				frappe.db.get_value(
					"Sahayog Branch",
					self.branch,
					["branch", "sol_id", "district", "zone", "region"],
					as_dict=True,
				)
				or {}
			)

		designation = designation or self.get("department")
		emp_department = emp_department or self.get("department")
		branch = branch or branch_data.get("branch") or self.get("branch_name") or self.branch
		sol_id = sol_id or branch_data.get("sol_id") or self.get("branch_code")
		zone = zone or branch_data.get("zone") or self.get("zone")
		region = region or branch_data.get("region") or self.get("region")
		district = district or branch_data.get("district") or self.get("district")

		# Whether ticket_employee alone has every mandatory field.
		# If yes, normal insert works (fetch_from fills the same values).
		# If no, merged values above would be wiped by fetch_from on
		# insert, so links must be ignored to preserve them.
		import re

		ticket_employee_data = candidate_data.get(ticket_employee, {}) if ticket_employee else {}
		mandatory_ticket_fields = {
			"employee_name": "employee_name",
			"designation": "designation",
			"emp_department": "department",
			"division": "custom_division",
			"branch": "branch",
			"sol_id": "sol_id",
			"zone": "custom_zone",
			"region": "custom_region",
			"district": "custom_district",
		}
		if ticket_employee and re.match(r"^[A-Za-z]+\d+$", ticket_employee):
			mandatory_ticket_fields.pop("sol_id", None)
		ticket_employee_complete = bool(ticket_employee) and all(
			ticket_employee_data.get(employee_field)
			for employee_field in mandatory_ticket_fields.values()
		)

		dept_name = "Admin"
		ticket_type = "Branch Visit Review Queary"

		desc = row.action_item or ""
		desc += f"<br><br><b>Source:</b> Branch Visit Review {self.name}"
		if self.branch:
			desc += f"<br><b>Branch:</b> {self.branch}"

		priority_map = {"High": "High", "Medium": "Medium", "Low": "Normal"}
		priority = priority_map.get((row.priority or "").strip(), "Normal")

		base_date = getdate(self.creation) if self.creation else getdate()
		tat_date = row.tat or add_days(base_date, 15)

		ticket_data = {
			"doctype": "Sahayog Ticket",
			"employee_id": ticket_employee,
			"assigned_to": responsible_user or None,
			"dept_name": dept_name,
			"ticket_type": ticket_type,
			"description": desc,
			"priority": priority,
			"status": "Open",
			"tat": tat_date,
		}
		if employee_name:
			ticket_data["employee_name"] = employee_name
		if designation:
			ticket_data["designation"] = designation
		if emp_department:
			ticket_data["emp_department"] = emp_department
		if division:
			ticket_data["division"] = division
		if branch:
			ticket_data["branch"] = branch
		if sol_id:
			ticket_data["sol_id"] = sol_id
		if zone:
			ticket_data["zone"] = zone
		if region:
			ticket_data["region"] = region
		if district:
			ticket_data["district"] = district

		ticket = frappe.get_doc(ticket_data)
		if ticket_employee_complete:
			ticket.insert(ignore_permissions=True)
		else:
			# Preserve merged employee values: without this, fetch_from
			# employee_id.* overwrites them with the selected employee's
			# empty values and Sahayog Ticket validation fails.
			ticket.insert(ignore_permissions=True, ignore_links=True)
		if frappe.db.has_column("Sahayog Ticket", "tat"):
			frappe.db.set_value("Sahayog Ticket", ticket.name, "tat", tat_date, update_modified=False)
		self._seed_ticket_stage_logs(ticket.name, row, employee, responsible_user, tat_date)
		return ticket.name

	def _seed_ticket_stage_logs(self, ticket_name, row, employee, responsible_user, tat_date):
		"""Store BVR stage TAT dates + responsible employee on the ticket.

		One Ticket Status Log row per BVR stage date (Stage 1 tat,
		Stage 2/3/4 TAT) with handled_by_employee = selected Responsible.
		"""
		if not ticket_name or not frappe.db.exists("DocType", "Ticket Status Log"):
			return
		if not frappe.db.has_column("Ticket Status Log", "stage_tat_date"):
			return

		stages = [
			("Stage 1 - Admin", tat_date),
			("Stage 2 - Manoj Sir", getattr(row, "stage_2_tat", None)),
			("Stage 3 - CBO Sir", getattr(row, "stage_3_tat", None)),
			("Stage 4 - CMD Sir", getattr(row, "stage_4_tat", None)),
		]

		try:
			for stage_index, (stage, stage_date) in enumerate(stages, start=1):
				if not stage_date:
					continue
				frappe.get_doc(
					{
						"doctype": "Ticket Status Log",
						"idx": stage_index,
						"parent": ticket_name,
						"parenttype": "Sahayog Ticket",
						"parentfield": "status_log",
						"stage": stage,
						"stage_tat_date": stage_date,
						"handled_by_employee": employee or None,
						"status_change_by": responsible_user or frappe.session.user,
						"status_change_on": frappe.utils.now_datetime(),
						"status_remark": f"BVR {stage} TAT",
					}
				).insert(ignore_permissions=True)
		except Exception:
			frappe.log_error(
				title="BVR Sahayog Ticket stage log seeding failed",
				message=frappe.get_traceback(),
			)