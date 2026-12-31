// Copyright (c) 2026, Developer Team and contributors
// For license information, please see license.txt

frappe.query_reports["Detailed Branch Visit Report"] = {
	filters: [
		{
			fieldname: "from_date",
			label: __("From Date"),
			fieldtype: "Date",
		},
		{
			fieldname: "to_date",
			label: __("To Date"),
			fieldtype: "Date",
		},
		{
			fieldname: "branch",
			label: __("Branch"),
			fieldtype: "Link",
			options: "Sahayog Branch",
		},
		{
			fieldname: "zone",
			label: __("Zone"),
			fieldtype: "Link",
			options: "Zone",
		},
		{
			fieldname: "region",
			label: __("Region"),
			fieldtype: "Link",
			options: "Region",
		},
		{
			fieldname: "district",
			label: __("District"),
			fieldtype: "Link",
			options: "District",
		},
		{
			fieldname: "department",
			label: __("Department"),
			fieldtype: "Data",
			read_only: frappe.session.user !== "Administrator" && !(frappe.user_roles || []).includes("System Manager") ? 1 : 0,
		},
		{
			fieldname: "status",
			label: __("Status"),
			fieldtype: "Select",
			options: "\nDraft\nPending from BM\nPending from CFO\nAccepted by CFO",
		},
		{
			fieldname: "visited_by",
			label: __("Visited By"),
			fieldtype: "Link",
			options: "Employee",
		},
		{
			fieldname: "branch_head",
			label: __("Branch Head"),
			fieldtype: "Data",
		},
	],
};
