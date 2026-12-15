// Copyright (c) 2026, Developer Team and contributors
// For license information, please see license.txt

frappe.query_reports["Swayam Sevika Referral Bonus report"] = {
	filters: [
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
			fieldtype: "Link",
			options: "District",
		},
		{
			fieldname: "branch",
			label: "Branch",
			fieldtype: "Link",
			options: "Sahayog Branch",
		},
		{
			fieldname: "form_status",
			label: "Form Status",
			fieldtype: "Select",
			options:
				"\nDraft\nPending Under Verification\nApproved\nRejected\nBonus Credited",
		},
	],
};
