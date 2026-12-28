import frappe
from frappe.utils import fmt_money


def get_context(context):
	if frappe.session.user == "Guest":
		frappe.local.flags.redirect_location = "/login"
		raise frappe.Redirect

	context.no_cache = 1
	context.title = "My Travel Allowance"
	context.employee = frappe.db.get_value(
		"Employee",
		{"user_id": frappe.session.user},
		["name", "employee_name", "designation", "employee_number"],
		as_dict=True,
	)

	rows = []
	if context.employee:
		records = frappe.get_all(
			"TA Employee Summary",
			filters={"employee": context.employee.name, "docstatus": 1},
			fields=[
				"ta_month",
				"role",
				"dd_ac",
				"rd_ac",
				"smbg_ac",
				"total_ac",
				"eligible_ac",
				"total_ta",
				"status",
				"paid_date",
			],
			order_by="ta_month desc",
			limit_page_length=0,
		)
		for row in records:
			rows.append(
				{
					"ta_month": row.ta_month,
					"role": row.role or "",
					"dd_ac": row.dd_ac or 0,
					"rd_ac": row.rd_ac or 0,
					"smbg_ac": row.smbg_ac or 0,
					"total_ac": row.total_ac or 0,
					"eligible_ac": row.eligible_ac or 0,
					"total_ta": fmt_money(row.total_ta or 0, currency="INR"),
					"status": row.status or "",
					"paid_date": str(row.paid_date) if row.paid_date else "—",
				}
			)
	context.rows = rows
