import json

import frappe
from frappe import _
from frappe.utils import add_days, flt, getdate

# Portal-relevant doctypes whose Version history feeds the audit trail.
AUDIT_DOCTYPES = [
    "Attendance",
    "Employee Checkin",
    "Attendance Correction",
    "Leave Application",
    "Employee",
    "Employee Creation Request",
]

EVENT_LABELS = {
    "Attendance": "Attendance",
    "Employee Checkin": "Check-in/Out",
    "Attendance Correction": "Regularization",
    "Leave Application": "Leave",
    "Employee": "Employee",
    "Employee Creation Request": "Creation Request",
}

_IGNORE_FIELDS = {"modified", "modified_by", "creation", "owner", "_liked_by", "_comments"}


def _manager_users():
    """Users whose portal actions belong in the audit trail: Branch Manager
    and Zonal Manager role holders, plus reporting managers (employees who
    support staff report to) — excluding full-access HR/Admin users."""
    users = set(
        frappe.get_all(
            "Has Role",
            filters={
                "role": ["in", ["Branch Manager", "Zonal Manager"]],
                "parenttype": "User",
            },
            pluck="parent",
        )
    )

    supervisor_employees = set(
        frappe.db.sql(
            """SELECT DISTINCT reports_to FROM `tabEmployee`
               WHERE custom_is_support_staff = 1
                 AND reports_to IS NOT NULL AND TRIM(reports_to) != ''""",
            pluck=True,
        )
    )
    if supervisor_employees:
        sup_users = frappe.get_all(
            "Employee",
            filters={"name": ["in", list(supervisor_employees)]},
            pluck="user_id",
        )
        users.update(u for u in sup_users if u)

    hr_users = set(
        frappe.get_all(
            "Has Role",
            filters={
                "role": ["in", ["HR Manager", "HR User", "Administrator"]],
                "parenttype": "User",
            },
            pluck="parent",
        )
    )
    users.discard("Administrator")
    return users - hr_users, supervisor_employees


def _actor_label(user, supervisor_employees, cache):
    if user in cache:
        return cache[user]
    roles = frappe.get_roles(user)
    labels = []
    if "Branch Manager" in roles:
        labels.append("Branch Manager")
    if "Zonal Manager" in roles:
        labels.append("Zonal Manager")
    emp = frappe.db.get_value("Employee", {"user_id": user}, "name")
    if emp and emp in supervisor_employees:
        labels.append("Reporting Manager")
    label = ", ".join(labels) or "Manager"
    cache[user] = label
    return label


def _summarize(data):
    try:
        d = json.loads(data or "{}")
    except Exception:
        return ""
    parts = []
    for item in d.get("changed") or []:
        if not isinstance(item, (list, tuple)) or len(item) < 3:
            continue
        field, old, new = item[0], item[1], item[2]
        if field in _IGNORE_FIELDS:
            continue
        if field == "docstatus":
            def _ds(v):
                return {0: "Draft", 1: "Submitted", 2: "Cancelled"}.get(v, str(v))
            parts.append(f"Status: {_ds(old)} → {_ds(new)}")
            continue
        parts.append(
            f"{field}: {old if old not in (None, '') else '—'} → "
            f"{new if new not in (None, '') else '—'}"
        )
    added = d.get("added") or {}
    if isinstance(added, dict):
        for f in ("status", "requested_status", "current_status", "leave_type", "log_type"):
            if added.get(f) not in (None, ""):
                parts.append(f"{f}: {added[f]}")
    return "; ".join(parts)[:500]


def execute(filters=None):
    filters = filters or {}

    roles = frappe.get_roles(frappe.session.user)
    if frappe.session.user != "Administrator" and not any(
        r in roles for r in ("HR Manager", "HR User", "System Manager")
    ):
        frappe.throw(_("Not authorized to view audit trail"), frappe.PermissionError)

    columns = [
        {"label": "Date & Time", "fieldname": "creation", "fieldtype": "Datetime", "width": 160},
        {"label": "User ID", "fieldname": "user", "fieldtype": "Data", "width": 170},
        {"label": "User Name", "fieldname": "user_name", "fieldtype": "Data", "width": 170},
        {"label": "Actor Type", "fieldname": "actor_type", "fieldtype": "Data", "width": 180},
        {"label": "Event", "fieldname": "event_type", "fieldtype": "Data", "width": 150},
        {"label": "Employee Concerned", "fieldname": "employee_concerned", "fieldtype": "Data", "width": 220},
        {"label": "Change Summary", "fieldname": "summary", "fieldtype": "Data", "width": 520},
    ]

    from_date = getdate(filters.get("from_date") or frappe.utils.get_first_day(frappe.utils.nowdate()))
    to_date = getdate(filters.get("to_date") or frappe.utils.nowdate())

    manager_users, supervisor_employees = _manager_users()
    if filters.get("user"):
        manager_users = manager_users & {filters.get("user")}
    if not manager_users:
        return columns, []

    versions = frappe.db.sql(
        """SELECT creation, owner, ref_doctype, docname, data
           FROM `tabVersion`
           WHERE ref_doctype IN %(doctypes)s
             AND owner IN %(users)s
             AND creation >= %(from_date)s
             AND creation < %(to_exclusive)s
           ORDER BY creation DESC""",
        {
            "doctypes": tuple(AUDIT_DOCTYPES),
            "users": tuple(manager_users),
            "from_date": from_date,
            "to_exclusive": add_days(to_date, 1),
        },
        as_dict=True,
    )

    # Resolve employee/user display values (cached, few hundred rows typical).
    emp_cache = {}
    user_name_cache = {}
    actor_cache = {}

    def emp_display(emp_name):
        if not emp_name:
            return ""
        if emp_name not in emp_cache:
            row = frappe.db.get_value(
                "Employee", emp_name, ["employee_number", "employee_name"], as_dict=True
            )
            emp_cache[emp_name] = (
                f"{row.employee_number or emp_name} - {row.employee_name}" if row else emp_name
            )
        return emp_cache[emp_name]

    def concerned_employee(version):
        dt, docname = version.ref_doctype, version.docname
        if dt == "Employee":
            return docname
        if dt == "Employee Creation Request":
            return frappe.db.get_value(dt, docname, "employee_name") or docname
        return frappe.db.get_value(dt, docname, "employee") or docname

    def event_label(version, summary):
        label = EVENT_LABELS.get(version.ref_doctype, version.ref_doctype)
        if version.ref_doctype == "Employee" and "status:" in summary and "Left" in summary:
            label = "Employee Exit"
        return label

    data = []
    for v in versions:
        summary = _summarize(v.data)
        label = event_label(v, summary)
        if filters.get("event_type") and label != filters.get("event_type"):
            continue
        emp_name = concerned_employee(v)
        if filters.get("employee") and emp_name != filters.get("employee"):
            continue
        user = v.owner
        if user not in user_name_cache:
            user_name_cache[user] = (
                frappe.db.get_value("Employee", {"user_id": user}, "employee_name") or user
            )
        data.append(
            {
                "creation": v.creation,
                "user": user,
                "user_name": user_name_cache[user],
                "actor_type": _actor_label(user, supervisor_employees, actor_cache),
                "event_type": label,
                "employee_concerned": emp_display(emp_name),
                "summary": summary,
            }
        )

    return columns, data
