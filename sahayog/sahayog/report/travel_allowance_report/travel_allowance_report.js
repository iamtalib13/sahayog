// Copyright (c) 2026, Developer Team and contributors
// For license information, please see license.txt

frappe.query_reports["Travel Allowance Report"] = {
	onload(report) {
		report.page.add_inner_button(__("Download"), () => {
			report.export_report();
		});

		if (!report.get_filter_value("ta_month")) {
			frappe.call({
				method: "frappe.client.get_list",
				args: {
					doctype: "TA Employee Statement",
					fields: ["ta_month"],
					order_by: "ta_month desc",
					limit_page_length: 1,
				},
				callback: (r) => {
					const latest = r.message && r.message[0] && r.message[0].ta_month;
					if (latest) {
						report.set_filter_value("ta_month", latest);
						report.refresh();
					} else {
						frappe.call({
							method: "frappe.client.get_list",
							args: {
								doctype: "TA Account Data",
								fields: ["ta_month"],
								order_by: "ta_month desc",
								limit_page_length: 1,
							},
							callback: (r2) => {
								const fallback =
									(r2.message && r2.message[0] && r2.message[0].ta_month) ||
									frappe.datetime.get_today().slice(0, 7);
								report.set_filter_value("ta_month", fallback);
								report.refresh();
							},
						});
					}
				},
			});
		}

	},
	filters: [
		{
			fieldname: "ta_month",
			label: "TA Month (YYYY-MM)",
			fieldtype: "Data",
			description: __("Example: 2026-11"),
		},
		{
			fieldname: "zone",
			label: "Zone",
			fieldtype: "Link",
			options: "Zone",
		},
		{
			fieldname: "region",
			label: "Region",
			fieldtype: "Link",
			options: "Region",
		},
		{
			fieldname: "district",
			label: "District",
			fieldtype: "Data",
		},
		{
			fieldname: "branch",
			label: "Branch",
			fieldtype: "Link",
			options: "Sahayog Branch",
		},
		{
			fieldname: "role",
			label: "Role",
			fieldtype: "Select",
			options: "\nBDO\nBDE",
		},
		{
			fieldname: "status",
			label: "Status",
			fieldtype: "Select",
			options: "\nPayable\nNot Eligible",
		},
		{
			fieldname: "employee",
			label: "Employee",
			fieldtype: "Link",
			options: "Employee",
		},
	],
};
