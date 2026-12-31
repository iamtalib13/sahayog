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

const TA_BACKGROUND_EXPORT_ROW_THRESHOLD = 5000;
const TA_BACKGROUND_EXPORT_POLL_INTERVAL = 2000;

let ta_export_in_progress = false;
let ta_export_poll_timer = null;
let ta_export_poll_export_id = null;
let ta_export_status_dialog = null;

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

function clear_ta_export_polling() {
	if (ta_export_poll_timer) {
		clearInterval(ta_export_poll_timer);
		ta_export_poll_timer = null;
	}
	ta_export_poll_export_id = null;
}

function get_ta_export_status_dialog() {
	if (!ta_export_status_dialog) {
		ta_export_status_dialog = new frappe.ui.Dialog({
			title: __("Preparing Download"),
			fields: [{ fieldtype: "HTML", fieldname: "ta_export_status" }],
			primary_action_label: __("Close"),
			primary_action() {
				ta_export_status_dialog.hide();
			},
		});
	}
	ta_export_status_dialog.show();
	return ta_export_status_dialog;
}

function set_ta_export_dialog_content(title, html) {
	const dialog = get_ta_export_status_dialog();
	dialog.set_title(title);
	dialog.fields_dict.ta_export_status.$wrapper.html(html);
	return dialog;
}

function render_ta_export_progress(row_count) {
	const rows = Number(row_count) || 0;
	const minutes = Math.max(1, Math.ceil(rows / 10000));
	const estimate =
		minutes === 1 ? __("about 1 minute") : __("about {0} minutes", [minutes]);
	const html = `
		<div class="ta-export-status text-center" style="padding: 8px 0;">
			<div class="mb-3">
				<span class="fa fa-spinner fa-spin fa-2x text-primary"></span>
			</div>
			<p class="text-medium mb-2">
				${__("Generating download for {0} rows...", [rows.toLocaleString()])}
			</p>
			<p class="text-muted mb-2">${__("Estimated time: {0}", [estimate])}</p>
			<div class="progress">
				<div class="progress-bar progress-bar-striped active" role="progressbar" style="width: 100%"></div>
			</div>
			<p class="small text-muted mt-3 mb-0">
				${__("Please keep this page open. The download link will appear here when the file is ready.")}
			</p>
		</div>`;
	set_ta_export_dialog_content(__("Preparing Download"), html);
}

function render_ta_export_success(status) {
	const rows = Number(status.row_count) || 0;
	const message = status.elapsed_seconds
		? __(
				"Your report with {0} rows has been generated successfully in {1} seconds.",
				[rows.toLocaleString(), status.elapsed_seconds]
		  )
		: __("Your report with {0} rows has been generated successfully.", [
				rows.toLocaleString(),
		  ]);
	const file_url = frappe.utils.escape_html(status.file_url || "#");
	const file_name = frappe.utils.escape_html(
		status.file_name || __("Travel Allowance Report")
	);
	const html = `
		<div class="ta-export-status text-center" style="padding: 8px 0;">
			<div class="mb-2" style="font-size: 36px; color: var(--green-500);">
				<span class="fa fa-check-circle"></span>
			</div>
			<h4 class="mb-2">${__("Download Ready")}</h4>
			<p class="text-muted mb-3">${message}</p>
			<a class="btn btn-primary btn-sm" href="${file_url}" target="_blank" rel="noopener">
				${__("Download File")}
			</a>
			<p class="small text-muted mt-2 mb-0">${file_name}</p>
		</div>`;
	set_ta_export_dialog_content(__("Download Ready"), html);
}

function render_ta_export_failure(message) {
	const html = `
		<div class="ta-export-status text-center" style="padding: 8px 0;">
			<div class="mb-2" style="font-size: 36px; color: var(--red-500);">
				<span class="fa fa-exclamation-circle"></span>
			</div>
			<h4 class="mb-2">${__("Download Failed")}</h4>
			<p class="text-muted mb-0">
				${frappe.utils.escape_html(
					message || __("Unable to generate the report file. Please try again.")
				)}
			</p>
		</div>`;
	set_ta_export_dialog_content(__("Download Failed"), html);
}

function start_ta_export_polling(export_id) {
	clear_ta_export_polling();
	ta_export_poll_export_id = export_id;
	let attempts = 0;
	let unknown_attempts = 0;

	ta_export_poll_timer = setInterval(() => {
		if (ta_export_poll_export_id !== export_id) return;
		attempts += 1;
		if (attempts > 900) {
			clear_ta_export_polling();
			ta_export_in_progress = false;
			render_ta_export_failure(
				__("The report is taking too long to generate. Please try again.")
			);
			return;
		}

		frappe.call({
			method:
				"sahayog.sahayog.report.travel_allowance_report.travel_allowance_report.get_background_export_status",
			args: { export_id },
			callback: (r) => {
				if (ta_export_poll_export_id !== export_id) return;
				const status = r.message || {};
				if (status.status === "success") {
					clear_ta_export_polling();
					ta_export_in_progress = false;
					render_ta_export_success(status);
				} else if (status.status === "failed") {
					clear_ta_export_polling();
					ta_export_in_progress = false;
					render_ta_export_failure(status.message);
				} else if (status.status === "unknown") {
					unknown_attempts += 1;
					if (unknown_attempts > 5) {
						clear_ta_export_polling();
						ta_export_in_progress = false;
						render_ta_export_failure(
							__("Unable to find the export status. Please try again.")
						);
					}
				} else {
					unknown_attempts = 0;
				}
			},
		});
	}, TA_BACKGROUND_EXPORT_POLL_INTERVAL);
}

function start_ta_background_export(args, row_count) {
	ta_export_in_progress = true;
	render_ta_export_progress(row_count);
	frappe.call({
		method:
			"sahayog.sahayog.report.travel_allowance_report.travel_allowance_report.start_background_export",
		args: { ...args, row_count },
		callback: (r) => {
			const export_id = r.message && r.message.export_id;
			if (!export_id) {
				ta_export_in_progress = false;
				render_ta_export_failure(__("Unable to start background export."));
				return;
			}
			start_ta_export_polling(export_id);
		},
		error: () => {
			ta_export_in_progress = false;
			render_ta_export_failure(__("Unable to start background export."));
		},
	});
}

function get_ta_export_args(report, values) {
	const filters = report.get_filter_values(true);
	const boolean_labels = { 1: __("Yes"), 0: __("No") };
	const applied_filters = {};

	for (const [key, value] of Object.entries(filters)) {
		const df = report.get_filter(key).df;
		if (!df.hidden_due_to_dependency) {
			applied_filters[df.label] =
				df.fieldtype === "Check" ? boolean_labels[value] : value;
		}
	}

	const visible_idx = report.datatable?.bodyRenderer.visibleRowIndices || [];
	if (visible_idx.length + 1 === report.data?.length) {
		visible_idx.push(visible_idx.length);
	}

	return {
		report_name: report.report_name,
		file_format_type: values.file_format,
		filters,
		applied_filters,
		visible_idx,
		custom_columns: report.custom_columns?.length ? report.custom_columns : [],
		csv_delimiter: values.csv_delimiter,
		csv_quoting: values.csv_quoting,
		include_indentation: values.include_indentation,
		include_filters: values.include_filters,
	};
}

function open_ta_export_dialog(report) {
	if (ta_export_in_progress || ta_export_poll_timer) {
		if (ta_export_status_dialog) {
			ta_export_status_dialog.show();
		}
		return;
	}

	const extra_fields = [];
	if (report.tree_report) {
		extra_fields.push({
			label: __("Include indentation"),
			fieldname: "include_indentation",
			fieldtype: "Check",
		});
	}
	if (report.filters.length > 0) {
		extra_fields.push({
			label: __("Include filters"),
			fieldname: "include_filters",
			fieldtype: "Check",
		});
	}

	const dialog = frappe.report_utils.get_export_dialog(
		__(report.report_name),
		extra_fields,
		(values) => {
			const row_count = (report.data || []).length;
			const args = get_ta_export_args(report, values);
			dialog.hide();

			if (typeof report.make_access_log === "function") {
				report.make_access_log("Export", values.file_format);
			}

			if (row_count > TA_BACKGROUND_EXPORT_ROW_THRESHOLD) {
				start_ta_background_export(args, row_count);
			} else {
				open_url_post(frappe.request.url, {
					cmd: "frappe.desk.query_report.export_query",
					...args,
					export_in_background: 0,
				});
			}
		}
	);

	dialog.set_df_property("export_in_background", "hidden", 1);
	dialog.show();
}

frappe.query_reports["Travel Allowance Report"] = {
	onload(report) {
		report.export_report = () => open_ta_export_dialog(report);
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
