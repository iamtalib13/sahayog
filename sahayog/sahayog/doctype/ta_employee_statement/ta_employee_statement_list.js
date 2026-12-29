// Copyright (c) 2026, Developer Team and contributors
// For license information, please see license.txt

frappe.listview_settings["TA Employee Statement"] = {
	onload(listview) {
		const hasMonthFilter = () =>
			(listview.filter_area.get() || []).some((f) => f[1] === "ta_month");

		if (hasMonthFilter()) return;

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
				if (latest && !hasMonthFilter()) {
					listview.filter_area.add([
						["TA Employee Statement", "ta_month", "=", latest],
					]);
				}
			},
		});
	},
};
