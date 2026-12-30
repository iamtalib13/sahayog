# Copyright (c) 2026, Developer Team and contributors
# For license information, please see license.txt

import time as pytime

import psycopg2
import frappe
from frappe.model.document import Document

LOCKED_CHILD_FIELDS = ("remark", "referral_amount", "credit_date")

# SQL query for the Swayam Sevika Referral Bonus RM data.
# The RM id is passed as a parameter (taken from rm_id / new_ss_rm_id input).
REFERRAL_BONUS_SQL = """
SELECT
    h.user_id                                    AS "RM ID",
    h.user_role_id                               AS "RM NAME",
    h.savingacc                                  AS "SAVING ACCOUNT",
    TO_CHAR(g.acct_opn_date::date, 'DD-MM-YYYY') AS "OPENING DATE",
    s.sol_id                                     AS "SOL ID",
    s.sol_desc                                   AS "BRANCH NAME",
    s.region_name                                AS "REGION",
    s.division_name                              AS "DISTRICT",
    s.circle_office_name                          AS "ZONE"
FROM custom.dsaauth h
LEFT JOIN tbaadm.gam g
    ON h.savingacc = g.foracid
LEFT JOIN tbaadm.sol s
    ON g.sol_id = s.sol_id
WHERE
    (h.user_id LIKE 'RDDSA%%' OR h.user_id LIKE 'DDDSA%%')
    AND h.user_id = %s
ORDER BY
    h.user_id;
"""


def db_connection(retries=3, delay=2):
	"""Establish connection to the Finacle/DR PostgreSQL database."""
	for attempt in range(retries):
		try:
			creds = frappe.get_single("Finacle DB Credentials")
			return psycopg2.connect(
				host=creds.db_host,
				port=int(creds.db_port),
				user=creds.db_user,
				password=creds.get_password("db_password"),
				database=creds.db_name,
				connect_timeout=5,
			)
		except Exception:
			if attempt == retries - 1:
				frappe.throw(
					frappe._("Could not connect to the Finacle database.")
				)
			pytime.sleep(delay)


def get_referral_bonus_data(user_id):
	"""Run the referral bonus query with the given RM id and return rows."""
	conn = db_connection()
	cursor = conn.cursor()
	try:
		cursor.execute(REFERRAL_BONUS_SQL, (user_id,))
		rows = cursor.fetchall()
	finally:
		cursor.close()
		conn.close()
	return rows


def _map_referral_bonus_row(row):
	"""Map a query row to the child table field values."""
	# Row order: RM ID, RM NAME, SAVING ACCOUNT, OPENING DATE,
	# SOL ID, BRANCH NAME, REGION, DISTRICT, ZONE
	if not row:
		return {}
	opening_date = row[3]
	if opening_date:
		# DB returns DD-MM-YYYY; Frappe Date expects YYYY-MM-DD
		try:
			from datetime import datetime
			opening_date = datetime.strptime(str(opening_date).strip(), "%d-%m-%Y").strftime("%Y-%m-%d")
		except Exception:
			opening_date = str(opening_date).strip()
	return {
		"rm_id": row[0],
		"rm_name": row[1],
		"savings_account": row[2],
		"opening_date": opening_date,
		"sol_id": str(row[4]).strip() if row[4] else None,
		"branch_name": row[5],
		"region": row[6],
		"district": row[7],
		"zone": row[8],
	}


@frappe.whitelist()
def get_rm_details(rm_id=None):
	"""Fetch RM details from the Finacle DB for the given RM id."""
	if not rm_id or not str(rm_id).strip():
		return {}
	try:
		rows = get_referral_bonus_data(str(rm_id).strip())
	except Exception:
		frappe.log_error(frappe.get_traceback(), "Referral bonus query failed")
		return {}
	if not rows:
		return {}
	return _map_referral_bonus_row(rows[0])


class SwayamSevikaReferralBonus(Document):
	def validate(self):
		self.set_maker_id()
		self.enforce_locked_fields()
		self.validate_form_status()
		self.check_referral_bonus_input()

	def set_maker_id(self):
		"""For non-admin users, set maker_id to the session user's Employee."""
		if frappe.session.user == "Administrator":
			return
		employee = frappe.db.get_value("Employee", {"user_id": frappe.session.user}, "name")
		if employee:
			self.maker_id = employee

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

	def check_referral_bonus_input(self):
		"""When rm_id / new_ss_rm_id input is present, fetch RM details
		from the Finacle DB and populate the respective fields."""
		for row in self.get("sub_field") or []:
			self._populate_from_rm_id(row)
			self._populate_from_new_ss_rm_id(row)

	def _populate_from_rm_id(self, row):
		"""Populate referrer fields from rm_id."""
		rm_id = (row.get("rm_id") or "").strip()
		if not rm_id:
			return
		details = get_rm_details(rm_id)
		if not details:
			return
		if not row.get("referrer_ss_name"):
			row.referrer_ss_name = details.get("rm_name")
		if not row.get("savings_account"):
			row.savings_account = details.get("savings_account")

	def _populate_from_new_ss_rm_id(self, row):
		"""Populate new SS fields from new_ss_rm_id."""
		rm_id = (row.get("new_ss_rm_id") or "").strip()
		if not rm_id:
			return
		details = get_rm_details(rm_id)
		if not details:
			return
		mapping = {
			"new_ss_name": details.get("rm_name"),
			"new_ss_creation_date": details.get("opening_date"),
			"zone": details.get("zone"),
			"region": details.get("region"),
			"district": details.get("district"),
			"branch": details.get("sol_id"),
			"ss_creation_form": details.get("savings_account"),
		}
		for fieldname, value in mapping.items():
			if value and not row.get(fieldname):
				row.set(fieldname, value)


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
