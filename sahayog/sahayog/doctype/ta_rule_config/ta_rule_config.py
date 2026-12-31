# Copyright (c) 2026, Developer Team and contributors
# For license information, please see license.txt

import re

import frappe
from frappe import _
from frappe.model.document import Document


class TARuleConfig(Document):
	def validate(self):
		self.validate_eligible_schemes()

	def validate_eligible_schemes(self):
		from sahayog.sahayog.doctype.ta_account_data.ta_account_data import (
			ta_category_from_schm,
		)

		checks = (
			("eligible_schemes_bdo", {"RD", "SMBG"}, "BDO"),
			("eligible_schemes_bde", {"DD"}, "BDE"),
		)
		errors = []
		for fieldname, allowed_categories, role in checks:
			codes = parse_scheme_codes(self.get(fieldname))
			if not codes:
				errors.append(
					_("{0} must contain at least one scheme code.").format(fieldname)
				)
				continue
			for code in codes:
				category = ta_category_from_schm(code)
				if category == "Other":
					errors.append(
						_(
							"Scheme code {0} in {1} is not mapped to a TA category."
						).format(code, fieldname)
					)
				elif category not in allowed_categories:
					errors.append(
						_(
							"Scheme code {0} maps to {1}, which is not allowed for {2}."
						).format(code, category, role)
					)
		if errors:
			frappe.throw("<br>".join(errors))


DEFAULTS = {
	"per_account_rate": 66.66,
	"min_eligible_accounts": 15,
	"monthly_cap": 4000.0,
	"bde_min_collection_pct": 25.0,
	"eligible_schemes_bdo": "2005,2010,2011,2012,2013,2014,2015",
	"eligible_schemes_bde": "2004",
	"debit_ac_suffix": "01850190001",
	"unit_type": "RRCDM",
	"round_ta_amount": 1,
	"force_bdo_employee_codes": "",
}


def parse_scheme_codes(value):
	"""'2004, 2005' -> ['2004', '2005']."""
	return [code for code in re.split(r"[\s,]+", str(value or "").strip()) if code]


def parse_employee_codes(value):
	"""'93, 230, 123' -> {'93', '230', '123'} (numeric-normalized)."""
	codes = set()
	for token in re.split(r"[\s,]+", str(value or "").strip()):
		token = token.strip()
		if not token:
			continue
		digits = re.sub(r"\D", "", token)
		codes.add(str(int(digits)) if digits else token)
	return codes


def get_ta_rule_config():
	"""Return TA rules with safe defaults if the Single record is not saved yet."""
	config = dict(DEFAULTS)

	if frappe.db.exists("DocType", "TA Rule Config"):
		doc = frappe.get_single("TA Rule Config")
		for fieldname, default in DEFAULTS.items():
			value = doc.get(fieldname)
			if value is None or value == "":
				value = default
			config[fieldname] = value

	config["per_account_rate"] = float(config["per_account_rate"])
	config["min_eligible_accounts"] = int(config["min_eligible_accounts"])
	config["monthly_cap"] = float(config["monthly_cap"])
	config["bde_min_collection_pct"] = float(config["bde_min_collection_pct"])
	config["debit_ac_suffix"] = str(config["debit_ac_suffix"]).strip()
	config["unit_type"] = str(config["unit_type"]).strip()
	config["round_ta_amount"] = 1 if int(config["round_ta_amount"] or 0) else 0

	config["eligible_schemes_bdo"] = parse_scheme_codes(config["eligible_schemes_bdo"])
	config["eligible_schemes_bde"] = parse_scheme_codes(config["eligible_schemes_bde"])
	if not config["eligible_schemes_bdo"]:
		config["eligible_schemes_bdo"] = parse_scheme_codes(DEFAULTS["eligible_schemes_bdo"])
	if not config["eligible_schemes_bde"]:
		config["eligible_schemes_bde"] = parse_scheme_codes(DEFAULTS["eligible_schemes_bde"])

	config["force_bdo_employee_codes"] = str(
		config.get("force_bdo_employee_codes") or ""
	).strip()
	config["force_bdo_employee_set"] = parse_employee_codes(
		config["force_bdo_employee_codes"]
	)

	return config
