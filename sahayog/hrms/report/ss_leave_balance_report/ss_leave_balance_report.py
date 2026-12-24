import frappe
from frappe.utils import flt


def execute(filters=None):
    filters = filters or {}

    columns = [
        {"label": "Employee Code", "fieldname": "employee", "fieldtype": "Link", "options": "Employee", "width": 120},
        {"label": "Employee Name", "fieldname": "employee_name", "fieldtype": "Data", "width": 180},
        {"label": "Branch", "fieldname": "branch", "fieldtype": "Data", "width": 150},
        {"label": "Department", "fieldname": "department", "fieldtype": "Data", "width": 140},
        {"label": "Leave Type", "fieldname": "leave_type", "fieldtype": "Data", "width": 130},
        {"label": "Allocated", "fieldname": "total_leaves_allocated", "fieldtype": "Float", "width": 90},
        {"label": "Used", "fieldname": "used_leaves", "fieldtype": "Float", "width": 80},
        {"label": "Balance", "fieldname": "unused_leaves", "fieldtype": "Float", "width": 80},
        {"label": "Carry Forwarded", "fieldname": "carry_forwarded_leaves_count", "fieldtype": "Float", "width": 130},
    ]

    conditions = "AND e.custom_is_support_staff = 1"
    from sahayog.api.attendance import _zone_scope_sols
    _zone_sols = _zone_scope_sols(frappe.session.user)
    if _zone_sols is not None:
        filters["zone_sols"] = tuple(_zone_sols) or ("__none__",)
        conditions += " AND e.sahayog_branch IN %(zone_sols)s"
    if filters.get("employee"):
        conditions += " AND la.employee = %(employee)s"
    if filters.get("branch"):
        conditions += " AND e.sahayog_branch = %(branch)s"
    if filters.get("leave_type"):
        conditions += " AND la.leave_type = %(leave_type)s"

    data = frappe.db.sql(f"""
        SELECT
            la.employee,
            e.employee_name,
            sb.name as _sol_id,
            sb.branch as branch,
            e.department,
            la.leave_type,
            la.carry_forwarded_leaves_count,
            la.from_date,
            la.to_date,
            -- Total credited so far (initial + monthly accrual + carry forward)
            COALESCE((
                SELECT SUM(lle.leaves)
                FROM `tabLeave Ledger Entry` lle
                WHERE lle.employee = la.employee
                  AND lle.leave_type = la.leave_type
                  AND lle.docstatus = 1
                  AND lle.is_expired = 0
                  AND lle.leaves > 0
                  AND lle.from_date >= la.from_date
                  AND lle.from_date <= la.to_date
            ), 0) AS total_leaves_allocated,
            -- Net available = credits minus debits (approved leave applications)
            COALESCE((
                SELECT SUM(lle.leaves)
                FROM `tabLeave Ledger Entry` lle
                WHERE lle.employee = la.employee
                  AND lle.leave_type = la.leave_type
                  AND lle.docstatus = 1
                  AND lle.is_expired = 0
                  AND lle.from_date >= la.from_date
                  AND lle.from_date <= la.to_date
            ), 0) AS unused_leaves
        FROM `tabLeave Allocation` la
        INNER JOIN `tabEmployee` e ON e.name = la.employee
        LEFT JOIN `tabSahayog Branch` sb ON sb.name = e.sahayog_branch
        WHERE la.docstatus = 1
            AND %(today)s BETWEEN la.from_date AND la.to_date
            {conditions}
        ORDER BY CAST(REGEXP_REPLACE(e.name, '[^0-9]', '') AS UNSIGNED), e.name, la.leave_type
    """, {**filters, "today": frappe.utils.today()}, as_dict=1)

    for row in data:
        row["used_leaves"] = round(
            flt(row["total_leaves_allocated"]) - flt(row["unused_leaves"]), 2
        )


    from sahayog.api.employee_creation import format_branch_display
    for row in data:
        if row.get("branch") is not None:
            row["branch"] = format_branch_display(row.get("_sol_id"), row.get("branch"))

    for row in data:
        row.pop("_sol_id", None)

    return columns, data
