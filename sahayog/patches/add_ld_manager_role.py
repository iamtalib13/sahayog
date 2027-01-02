# Copyright (c) 2026, Developer Team and contributors
# Patch: create the portal-only L&D Manager role and grant L&D doctype perms.

import frappe

ROLE = "L&D Manager"

DOCTYPE_PERMS = {
	"Training": {
		"read": 1,
		"write": 1,
		"create": 1,
		"delete": 1,
		"email": 1,
		"print": 1,
		"report": 1,
		"export": 1,
		"select": 1,
		"share": 1,
	},
	"Branch Visit Report": {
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
}


def execute():
	if not frappe.db.exists("Role", ROLE):
		role = frappe.new_doc("Role")
		role.role_name = ROLE
		role.desk_access = 0
		role.insert(ignore_permissions=True)
	elif frappe.db.get_value("Role", ROLE, "desk_access"):
		# Portal-only: never grant Desk access.
		frappe.db.set_value("Role", ROLE, "desk_access", 0, update_modified=False)

	for doctype, perms in DOCTYPE_PERMS.items():
		if not frappe.db.exists("DocType", doctype):
			continue

		existing = frappe.db.get_value(
			"DocPerm",
			{
				"parent": doctype,
				"parenttype": "DocType",
				"parentfield": "permissions",
				"role": ROLE,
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
					"role": ROLE,
					"permlevel": 0,
					**perms,
				}
			)
			doc.insert(ignore_permissions=True)
		frappe.clear_cache(doctype=doctype)

	frappe.db.commit()
