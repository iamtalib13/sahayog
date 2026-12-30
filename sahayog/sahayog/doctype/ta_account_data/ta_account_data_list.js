// Copyright (c) 2026, Developer Team and contributors
// For license information, please see license.txt

function open_ta_account_export_dialog(listview) {
	const dialog = new frappe.ui.Dialog({
		title: __("Export Customer Data"),
		fields: [
			{
				fieldtype: "Select",
				fieldname: "file_format",
				label: __("File Format"),
				options: ["Excel", "CSV"],
				default: "Excel",
				reqd: 1,
				description: __(
					"All fields of TA Account Data and all rows matching the current filters will be exported."
				),
			},
		],
		primary_action_label: __("Download"),
		primary_action(values) {
			open_url_post(
				"/api/method/sahayog.sahayog.doctype.ta_account_data.ta_account_data.export_ta_account_data",
				{
					filters: JSON.stringify(listview.get_filters_for_args()),
					order_by: listview.sort_selector
						? listview.sort_selector.get_sql_string()
						: "",
					file_format: values.file_format,
				}
			);
			dialog.hide();
		},
	});
	dialog.show();
}

frappe.listview_settings["TA Account Data"] = {
	onload(listview) {
		if (frappe.model.can_export(listview.doctype)) {
			listview.page.add_inner_button(__("Export"), () => {
				open_ta_account_export_dialog(listview);
			});
		}

		const hasMonthFilter = () =>
			(listview.filter_area.get() || []).some((f) => f[1] === "ta_month");

		if (hasMonthFilter()) return;

		frappe.call({
			method: "frappe.client.get_list",
			args: {
				doctype: "TA Account Data",
				fields: ["ta_month"],
				order_by: "ta_month desc",
				limit_page_length: 1,
			},
			callback: (r) => {
				const latest = r.message && r.message[0] && r.message[0].ta_month;
				if (latest && !hasMonthFilter()) {
					listview.filter_area.add([["TA Account Data", "ta_month", "=", latest]]);
				}
			},
		});
	},
};
