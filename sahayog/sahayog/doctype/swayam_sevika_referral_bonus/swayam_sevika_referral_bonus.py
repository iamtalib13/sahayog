# Copyright (c) 2026, Developer Team and contributors
# For license information, please see license.txt

import frappe
from frappe.model.document import Document

LOCKED_CHILD_FIELDS = ("remark", "referral_amount", "credit_date")


class SwayamSevikaReferralBonus(Document):
	def validate(self):
		self.enforce_locked_fields()
		self.validate_form_status()

	def validate_form_status(self):
		"""Approved / Bonus Credited is allowed only when every child row
		is Completed or Rejected."""
		if self.form_status not in ("Approved", "Bonus Credited"):
			return
		pending_rows = [
			str(row.idx)
			for row in (self.get("sub_field") or [])
			if (row.status or "Pending") not in ("Completed", "Rejected")
		]
		if pending_rows:
			frappe.throw(
				frappe._(
					"Form Status cannot be {0} until all rows are Completed or Rejected. Pending row(s): {1}"
				).format(
					frappe.bold(self.form_status),
					frappe.bold(", ".join(pending_rows)),
				)
			)

	def enforce_locked_fields(self):
		"""Form Status and child Remark/Referral Amount/Credit Date
		can only be edited by users with the MIS User role."""
		user = frappe.session.user
		if user == "Administrator" or "MIS User" in frappe.get_roles(user):
			return

		old_doc = None if self.is_new() else self.get_doc_before_save()

		old_form_status = old_doc.get("form_status") if old_doc else "Draft"
		if (self.form_status or "Draft") != (old_form_status or "Draft"):
			frappe.throw(
				frappe._("You are not allowed to change Form Status.")
			)

		old_rows = {}
		if old_doc:
			old_rows = {row.name: row for row in (old_doc.get("sub_field") or [])}

		for row in self.get("sub_field") or []:
			old_row = old_rows.get(row.name)
			for field in LOCKED_CHILD_FIELDS:
				old_value = old_row.get(field) if old_row else None
				if (row.get(field) or None) != (old_value or None):
					frappe.throw(
						frappe._(
							"You are not allowed to change {0} in row {1}."
						).format(
							frappe.bold(row.meta.get_label(field)),
							row.idx,
						)
					)


def _can_view_all(user):
	return user == "Administrator" or "MIS User" in frappe.get_roles(user)


def get_permission_query_conditions(user=None):
	"""Users see only records they created; MIS User sees everything."""
	user = user or frappe.session.user
	if _can_view_all(user):
		return ""
	return "(`tabSwayam Sevika Referral Bonus`.`owner` = {0})".format(
		frappe.db.escape(user)
	)


def has_permission(doc, ptype="read", user=None):
	"""Document level check: owner only, unless MIS User."""
	user = user or frappe.session.user
	if _can_view_all(user):
		return True
	return doc.owner == user
