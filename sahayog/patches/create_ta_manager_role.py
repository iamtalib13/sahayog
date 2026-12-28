# Copyright (c) 2026, Developer Team and contributors
# Patch: create TA Manager role and grant TA doctype/report permissions.

import frappe

TA_ROLE = "TA Manager"

DOCTYPE_PERMS = {
	"TA Rule Config": {
		"read": 1,
		"write": 1,
		"create": 1,
		"email": 1,
		"print": 1,
		"share": 1,
	},
	"TA Account Snapshot": {
		"read": 1,
		"write": 1,
		"create": 1,
		"delete": 1,
		"email": 1,
		"print": 1,
		"report": 1,
		"export": 1,
		"share": 1,
	},
	"TA Employee Summary": {
		"read": 1,
		"write": 1,
		"create": 1,
		"delete": 1,
		"submit": 1,
		"cancel": 1,
		"amend": 1,
		"email": 1,
		"print": 1,
		"report": 1,
		"export": 1,
		"share": 1,
	},
}

TA_REPORTS = (
	"Travel Allowance Report",
	"Location Wise TA Paid Report",
)


def execute():
	if not frappe.db.exists("Role", TA_ROLE):
		role = frappe.new_doc("Role")
		role.role_name = TA_ROLE
		role.desk_access = 1
		role.insert(ignore_permissions=True)

	for doctype, perms in DOCTYPE_PERMS.items():
		if not frappe.db.exists("DocType", doctype):
			continue

		existing = frappe.db.get_value(
			"DocPerm",
			{
				"parent": doctype,
				"parenttype": "DocType",
				"parentfield": "permissions",
				"role": TA_ROLE,
				"permlevel": 0,
			},
			"name",
		)
		if existing:
			frappe.db.set_value("DocPerm", existing, perms, update_modified=False)
		else:
			doc = frappe.get_doc(
				{
					"doctype": "DocPerm",
					"parent": doctype,
					"parenttype": "DocType",
					"parentfield": "permissions",
					"role": TA_ROLE,
					"permlevel": 0,
					**perms,
				}
			)
			doc.insert(ignore_permissions=True)
		frappe.clear_cache(doctype=doctype)

	for report in TA_REPORTS:
		if not frappe.db.exists("Report", report):
			continue
		exists = frappe.db.exists(
			"Has Role",
			{
				"parent": report,
				"parenttype": "Report",
				"parentfield": "roles",
				"role": TA_ROLE,
			},
		)
		if not exists:
			frappe.get_doc(
				{
					"doctype": "Has Role",
					"parent": report,
					"parenttype": "Report",
					"parentfield": "roles",
					"role": TA_ROLE,
				}
			).insert(ignore_permissions=True)

	frappe.db.commit()
