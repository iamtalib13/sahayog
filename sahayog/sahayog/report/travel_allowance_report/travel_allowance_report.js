// Copyright (c) 2026, Developer Team and contributors
// For license information, please see license.txt

const TA_YEAR_OPTIONS = (() => {
	const options = [];
	const currentYear = new Date().getFullYear();
	for (let year = currentYear; year >= currentYear - 10; year--) {
		options.push({ label: String(year), value: String(year) });
	}
	return options;
})();

const TA_MONTH_OPTIONS = [
	{ label: __("January"), value: "01" },
	{ label: __("February"), value: "02" },
	{ label: __("March"), value: "03" },
	{ label: __("April"), value: "04" },
	{ label: __("May"), value: "05" },
	{ label: __("June"), value: "06" },
	{ label: __("July"), value: "07" },
	{ label: __("August"), value: "08" },
	{ label: __("September"), value: "09" },
	{ label: __("October"), value: "10" },
	{ label: __("November"), value: "11" },
	{ label: __("December"), value: "12" },
];

function parse_ta_month(value) {
	const match = /^(\d{4})-(\d{2})$/.exec(String(value || "").trim());
	if (!match) return null;
	return { year: match[1], month: match[2] };
}

function set_ta_year_month_filters(report, value) {
	const parsed = parse_ta_month(value);
	if (!parsed) return false;
	report.set_filter_value("year", parsed.year);
	report.set_filter_value("month", parsed.month);
	return true;
}

frappe.query_reports["Travel Allowance Report"] = {
	onload(report) {
		report.page.add_inner_button(__("Download"), () => {
			report.export_report();
		});

		const legacy_month = report.get_filter_value("ta_month");
		if (parse_ta_month(legacy_month)) {
			set_ta_year_month_filters(report, legacy_month);
			report.set_filter_value("ta_month", "");
			return;
		}

		if (report.get_filter_value("year") && report.get_filter_value("month")) {
			return;
		}

		const apply_month = (month) => {
			if (set_ta_year_month_filters(report, month)) {
				report.refresh();
			}
		};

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
					apply_month(latest);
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
							apply_month(fallback);
						},
					});
				}
			},
		});
	},
	filters: [
		{
			fieldname: "ta_month",
			label: "TA Month",
			fieldtype: "Data",
			hidden: 1,
		},
		{
			fieldname: "year",
			label: __("Year"),
			fieldtype: "Select",
			options: TA_YEAR_OPTIONS,
		},
		{
			fieldname: "month",
			label: __("Month"),
			fieldtype: "Select",
			options: TA_MONTH_OPTIONS,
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
