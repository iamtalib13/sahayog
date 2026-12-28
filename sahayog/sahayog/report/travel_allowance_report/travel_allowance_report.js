// Copyright (c) 2026, Developer Team and contributors
// For license information, please see license.txt

frappe.query_reports["Travel Allowance Report"] = {
	onload(report) {
		report.page.add_inner_button(__("Download"), () => {
			report.export_report();
		});

		const can_process =
			frappe.user.has_role("System Manager") ||
			frappe.user.has_role("MIS User") ||
			frappe.user.has_role("TA Manager");
		if (!can_process) return;

		function prompt_month(title, callback) {
			frappe.prompt(
				[
					{
						label: __("TA Month (YYYY-MM)"),
						fieldname: "ta_month",
						fieldtype: "Data",
						reqd: 1,
						default: report.get_filter_value("ta_month") || "",
					},
				],
				(values) => callback(values.ta_month),
				title,
				__("Proceed")
			);
		}

		report.page.add_inner_button(__("Fetch Finacle Data"), () => {
			prompt_month(__("Fetch Finacle Data"), (ta_month) => {
				frappe.call({
					method:
						"sahayog.sahayog.doctype.ta_account_snapshot.ta_account_snapshot.fetch_ta_accounts",
					args: { ta_month },
					freeze: true,
					freeze_message: __("Fetching accounts from Finacle..."),
					callback: (r) => {
						if (r.message) {
							frappe.show_alert(
								__("Fetched {0} accounts for {1}.", [
									r.message.count,
									r.message.ta_month,
								])
							);
						}
					},
				});
			});
		});

		report.page.add_inner_button(__("Calculate TA"), () => {
			prompt_month(__("Calculate TA"), (ta_month) => {
				frappe.call({
					method:
						"sahayog.sahayog.doctype.ta_employee_summary.ta_employee_summary.calculate_ta",
					args: { ta_month },
					freeze: true,
					freeze_message: __("Calculating TA..."),
					callback: (r) => {
						if (r.message) {
							frappe.show_alert(
								__("TA calculated for {0} employees.", [r.message.employees])
							);
							report.set_filter_value("ta_month", ta_month);
							report.refresh();
						}
					},
				});
			});
		});

		report.page.add_inner_button(__("Export TTUM"), () => {
			prompt_month(__("Export TTUM"), (ta_month) => {
				window.open(
					"/api/method/sahayog.sahayog.doctype.ta_employee_summary.ta_employee_summary.export_ttum?ta_month=" +
						encodeURIComponent(ta_month)
				);
			});
		});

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
