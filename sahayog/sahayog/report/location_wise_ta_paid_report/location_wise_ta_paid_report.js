// Copyright (c) 2026, Developer Team and contributors
// For license information, please see license.txt

frappe.query_reports["Location Wise TA Paid Report"] = {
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
			fieldname: "employee",
			label: "Employee",
			fieldtype: "Link",
			options: "Employee",
		},
	],
};
