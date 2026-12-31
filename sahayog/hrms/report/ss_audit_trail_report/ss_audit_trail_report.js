frappe.query_reports["SS Audit Trail Report"] = {
	"filters": [
		{
			"fieldname": "from_date",
			"label": __("From Date"),
			"fieldtype": "Date",
			"default": frappe.datetime.month_start(),
		},
		{
			"fieldname": "to_date",
			"label": __("To Date"),
			"fieldtype": "Date",
			"default": frappe.datetime.get_today(),
		},
		{
			"fieldname": "user",
			"label": __("User"),
			"fieldtype": "Link",
			"options": "User",
		},
		{
			"fieldname": "event_type",
			"label": __("Event"),
			"fieldtype": "Select",
			"options": [
				"",
				"Attendance",
				"Check-in/Out",
				"Regularization",
				"Leave",
				"Employee",
				"Employee Exit",
				"Creation Request",
			],
			"default": "",
		},
		{
			"fieldname": "employee",
			"label": __("Employee Concerned"),
			"fieldtype": "Link",
			"options": "Employee",
		},
	],
};
