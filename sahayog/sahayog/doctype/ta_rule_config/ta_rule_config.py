# Copyright (c) 2026, Developer Team and contributors
# For license information, please see license.txt

import re

import frappe
from frappe.model.document import Document


class TARuleConfig(Document):
	pass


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
	"use_finacle_migration": 1,
}


def parse_scheme_codes(value):
	"""'2004, 2005' -> ['2004', '2005']."""
	return [code for code in re.split(r"[\s,]+", str(value or "").strip()) if code]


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
	config["use_finacle_migration"] = (
		1 if int(config["use_finacle_migration"] or 0) else 0
	)

	config["eligible_schemes_bdo"] = parse_scheme_codes(config["eligible_schemes_bdo"])
	config["eligible_schemes_bde"] = parse_scheme_codes(config["eligible_schemes_bde"])
	if not config["eligible_schemes_bdo"]:
		config["eligible_schemes_bdo"] = parse_scheme_codes(DEFAULTS["eligible_schemes_bdo"])
	if not config["eligible_schemes_bde"]:
		config["eligible_schemes_bde"] = parse_scheme_codes(DEFAULTS["eligible_schemes_bde"])

	return config
