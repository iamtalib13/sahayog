// Copyright (c) 2026, Developer Team and contributors
// For license information, please see license.txt

frappe.query_reports["Exit Employees"] = {
	"filters": [
		{"fieldname": "from_date", "label": __("From Date"), "fieldtype": "Date", "default": frappe.datetime.get_today()},
		{"fieldname": "to_date", "label": __("To Date"), "fieldtype": "Date", "default": frappe.datetime.get_today()},
		{"fieldname": "branch", "label": __("Branch"), "fieldtype": "Link", "options": "Sahayog Branch"},
		{"fieldname": "designation", "label": __("Designation"), "fieldtype": "Link", "options": "Designation"},
		{"fieldname": "employee", "label": __("Employee"), "fieldtype": "Link", "options": "Employee"},
		{"fieldname": "status", "label": __("Status"), "fieldtype": "Select", "options": "\nActive\nInactive\nSuspend\nLeft"},
		{"fieldname": "relieving_date", "label": __("Relieving Date"), "fieldtype": "Date"}
	],
	"onload": function(report){
		// Add a button to clear filters
		report.page.add_inner_button(__('Clear Filters'), function(){
			report.filters.forEach(f => f.set_value(''));
			report.refresh();
		});
		// add a button to download the report
		report.page.add_inner_button(__('Download Report'), function(){
			let filters = report.get_values();
			frappe.call({
				method: "sahayog.sahayog.report.exit_employees.exit_employees.download_csv",
				args: {filters: JSON.stringify(filters)},
				callback: function(r){
					if (r.message) {
						let blob = new Blob([r.message], {type: "text/csv;charset=utf-8;"});
						let link = document.createElement("a");
						link.href = URL.createObjectURL(blob);
						link.download = "exit_employees.csv";
						link.click();
					}
				}
			});
	});
	// Hide Frappe standard Actions dropdown button
		let hide_actions_interval = setInterval(() => {
			let $actions = report.page.wrapper.find('.actions-btn-group, [data-label="Actions"]');
			if ($actions.length) {
				$actions.attr('style', 'display: none !important');
			}
		}, 50);
		setTimeout(() => clearInterval(hide_actions_interval), 2000);

}
};
