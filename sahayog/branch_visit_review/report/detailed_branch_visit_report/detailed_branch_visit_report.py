# Copyright (c) 2026, Developer Team and contributors
# For license information, please see license.txt

import frappe
from frappe import _


def execute(filters=None):
	filters = frappe._dict(filters or {})
	columns = get_columns()
	data = get_data(filters)
	return columns, data


def get_columns():
	return [
		{
			"label": _("ID"),
			"fieldname": "name",
			"fieldtype": "Link",
			"options": "Branch Visit Review",
			"width": 180,
		},
		{"label": _("Visit Date"), "fieldname": "visit_date", "fieldtype": "Date", "width": 100},
		# {"label": _("Status"), "fieldname": "status", "fieldtype": "Data", "width": 130},
		{
			"label": _("Branch"),
			"fieldname": "branch",
			"fieldtype": "Link",
			"options": "Sahayog Branch",
			"width": 120,
		},
		{"label": _("Branch Name"), "fieldname": "branch_code", "fieldtype": "Data", "width": 140},
		{"label": _("District"), "fieldname": "district", "fieldtype": "Link", "options": "District", "width": 120},
		{"label": _("Region"), "fieldname": "region", "fieldtype": "Link", "options": "Region", "width": 120},
		{"label": _("Zone"), "fieldname": "zone", "fieldtype": "Link", "options": "Zone", "width": 100},
		{"label": _("Branch Is"), "fieldname": "branch_is", "fieldtype": "Data", "width": 90},
		{
			"label": _("Visited By"),
			"fieldname": "visited_by",
			"fieldtype": "Link",
			"options": "Employee",
			"width": 120,
		},
		{"label": _("Visitor Name"), "fieldname": "visitor_name", "fieldtype": "Data", "width": 150},
		{"label": _("Department"), "fieldname": "department", "fieldtype": "Data", "width": 130},
		{"label": _("Branch Manager"), "fieldname": "branch_head", "fieldtype": "Data", "width": 160},
		{"label": _("Visit Duration"), "fieldname": "visit_duration", "fieldtype": "Data", "width": 110},
		{
			"label": _("Template"),
			"fieldname": "template",
			"fieldtype": "Link",
			"options": "Branch Visit Template",
			"width": 160,
		},
		{"label": _("Overall Assessment"), "fieldname": "overall_assessment", "fieldtype": "Data", "width": 140},
		{"label": _("Visitor Sign-Off"), "fieldname": "visitor_signoff", "fieldtype": "Check", "width": 110},
		{"label": _("Visitor Signed At"), "fieldname": "visitor_signed_at", "fieldtype": "Datetime", "width": 160},
		{"label": _("Branch Head Sign-Off"), "fieldname": "branch_head_signoff", "fieldtype": "Check", "width": 140},
		{"label": _("Branch Head Signed At"), "fieldname": "branch_head_signed_at", "fieldtype": "Datetime", "width": 170},
		# {"label": _("Key Strengths"), "fieldname": "key_strengths", "fieldtype": "Small Text", "width": 220},
		# {"label": _("Areas Requiring Attention"), "fieldname": "areas_requiring_attention", "fieldtype": "Small Text", "width": 220},
		# {"label": _("Leadership Remarks"), "fieldname": "leadership_remarks", "fieldtype": "Data", "width": 220},
		{"label": _("Owner"), "fieldname": "owner", "fieldtype": "Link", "options": "User", "width": 160},
		{"label": _("Created On"), "fieldname": "creation", "fieldtype": "Datetime", "width": 160},
		{"label": _("Modified On"), "fieldname": "modified", "fieldtype": "Datetime", "width": 160},
	]


def get_data(filters):
	conditions = []
	values = {}

	if filters.get("from_date"):
		conditions.append("visit_date >= %(from_date)s")
		values["from_date"] = filters["from_date"]

	if filters.get("to_date"):
		conditions.append("visit_date <= %(to_date)s")
		values["to_date"] = filters["to_date"]

	for field in ("branch", "zone", "region", "district", "department", "status", "visited_by", "branch_head"):
		if filters.get(field):
			conditions.append(f"{field} = %({field})s")
			values[field] = filters[field]

	where_clause = "where " + " and ".join(conditions) if conditions else ""

	return frappe.db.sql(
		f"""
		select
			name,
			visit_date,
			-- status,
			branch,
			branch_code,
			district,
			region,
			zone,
			branch_is,
			visited_by,
			visitor_name,
			department,
			branch_head,
			visit_duration,
			template,
			overall_assessment,
			visitor_signoff,
			visitor_signed_at,
			branch_head_signoff,
			branch_head_signed_at,
			-- key_strengths,
			-- areas_requiring_attention,
			-- leadership_remarks,
			owner,
			creation,
			modified
		from `tabBranch Visit Review`
		{where_clause}
		order by visit_date desc, modified desc
		""",
		values,
		as_dict=True,
	)
