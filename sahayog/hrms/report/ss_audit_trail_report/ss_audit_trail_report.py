import json

import frappe
from frappe import _
from frappe.utils import add_days, flt, format_datetime, getdate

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

_IGNORE_FIELDS = {
    "modified", "modified_by", "creation", "owner", "_liked_by", "_comments",
    "docstatus", "working_hours", "amended_from",
}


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


def _changed_map(data):
    try:
        d = json.loads(data or "{}")
    except Exception:
        return {}, {}
    changed = {}
    for item in d.get("changed") or []:
        if isinstance(item, (list, tuple)) and len(item) >= 3:
            changed[item[0]] = (item[1], item[2])
    added = d.get("added") if isinstance(d.get("added"), dict) else {}
    return changed, added


def _action_summary(version, doc_cache):
    """Human-readable sentence for one Version row — what activity was
    actually performed (not raw Draft -> Submitted diffs)."""
    dt, docname = version.ref_doctype, version.docname
    changed, added = _changed_map(version.data)

    def docval(field):
        key = (dt, docname)
        if key not in doc_cache:
            fields_by_dt = {
                "Attendance": ["status", "leave_type", "attendance_date"],
                "Employee Checkin": ["log_type", "time"],
                "Attendance Correction": ["current_status", "requested_status", "status"],
                "Leave Application": ["leave_type", "from_date", "to_date", "status"],
                "Employee": ["employee_name", "status", "relieving_date"],
                "Employee Creation Request": ["employee_name", "status", "branch"],
            }
            doc_cache[key] = frappe.db.get_value(
                dt, docname, fields_by_dt.get(dt, ["name"]), as_dict=True
            )
        row = doc_cache[key]
        return row.get(field) if row else None

    def val(field):
        # changed new value wins, then added (insert), then current doc value
        if field in changed:
            return changed[field][1]
        if added.get(field) not in (None, ""):
            return added[field]
        return docval(field)

    if dt == "Attendance":
        if "status" in changed and changed["status"][0] not in (None, ""):
            return f"Attendance status changed: {changed['status'][0]} → {changed['status'][1]}"
        if changed.get("docstatus", (None, None))[1] == 2:
            return "Attendance cancelled"
        status = val("status")
        if status:
            text = f"Marked attendance: {status}"
            if status == "On Leave" and val("leave_type"):
                text += f" ({val('leave_type')})"
            return text

    elif dt == "Employee Checkin":
        log_type = val("log_type")
        if log_type:
            text = "Checked IN" if str(log_type).upper() == "IN" else "Checked OUT"
            if val("time"):
                text += f" at {val('time')}"
            return text

    elif dt == "Attendance Correction":
        cur = val("current_status") or "—"
        req = val("requested_status") or "—"
        trans = f" ({cur} → {req})" if cur != "—" and req != "—" else ""
        if "status" in changed:
            new = changed["status"][1]
            if new == "Approved":
                return f"Regularization approved{trans}"
            if new == "Rejected":
                return f"Regularization rejected{trans}"
            if new == "Cancelled":
                return "Regularization request cancelled"
            return f"Regularization status changed: → {new}"
        if added.get("current_status") or added.get("requested_status"):
            return f"Regularization requested: {cur} → {req}"

    elif dt == "Leave Application":
        lt, frm, to = val("leave_type"), val("from_date"), val("to_date")
        detail = f"{lt} ({frm} to {to})" if lt else ""
        if "status" in changed:
            new = changed["status"][1]
            verb = {"Approved": "approved", "Rejected": "rejected", "Cancelled": "cancelled"}.get(new)
            if verb:
                return f"Leave {verb}" + (f": {detail}" if detail else "")
            return f"Leave status changed: → {new}"
        if added.get("leave_type") or added.get("status"):
            return f"Leave applied: {detail}"

    elif dt == "Employee":
        if added.get("employee_name") or added.get("first_name"):
            return "Employee created"
        if changed.get("status", (None, None))[1] == "Left":
            rel = changed.get("relieving_date", (None, val("relieving_date")))[1]
            return "Employee exited" + (f" (relieving date: {rel})" if rel else "")
        if changed.get("status", (None, None))[1] == "Active" and changed["status"][0] == "Left":
            return "Employee reactivated"

    elif dt == "Employee Creation Request":
        if "status" in changed:
            return f"Creation request {changed['status'][1]}"
        name = val("employee_name")
        if name:
            return f"Creation request submitted for {name}"

    # Generic fallback: meaningful field diffs only.
    parts = []
    for field, (old, new) in changed.items():
        if field in _IGNORE_FIELDS:
            continue
        parts.append(
            f"{field}: {old if old not in (None, '') else '—'} → "
            f"{new if new not in (None, '') else '—'}"
        )
    return "; ".join(parts)[:500]


def execute(filters=None):
    filters = filters or {}

    roles = frappe.get_roles(frappe.session.user)
    if frappe.session.user != "Administrator" and not any(
        r in roles for r in ("HR Manager", "HR User", "System Manager")
    ):
        frappe.throw(_("Not authorized to view audit trail"), frappe.PermissionError)

    columns = [
        {"label": "Date & Time", "fieldname": "creation", "fieldtype": "Data", "width": 175},
        {"label": "User ID", "fieldname": "user", "fieldtype": "Data", "width": 170},
        {"label": "User Name", "fieldname": "user_name", "fieldtype": "Data", "width": 170},
        {"label": "Manager Role", "fieldname": "actor_type", "fieldtype": "Data", "width": 180},
        {"label": "Activity", "fieldname": "event_type", "fieldtype": "Data", "width": 150},
        {"label": "Employee", "fieldname": "employee_concerned", "fieldtype": "Data", "width": 220},
        {"label": "Action Performed", "fieldname": "summary", "fieldtype": "Data", "width": 520},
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
        if version.ref_doctype == "Employee" and summary.startswith("Employee exited"):
            label = "Employee Exit"
        return label

    data = []
    doc_cache = {}
    for v in versions:
        summary = _action_summary(v, doc_cache)
        if not summary:
            continue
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
                "creation": format_datetime(v.creation, "dd-MMM-yyyy hh:mm a") if v.creation else "",
                "user": user,
                "user_name": user_name_cache[user],
                "actor_type": _actor_label(user, supervisor_employees, actor_cache),
                "event_type": label,
                "employee_concerned": emp_display(emp_name),
                "summary": summary,
            }
        )

    return columns, data
