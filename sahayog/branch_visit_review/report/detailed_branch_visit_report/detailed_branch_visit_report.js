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

	onload: function (report) {
		report.page.add_inner_button(__("Download"), function () {
			let dialog = new frappe.ui.Dialog({
				title: __("Download Report"),
				fields: [
					{
						fieldname: "file_type",
						label: __("File Type"),
						fieldtype: "Select",
						options: "CSV\nExcel",
						default: "Excel",
						reqd: 1,
					},
				],
				primary_action_label: __("Download"),
				primary_action(values) {
					dialog.hide();
					download_detailed_branch_visit_report(values.file_type);
				},
			});
			dialog.show();
		});
	},
};

function download_detailed_branch_visit_report(file_type) {
	const data = frappe.query_report.data || [];
	const columns = (frappe.query_report.columns || []).filter((c) => c.fieldname && !c.hidden);
	const rows = data.filter((row) => !row.is_total_row);

	if (!rows.length) {
		frappe.msgprint(__("No data to download."));
		return;
	}

	const filename = (frappe.query_report.report_name || "Report").replace(/[^a-z0-9_-]+/gi, "_");

	if (file_type === "CSV") {
		const header = columns.map((c) => c.label || c.fieldname);
		const csv_rows = [header].concat(
			rows.map((row) =>
				columns.map((c) => {
					let value = row[c.fieldname];
					if (value == null) value = "";
					return `"${String(value).replace(/"/g, '""')}"`;
				})
			)
		);
		const csv = csv_rows.map((r) => r.join(",")).join("\n");
		frappe.tools.downloadify(csv, null, filename + ".csv");
		return;
	}

	const escape_html = (value) => frappe.utils.escape_html(value == null ? "" : String(value));
	const header = columns.map((c) => `<th>${escape_html(c.label || c.fieldname)}</th>`).join("");
	const body = rows
		.map((row) => `<tr>${columns.map((c) => `<td>${escape_html(row[c.fieldname])}</td>`).join("")}</tr>`)
		.join("");
	const html = `<!DOCTYPE html><html><head><meta charset="UTF-8"></head><body><table border="1"><thead><tr>${header}</tr></thead><tbody>${body}</tbody></table></body></html>`;
	const blob = new Blob([html], { type: "application/vnd.ms-excel" });
	const link = document.createElement("a");
	link.href = URL.createObjectURL(blob);
	link.download = filename + ".xls";
	document.body.appendChild(link);
	link.click();
	document.body.removeChild(link);
	setTimeout(() => URL.revokeObjectURL(link.href), 1000);
}
