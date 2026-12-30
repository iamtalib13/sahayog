# Copyright (c) 2026, Developer Team and contributors
# For license information, please see license.txt

import calendar
import re
from datetime import date

import psycopg2
from psycopg2.extras import RealDictCursor

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import now_datetime

from sahayog.sahayog.doctype.ta_rule_config.ta_rule_config import get_ta_rule_config

TA_PROCESS_ROLES = ("System Manager", "MIS User", "TA Manager")


def can_process_ta(user=None):
	user = user or frappe.session.user
	if user == "Administrator":
		return True
	return bool(set(frappe.get_roles(user)) & set(TA_PROCESS_ROLES))


class TAAccountData(Document):
	def validate(self):
		if frappe.db.exists(
			"TA Account Data",
			{
				"ta_month": self.ta_month,
				"account_no": self.account_no,
				"name": ["!=", self.name],
			},
		):
			frappe.throw(
				_("Account {0} already exists for TA month {1}.").format(
					self.account_no, self.ta_month
				)
			)


# ---------------------------------------------------------------------------
# Shared helpers (also used by TA Employee Statement calculation)
# ---------------------------------------------------------------------------

def parse_ta_month(ta_month):
	"""'2026-11' -> (month_start date, month_end date)."""
	if not ta_month or not re.match(r"^\d{4}-\d{2}$", str(ta_month).strip()):
		frappe.throw(_("TA Month is required in YYYY-MM format."))
	year, month = map(int, str(ta_month).strip().split("-"))
	if not 1 <= month <= 12:
		frappe.throw(_("Invalid TA Month: {0}").format(ta_month))
	month_start = date(year, month, 1)
	month_end = date(year, month, calendar.monthrange(year, month)[1])
	return month_start, month_end


def ta_category_from_schm(schm_code):
	code = str(schm_code or "").strip()
	if code == "2004":
		return "DD"
	if code == "2005":
		return "SMBG"
	if code.isdigit() and 2010 <= int(code) <= 2015:
		return "RD"
	return "Other"


def _numeric_code(value):
	"""'SAH9517' / 'SAH01234' / '9517' -> '9517' / '1234' / '9517' (None if no digits)."""
	digits = re.sub(r"\D", "", str(value or ""))
	return str(int(digits)) if digits else None


# Employee fields needed for TA. Optional ones are added only if the
# Employee doctype actually has them, so this never breaks on a site
# where a custom field is missing.
_EMPLOYEE_BASE_FIELDS = [
	"name",
	"employee_number",
	"employee_name",
	"designation",
	"status",
	"relieving_date",
]
_EMPLOYEE_OPTIONAL_FIELDS = [
	"custom_zone",
	"custom_region",
	"custom_district",
	"sahayog_branch",
	"bank_ac_no",
	"cost_code",
]


def get_employee_fields():
	meta = frappe.get_meta("Employee")
	fields = list(_EMPLOYEE_BASE_FIELDS)
	for fieldname in _EMPLOYEE_OPTIONAL_FIELDS:
		if meta.has_field(fieldname):
			fields.append(fieldname)
	return fields


def get_employee_map():
	"""numeric employee code -> employee dict (fields: get_employee_fields())."""
	employees = frappe.get_all(
		"Employee", fields=get_employee_fields(), limit_page_length=0
	)
	employee_map = {}
	for emp in employees:
		code = _numeric_code(emp.get("employee_number"))
		if code:
			employee_map[code] = emp
	return employee_map


def resolve_employee(auth_id, employee_map):
	code = _numeric_code(auth_id)
	return employee_map.get(code) if code else None


def normalize_role(designation):
	"""Employee designation -> 'BDO' / 'BDE' / 'Other'.

	Note: BDO = Block Development Officer.
	"""
	value = str(designation or "").strip().upper()
	if "BDE" in value or "BUSINESS DEVELOPMENT EXECUTIVE" in value:
		return "BDE"
	if (
		"BLOCK DEVELOPMENT OFFICER" in value
		or "BUSINESS DEVELOPMENT OFFICER" in value
		or re.search(r"\bBDO\b", value)
	):
		return "BDO"
	return "Other"


def get_cost_code_map():
	"""employee identifier -> cost_code, from Employee Cost Code doctype.

	Keys are both the raw employee_code value and its numeric form, so
	'511', 'SAH511' and '0511' all match.
	"""
	cost_map = {}
	if not frappe.db.table_exists("Employee Cost Code"):
		return cost_map
	rows = frappe.get_all(
		"Employee Cost Code",
		fields=["employee_code", "cost_code"],
		filters={"cost_code": ["is", "set"]},
		limit_page_length=0,
	)
	for row in rows:
		if row.employee_code and row.cost_code:
			cost_map[str(row.employee_code).strip()] = row.cost_code
			numeric = _numeric_code(row.employee_code)
			if numeric:
				cost_map[numeric] = row.cost_code
	return cost_map


def is_active_as_on(employee, month_end):
	if not employee:
		return False
	relieving_date = employee.get("relieving_date")
	if relieving_date:
		from frappe.utils import getdate

		return getdate(relieving_date) >= month_end
	status = (employee.get("status") or "").strip()
	return status in ("Active", "")


# ---------------------------------------------------------------------------
# Finacle fetch
# ---------------------------------------------------------------------------

TA_QUERY = """
SELECT
    cif_id,
    account_no,
    acct_name,
    acct_opn_date,
    trn_date,
    sol_id,
    deposit_amount,
    month_end_balance,
    demand,
    ROUND((COALESCE(month_end_balance, 0)::numeric / NULLIF(demand::numeric, 0)) * 100, 2) AS coll_percent,
    schm_code,
    acct_cls_flg,
    rm_id,
    auth_id
FROM (
    SELECT
        g.cif_id AS cif_id,
        g.foracid AS account_no,
        g.acct_name AS acct_name,
        g.acct_opn_date AS acct_opn_date,
        COALESCE(eab.eod_date, %(month_end)s::date) AS trn_date,
        s.sol_id AS sol_id,
        t.deposit_amount AS deposit_amount,
        eab.value_date_bal AS month_end_balance,
        CASE
            WHEN g.schm_code IN %(dd_schemes)s
                THEN ((%(month_end)s::date - g.acct_opn_date::date) + 1) * t.deposit_amount
            WHEN g.schm_code IN %(installment_schemes)s
                THEN t.deposit_amount
        END AS demand,
        g.schm_code AS schm_code,
        g.acct_cls_flg AS acct_cls_flg,
        d.rm_id AS rm_id,
        h.auth_id AS auth_id
    FROM tbaadm.gam g
    LEFT JOIN tbaadm.tam t ON g.acid = t.acid
    LEFT JOIN tbaadm.eab eab
        ON g.acid = eab.acid
       AND %(month_end)s::date BETWEEN eab.eod_date AND eab.end_eod_date
    JOIN tbaadm.sol s ON g.sol_id = s.sol_id
    LEFT JOIN custom.dsamap d ON g.foracid = d.account_number
    LEFT JOIN custom.dsaauth h ON d.rm_id = h.user_id
    WHERE g.schm_code IN %(schemes)s
        AND g.acct_opn_date BETWEEN %(month_start)s AND %(month_end)s
        AND g.entity_cre_flg = 'Y'
        AND g.del_flg = 'N'
) base
"""


def _finacle_use_migration():
	rule = get_ta_rule_config()
	return bool(rule.get("use_finacle_migration"))


def _finacle_db_config_name():
	"""Return the active Finacle Database Configuration (Migration or Production)."""
	if not frappe.db.exists("DocType", "Database Configuration"):
		return None

	if _finacle_use_migration():
		filters_list = [
			{"database": "Finacle Migration"},
			{"name": "Finacle Migration"},
			{"database_name": "finmig"},
			{"name": "finmig"},
			{"database": "finmig"},
			{"database": ["like", "%Migration%"]},
			{"database_name": ["like", "%finmig%"]},
		]
	else:
		filters_list = [
			{"database": "Finacle Production DR"},
			{"database": "Finacle Production"},
			{"name": "Finacle Production DR"},
			{"name": "Finacle Production"},
			{"database_name": "finprd"},
			{"name": "finprd"},
			{"database": "finprd"},
		]
		creds = frappe.get_single("Finacle Settings")
		filters = {}
		if creds.database_name:
			filters["database_name"] = creds.database_name
		if creds.host:
			filters["host"] = creds.host
		if filters:
			filters_list.append(filters)
		filters_list.append({"database": ["like", "%Production%"]})
		filters_list.append({"database_name": ["like", "%finprd%"]})

	for filters in filters_list:
		name = frappe.db.get_value("Database Configuration", filters, "name")
		if name:
			return name
	return None


def _apply_production_read_only(conn):
	"""Force TA's Production Finacle connection into PostgreSQL read-only mode."""
	try:
		conn.set_session(readonly=True)
	except Exception:
		try:
			conn.close()
		except Exception:
			pass
		raise
	return conn


def _finacle_connection():
	use_migration = _finacle_use_migration()
	config_name = _finacle_db_config_name()
	if config_name:
		from banking_api.banking_api.doctype.database_configuration.database_configuration import (
			get_db_connection,
		)

		conn = get_db_connection(name=config_name, timeout=15)
		if not use_migration:
			_apply_production_read_only(conn)
		return conn

	if use_migration:
		frappe.throw(
			_(
				"Finacle Migration Database Configuration is not set or not found. "
				"Please configure it in Database Configuration."
			)
		)

	# Production fallback using Finacle Settings is always read-only.
	creds = frappe.get_single("Finacle Settings")
	conn = psycopg2.connect(
		host=creds.host,
		port=creds.port,
		user=creds.user,
		password=creds.get_password("password"),
		database=creds.database_name,
		connect_timeout=15,
	)
	return _apply_production_read_only(conn)


def _get_employee_name_for_user(user=None):
	user = user or frappe.session.user
	return frappe.db.get_value("Employee", {"user_id": user}, "name")


def get_permission_query_conditions(user=None):
	user = user or frappe.session.user
	if can_process_ta(user):
		return ""
	employee = _get_employee_name_for_user(user)
	if not employee:
		return "1 = 0"
	return "(`tabTA Account Data`.`employee` = {0})".format(frappe.db.escape(employee))


def has_permission(doc, ptype="read", user=None):
	user = user or frappe.session.user
	if can_process_ta(user):
		return True
	employee = _get_employee_name_for_user(user)
	return bool(employee) and doc.get("employee") == employee


@frappe.whitelist()
def export_ta_account_data(filters=None, file_format="Excel", order_by=None):
	"""Export filtered TA Account Data rows with all fields of the doctype."""
	if not frappe.has_permission("TA Account Data", "export"):
		frappe.throw(
			_("You do not have permission to export TA Account Data."),
			frappe.PermissionError,
		)

	import json

	if isinstance(filters, str):
		filters = json.loads(filters or "[]")

	skip_fieldtypes = {
		"Section Break",
		"Column Break",
		"Tab Break",
		"HTML",
		"Button",
		"Fold",
		"Table",
		"Table MultiSelect",
	}
	export_fields = [
		df
		for df in frappe.get_meta("TA Account Data").fields
		if df.fieldname and df.fieldtype not in skip_fieldtypes
	]
	fieldnames = [df.fieldname for df in export_fields]

	rows = frappe.get_list(
		"TA Account Data",
		filters=filters or [],
		fields=fieldnames,
		order_by=order_by or "ta_month desc, account_no asc",
		limit_page_length=0,
	)

	data = [[df.label or df.fieldname for df in export_fields]]
	for row in rows:
		data.append([
			"" if row.get(fieldname) is None else row.get(fieldname)
			for fieldname in fieldnames
		])

	timestamp = now_datetime().strftime("%Y%m%d_%H%M%S")
	filename = "TA_Account_Data_{0}".format(timestamp)

	if str(file_format).strip().lower() == "csv":
		from frappe.desk.utils import get_csv_bytes, provide_binary_file

		csv_data = [[("" if v is None else str(v)) for v in row] for row in data]
		content = get_csv_bytes(csv_data, {"delimiter": ",", "quoting": 2})
		provide_binary_file(filename, "csv", content)
		return

	from frappe.utils.xlsxutils import make_xlsx

	frappe.response["filename"] = "{0}.xlsx".format(filename)
	frappe.response["filecontent"] = make_xlsx(data, "TA Account Data").getvalue()
	frappe.response["type"] = "binary"
	frappe.response["content_type"] = (
		"application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
	)


@frappe.whitelist()
def fetch_ta_accounts(ta_month):
	"""Fetch Finacle accounts for the month into TA Account Data.

	Re-running for a month replaces that month's account data.
	"""
	if not can_process_ta():
		frappe.throw(_("Only TA Manager / MIS User / System Manager can fetch TA data."))

	month_start, month_end = parse_ta_month(ta_month)
	rule = get_ta_rule_config()
	dd_schemes = tuple(rule["eligible_schemes_bde"])
	installment_schemes = tuple(rule["eligible_schemes_bdo"])
	schemes = tuple(dict.fromkeys(dd_schemes + installment_schemes))

	conn = None
	try:
		conn = _finacle_connection()
		cursor = conn.cursor(cursor_factory=RealDictCursor)
		cursor.execute(
			TA_QUERY,
			{
				"month_start": month_start,
				"month_end": month_end,
				"schemes": schemes,
				"dd_schemes": dd_schemes,
				"installment_schemes": installment_schemes,
			},
		)
		rows = cursor.fetchall()
	except Exception:
		frappe.log_error(frappe.get_traceback(), "TA Finacle Fetch Failed")
		frappe.throw(_("Could not fetch data from Finacle. Check Error Log."))
	finally:
		if conn:
			conn.close()

	if not rows:
		frappe.throw(
			_("No accounts returned from Finacle for {0}. Nothing saved.").format(ta_month)
		)

	employee_map = get_employee_map()

	now = now_datetime()
	frappe.db.delete("TA Account Data", {"ta_month": ta_month})

	columns = [
		"name",
		"ta_month",
		"account_no",
		"acct_name",
		"cif_id",
		"acct_opn_date",
		"trn_date",
		"acct_cls_flg",
		"sol_id",
		"schm_code",
		"ta_category",
		"deposit_amount",
		"month_end_balance",
		"demand",
		"coll_percent",
		"rm_id",
		"auth_id",
		"employee",
		"employee_name",
		"exclusion_reason",
		"owner",
		"creation",
		"modified",
		"modified_by",
		"docstatus",
	]
	column_sql = ", ".join("`{0}`".format(c) for c in columns)
	row_placeholder = "({0})".format(", ".join(["%s"] * len(columns)))

	chunk = []
	seen_accounts = set()
	for row in rows:
		account_no = str(row.get("account_no") or "").strip()
		if not account_no or account_no in seen_accounts:
			continue
		seen_accounts.add(account_no)

		employee = resolve_employee(row.get("auth_id"), employee_map)
		chunk.append(
			(
				"TA-{0}-{1}".format(ta_month, account_no),
				ta_month,
				account_no,
				str(row.get("acct_name") or "").strip() or None,
				str(row.get("cif_id") or "") or None,
				row.get("acct_opn_date"),
				row.get("trn_date") or month_end,
				str(row.get("acct_cls_flg") or "") or None,
				str(row.get("sol_id") or "") or None,
				str(row.get("schm_code") or "") or None,
				ta_category_from_schm(row.get("schm_code")),
				float(row.get("deposit_amount") or 0),
				float(row.get("month_end_balance") or 0),
				float(row.get("demand") or 0) if row.get("demand") is not None else None,
				float(row.get("coll_percent")) if row.get("coll_percent") is not None else None,
				str(row.get("rm_id") or "") or None,
				str(row.get("auth_id") or "") or None,
				employee["name"] if employee else None,
				employee.get("employee_name") if employee else None,
				None,
				frappe.session.user,
				now,
				now,
				frappe.session.user,
				0,
			)
		)

	for start in range(0, len(chunk), 200):
		batch = chunk[start : start + 200]
		frappe.db.sql(
			"INSERT INTO `tabTA Account Data` ({0}) VALUES {1}".format(
				column_sql,
				", ".join([row_placeholder] * len(batch)),
			),
			tuple(value for row in batch for value in row),
		)

	frappe.db.commit()
	return {"status": "success", "ta_month": ta_month, "count": len(chunk)}
