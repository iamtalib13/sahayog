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
		if (!document.getElementById('exit-employees-btn-styles')) {
			$('<style id="exit-employees-btn-styles">' +
				'.exit-emp-btn { --btn-bg: #fff5f5; --btn-color: #c53030; --btn-border: #feb2b2; --btn-hover-bg: #c53030; --btn-shadow: rgba(197, 48, 48, 0.35); position: relative; overflow: hidden; background-color: var(--btn-bg) !important; color: var(--btn-color) !important; border: 1px solid var(--btn-border) !important; transition: all 0.2s ease; }' +
				'.exit-emp-download { --btn-bg: #ebf8ff; --btn-color: #2b6cb0; --btn-border: #90cdf4; --btn-hover-bg: #2b6cb0; --btn-shadow: rgba(43, 108, 176, 0.35); }' +
				'.exit-emp-btn::before { content: ""; position: absolute; top: 0; left: -100%; width: 60%; height: 100%; background: linear-gradient(120deg, transparent, rgba(255,255,255,0.6), transparent); transition: left 1.1s ease; }' +
				'.exit-emp-btn:hover::before { left: 120%; }' +
				'.exit-emp-btn:hover { background-color: var(--btn-hover-bg) !important; color: #ffffff !important; border-color: var(--btn-hover-bg) !important; box-shadow: 0 2px 8px var(--btn-shadow); }' +
			'</style>').appendTo('head');
		}
		// Add a button to clear filters
		let $clear_btn = report.page.add_inner_button(__('Clear Filters'), function(){
			report.filters.forEach(f => f.set_value(''));
			report.refresh();
		});
		$clear_btn.addClass('exit-emp-btn');
		// add a button to download the report
		let $download_btn = report.page.add_inner_button(__('Download Report'), function(){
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
		$download_btn.addClass('exit-emp-btn exit-emp-download');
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
