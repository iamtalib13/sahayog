import frappe
from frappe import _
from frappe.utils import nowdate, nowtime, getdate, add_days, add_months, flt, formatdate


def get_cycle_bounds(today=None):
    """Return (start, end) of the attendance cycle containing `today`.

    Cycle runs 26th of previous month to 25th of current month.
    """
    today = getdate(today) if today else getdate()
    if today.day >= 26:
        start = today.replace(day=26)
        end = add_months(start, 1).replace(day=25)
    else:
        end = today.replace(day=25)
        start = add_months(end, -1).replace(day=26)
    return start, end


def can_override_cycle_lock():
    """Roles authorized to bypass the attendance cycle lock."""
    roles = frappe.get_roles(frappe.session.user)
    return bool(set(roles) & {"Administrator", "System Manager", "HR Manager"})


def _is_support_supervisor(employee_name):
    """True if this employee is the reporting manager (reports_to) of any
    support-staff employee.

    Client definition: the person support staff report to is their branch
    manager for portal attendance/leave management, even without the
    "Branch Manager" role.
    """
    if not employee_name:
        return False
    return bool(frappe.db.exists(
        "Employee", {"reports_to": employee_name, "custom_is_support_staff": 1}))


def _zone_keys_for_user(user):
    """Normalized zone keys mapped to user in Permission Manager
    (Report Preference zones, e.g. 'Zone -2' -> 'ZONE-2')."""
    if not user:
        return []
    rp = frappe.db.get_value("Report Preference", {"user": user, "enabled": 1}, "name")
    if not rp:
        return []
    doc = frappe.get_doc("Report Preference", rp)
    keys = []
    for d in doc.get("zone", []) or []:
        z = (d.get("zone") or "").strip().upper().replace(" ", "")
        if z:
            keys.append(z)
    return sorted(set(keys))


def _zone_scope_sols(user):
    """Branch codes (sol_ids) in the user's Permission-Manager zones.

    Returns None when the user is not zone-scoped: no "Zonal Manager"
    role, no zone mapping, or a full-access role (HR Manager/HR User/
    Branch Manager/Administrator), whose existing access stays untouched.
    [] = scoped but no branch matched. Matching is normalized
    (case/spacing) because stored formats differ ('Zone -2' in Report
    Preference vs 'ZONE-2' on branches).
    """
    if not user:
        return None
    roles = frappe.get_roles(user)
    if any(r in roles for r in ("HR Manager", "HR User", "Branch Manager", "Administrator")):
        return None
    if "Zonal Manager" not in roles:
        return None
    keys = _zone_keys_for_user(user)
    if not keys:
        return None
    return frappe.db.sql(
        "SELECT name FROM `tabSahayog Branch` "
        "WHERE UPPER(REPLACE(IFNULL(zone, ''), ' ', '')) IN %(keys)s",
        {"keys": tuple(keys)}, pluck=True) or []


def _employee_in_zone_scope(employee, zone_sols):
    if zone_sols is None or not employee:
        return False
    branch = frappe.db.get_value("Employee", employee, "sahayog_branch")
    return bool(branch) and str(branch) in [str(s) for s in zone_sols]


def is_cycle_locked(date):
    """True if `date` falls in a manually locked attendance cycle.

    ONLY the manual lock (set by HR via portal, stored in Sahayog HR Setting)
    locks dates: everything up to the locked end date is locked. There is no
    automatic locking — without a manual lock, all dates stay open so managers
    get grace time (e.g. HR locks on 28th instead of 25th).
    """
    lock_end = frappe.db.get_single_value("Sahayog HR Setting", "attendance_lock_end")
    if lock_end and getdate(date) <= getdate(lock_end):
        return True
    return False


def get_manual_cycle_lock():
    """Return current manual lock as dict (empty dates if never locked)."""
    vals = frappe.db.get_value(
        "Sahayog HR Setting", None,
        ["attendance_lock_start", "attendance_lock_end",
         "attendance_locked_by", "attendance_locked_on"],
        as_dict=True,
    ) or {}
    return {
        "lock_start": str(vals.get("attendance_lock_start") or ""),
        "lock_end": str(vals.get("attendance_lock_end") or ""),
        "locked_by": vals.get("attendance_locked_by") or "",
        "locked_on": str(vals.get("attendance_locked_on") or ""),
    }


@frappe.whitelist()
def get_attendance_cycle_lock():
    """Current manual lock + default dates (prev-month 26th → current-month 25th)."""
    today = getdate()
    if today.day >= 26:
        default_start = today.replace(day=26)
        default_end = add_months(default_start, 1).replace(day=25)
    else:
        default_end = today.replace(day=25)
        default_start = add_months(default_end, -1).replace(day=26)
    data = get_manual_cycle_lock()
    data["default_start"] = str(default_start)
    data["default_end"] = str(default_end)
    # Show employee name instead of login ID (e.g. 836@sahayog.com)
    if data.get("locked_by"):
        emp_name = frappe.db.get_value("Employee", {"user_id": data["locked_by"]}, "employee_name")
        if emp_name:
            data["locked_by"] = emp_name
    return data


@frappe.whitelist()
def set_attendance_cycle_lock(from_date, to_date):
    """Manually lock an attendance cycle (HR Manager / Administrator only)."""
    roles = frappe.get_roles(frappe.session.user)
    if not any(r in roles for r in ["HR Manager", "Administrator"]):
        frappe.throw(_("Not authorized to lock attendance cycle"), frappe.PermissionError)
    if not from_date or not to_date:
        frappe.throw(_("Start and End dates are required"))
    if getdate(from_date) > getdate(to_date):
        frappe.throw(_("Lock Start date cannot be after Lock End date"))
    frappe.db.set_single_value("Sahayog HR Setting", "attendance_lock_start", getdate(from_date))
    frappe.db.set_single_value("Sahayog HR Setting", "attendance_lock_end", getdate(to_date))
    frappe.db.set_single_value("Sahayog HR Setting", "attendance_locked_by", frappe.session.user)
    frappe.db.set_single_value("Sahayog HR Setting", "attendance_locked_on", frappe.utils.now_datetime())
    frappe.db.commit()
    return {"success": True, "message": _("Attendance cycle locked till {0}").format(
        formatdate(getdate(to_date), "dd-MMM-yyyy"))}


@frappe.whitelist()
def unlock_attendance_cycle_lock():
    """Remove the manual cycle lock (Administrator only)."""
    roles = frappe.get_roles(frappe.session.user)
    if frappe.session.user != "Administrator" and "Administrator" not in roles:
        frappe.throw(_("Only Administrator can unlock attendance cycle"), frappe.PermissionError)
    frappe.db.set_single_value("Sahayog HR Setting", "attendance_lock_start", None)
    frappe.db.set_single_value("Sahayog HR Setting", "attendance_lock_end", None)
    frappe.db.set_single_value("Sahayog HR Setting", "attendance_locked_by", None)
    frappe.db.set_single_value("Sahayog HR Setting", "attendance_locked_on", None)
    frappe.db.commit()
    return {"success": True, "message": _("Attendance cycle lock removed. All dates are open until locked again.")}

@frappe.whitelist(allow_guest=False)
def get_team_attendance_data(employee_status="Active"):
    """Fetch all employees reporting to the logged-in user and their today's attendance status in bulk.
    employee_status: 'Active', 'Left', or 'all' (HR only)."""
    user = frappe.session.user
    
    # Ensure only logged in users can access
    if user == "Guest":
        frappe.throw(_("Please login to access this portal"), frappe.PermissionError)
    
    # Get current user's employee record and roles
    roles = frappe.get_roles(user)
    manager = frappe.db.get_value("Employee", {"user_id": user}, ["name", "employee_name", "sahayog_branch", "sol_id", "custom_is_support_staff"], as_dict=True)
    
    # Access Control: Only HR, Branch Manager, Admin, Support Staff, a
    # reporting manager (supervisor) of support staff, or a user with
    # Permission-Manager zone mapping can access
    is_authorized_manager = any(r in roles for r in ["HR Manager", "HR User", "Branch Manager", "Administrator"])
    is_support_staff = manager.custom_is_support_staff if manager else False
    is_supervisor = _is_support_supervisor(manager.name if manager else None)
    zone_sols = _zone_scope_sols(user)
    is_zone_scoped = zone_sols is not None

    if not (is_authorized_manager or is_support_staff or is_supervisor or is_zone_scoped):
        frappe.throw(_("Access denied. This portal is only for support staff and authorized managers."), frappe.PermissionError)

    if not manager and user != "Administrator":
        return {"error": True, "message": "Manager Employee record not found."}

    status_counts = {}

    if "HR Manager" in roles or "HR User" in roles or user == "Administrator":
        # HR/Admin gets everything except themselves
        base_filter = {"user_id": ["!=", user], "custom_is_support_staff": 1}
        # Status counts for filter tabs — use SQL for reliability
        count_result = frappe.db.sql("""
            SELECT 
                SUM(CASE WHEN status = 'Active' THEN 1 ELSE 0 END) as active,
                SUM(CASE WHEN status = 'Left' THEN 1 ELSE 0 END) as left_count,
                COUNT(*) as all_count
            FROM `tabEmployee`
            WHERE (user_id != %s OR user_id IS NULL) AND custom_is_support_staff = 1
        """, (user,), as_dict=True)
        if count_result:
            status_counts = {
                "Active": count_result[0].active,
                "Left": count_result[0].left_count,
                "All": count_result[0].all_count,
            }
        # Apply requested status filter
        if employee_status == "all":
            filters = base_filter
        else:
            filters = {**base_filter, "status": employee_status}
    elif "Branch Manager" in roles:
        branch_id = manager.sahayog_branch or manager.sol_id
        base_branch_filter = {"sahayog_branch": branch_id, "user_id": ["!=", user], "custom_is_support_staff": 1} if branch_id else {"reports_to": manager.name, "user_id": ["!=", user], "custom_is_support_staff": 1}
        # Status counts for Branch Manager
        count_result = frappe.db.sql("""
            SELECT
                SUM(CASE WHEN status = 'Active' THEN 1 ELSE 0 END) as active,
                SUM(CASE WHEN status = 'Left' THEN 1 ELSE 0 END) as left_count,
                COUNT(*) as all_count
            FROM `tabEmployee`
            WHERE (user_id != %s OR user_id IS NULL) AND custom_is_support_staff = 1 AND sahayog_branch = %s
        """, (user, branch_id), as_dict=True)
        if count_result:
            status_counts = {
                "Active": count_result[0].active,
                "Left": count_result[0].left_count,
                "All": count_result[0].all_count,
            }
        if employee_status == "all":
            filters = base_branch_filter
        elif employee_status == "Left":
            filters = {**base_branch_filter, "status": "Left"}
        else:
            filters = {**base_branch_filter, "status": employee_status}
    elif is_zone_scoped:
        # Permission-Manager zone access: all support staff in mapped zones
        base_zone_filter = {"sahayog_branch": ["in", zone_sols], "user_id": ["!=", user], "custom_is_support_staff": 1}
        count_result = frappe.db.sql("""
            SELECT
                SUM(CASE WHEN status = 'Active' THEN 1 ELSE 0 END) as active,
                SUM(CASE WHEN status = 'Left' THEN 1 ELSE 0 END) as left_count,
                COUNT(*) as all_count
            FROM `tabEmployee`
            WHERE (user_id != %(user)s OR user_id IS NULL) AND custom_is_support_staff = 1 AND sahayog_branch IN %(sols)s
        """, {"user": user, "sols": tuple(zone_sols) or ("__none__",)}, as_dict=True)
        if count_result:
            status_counts = {
                "Active": count_result[0].active,
                "Left": count_result[0].left_count,
                "All": count_result[0].all_count,
            }
        if employee_status == "all":
            filters = base_zone_filter
        elif employee_status == "Left":
            filters = {**base_zone_filter, "status": "Left"}
        else:
            filters = {**base_zone_filter, "status": employee_status}
    elif is_supervisor:
        # Reporting manager without Branch Manager role: direct reports only
        base_reports_filter = {"reports_to": manager.name, "user_id": ["!=", user], "custom_is_support_staff": 1}
        count_result = frappe.db.sql("""
            SELECT
                SUM(CASE WHEN status = 'Active' THEN 1 ELSE 0 END) as active,
                SUM(CASE WHEN status = 'Left' THEN 1 ELSE 0 END) as left_count,
                COUNT(*) as all_count
            FROM `tabEmployee`
            WHERE (user_id != %s OR user_id IS NULL) AND custom_is_support_staff = 1 AND reports_to = %s
        """, (user, manager.name), as_dict=True)
        if count_result:
            status_counts = {
                "Active": count_result[0].active,
                "Left": count_result[0].left_count,
                "All": count_result[0].all_count,
            }
        if employee_status == "all":
            filters = base_reports_filter
        elif employee_status == "Left":
            filters = {**base_reports_filter, "status": "Left"}
        else:
            filters = {**base_reports_filter, "status": employee_status}
    else:
        # Regular employees only manage themselves
        filters = {"name": manager.name} if manager else {"user_id": user}

    # Fetch team members
    team = frappe.get_all("Employee", 
        filters=filters,
        fields=[
            "name", "employee_name", "employee_number", "designation", "branch", "sahayog_branch", "sol_id", "status", 
            "gender", "image", "department", "date_of_joining", 
            "reports_to", "cell_number", "company_email",
            "relieving_date", "resignation_letter_date", "reason_for_leaving"
        ],
        order_by="modified desc"
    )
    
    if not team:
        return {"team": [], "summary": {"total": 0, "present": 0, "absent": 0, "half_day": 0, "pending": 0, "on_leave": 0}, "current_user": manager, "roles": roles, "is_supervisor": bool(is_supervisor), "is_zone_scoped": bool(is_zone_scoped), "zone_keys": _zone_keys_for_user(user) if is_zone_scoped else [], "status_counts": status_counts}

    emp_names = [emp.name for emp in team]
    today = nowdate()
    
    attendance_map = {}
    checkin_map = {}
    on_leave_emps = set()

    # Only fetch attendance/checkin data for Active employees
    if employee_status in ("Active", "all"):
        # 1. Bulk Fetch Attendance
        attendances = frappe.get_all("Attendance",
            filters={"employee": ["in", emp_names], "attendance_date": today},
            fields=["employee", "status"]
        )
        attendance_map = {att.employee: att.status for att in attendances}
        
        # 2. Bulk Fetch Check-ins
        checkins = frappe.get_all("Employee Checkin",
            filters={"employee": ["in", emp_names], "time": ["between", [today + " 00:00:00", today + " 23:59:59"]]},
            fields=["employee", "time", "log_type"],
            order_by="time asc"
        )
        for c in checkins:
            if c.employee not in checkin_map:
                checkin_map[c.employee] = {"in": None, "out": None}
            if c.log_type == "IN" and not checkin_map[c.employee]["in"]:
                checkin_map[c.employee]["in"] = frappe.utils.format_time(c.time, "HH:mm")
            elif c.log_type == "OUT":
                checkin_map[c.employee]["out"] = frappe.utils.format_time(c.time, "HH:mm")

        # 3. Bulk Fetch Approved Leaves
        leaves = frappe.get_all("Leave Application",
            filters={
                "employee": ["in", emp_names],
                "status": "Approved",
                "from_date": ["<=", today],
                "to_date": [">=", today]
            },
            fields=["employee"]
        )
        on_leave_emps = set(l.employee for l in leaves)

    # 4. Fetch supervisor names
    supervisor_ids = list(set([emp.reports_to for emp in team if emp.reports_to]))
    supervisor_map = {}
    if supervisor_ids:
        supervisors = frappe.get_all("Employee", 
            filters={"name": ["in", supervisor_ids]}, 
            fields=["name", "employee_name"])
        supervisor_map = {s.name: s.employee_name for s in supervisors}
    
    # Process
    present_count = absent_count = half_day_count = pending_count = on_leave_count = 0

    for emp in team:
        emp.reports_to_name = supervisor_map.get(emp.reports_to)
        emp.is_self = (emp.name == manager.name) if manager else False
        emp.unmarked = False
        
        if emp.status == "Left":
            emp.attendance_status = None
            emp.check_in = None
            emp.check_out = None
        else:
            # Determine Status
            status = attendance_map.get(emp.name)
            c_logs = checkin_map.get(emp.name)
            
            emp.check_in = c_logs["in"] if c_logs else None
            emp.check_out = c_logs["out"] if c_logs else None
            
            if not status and c_logs and c_logs["in"]:
                status = "Present"
            
            if not status and emp.name in on_leave_emps:
                status = "On Leave"

            # Unmarked = Absent (unmarked days are counted as absent everywhere).
            # unmarked=True lets the portal still offer marking buttons.
            if not status:
                status = "Absent"
                emp.unmarked = True
                 
            emp.attendance_status = status
            
            if status == "Present": present_count += 1
            elif status == "Absent": absent_count += 1
            elif status == "Half Day": half_day_count += 1
            elif status == "On Leave": on_leave_count += 1
            else: pending_count += 1

    allow_hr_to_mark = frappe.db.get_single_value("Sahayog HR Setting", "allow_hr_to_mark_attendance") or 0
    cycle_lock_end = frappe.db.get_single_value("Sahayog HR Setting", "attendance_lock_end") or ""

    return {
        "team": team,
        "summary": {
            "total": len(team),
            "present": present_count,
            "absent": absent_count,
            "half_day": half_day_count,
            "pending": pending_count,
            "on_leave": on_leave_count
        },
        "current_user": manager,
        "roles": roles,
        "is_supervisor": bool(is_supervisor),
        "is_zone_scoped": bool(is_zone_scoped),
        "zone_keys": _zone_keys_for_user(user) if is_zone_scoped else [],
        "status_counts": status_counts,
        "allow_hr_to_mark_attendance": allow_hr_to_mark,
        "cycle_lock_end": str(cycle_lock_end)
    }

@frappe.whitelist()
def get_hr_dashboard_data(month=None):
    """Fetch global metrics for HR Dashboard (Module 7)."""
    user = frappe.session.user
    roles = frappe.get_roles(user)
    
    if "HR Manager" not in roles and "HR User" not in roles and user != "Administrator":
        frappe.throw(_("Not authorized to view HR Dashboard"), frappe.PermissionError)
        
    from frappe.utils import get_first_day, get_last_day, getdate, nowdate, add_days
    
    today = nowdate()
    if not month:
        month = today[:7] # YYYY-MM
    
    first_day = get_first_day(month + "-01")
    last_day = get_last_day(first_day)
    is_current_month = (month == today[:7])
    
    # 1. Headcount & Lifecycle
    headcount = frappe.db.count("Employee", {"status": "Active", "custom_is_support_staff": 1})
    
    lifecycle = {
        "new_joinees": frappe.db.count("Employee", {"date_of_joining": ["between", [first_day, last_day]], "custom_is_support_staff": 1}),
        "resigned": frappe.db.count("Employee", {"status": ["in", ["Left", "Resigned"]], "relieving_date": ["between", [first_day, last_day]], "custom_is_support_staff": 1}),
        "permanent": frappe.db.count("Employee", {"status": "Active", "employment_type": "Permanent", "custom_is_support_staff": 1}),
        "probation": frappe.db.count("Employee", {"status": "Active", "employment_type": "Probation", "custom_is_support_staff": 1})
    }

    # 2. Detailed Attendance Summary
    attendance_summary = {
        "Present": 0, "Absent": 0, "Half Day": 0, "On Leave": 0
    }
    
    if is_current_month:
        # Today's Snapshot
        att_raw = frappe.db.sql("""
            SELECT a.status, count(*) as count 
            FROM `tabAttendance` a
            JOIN `tabEmployee` e ON a.employee = e.name
            WHERE a.attendance_date = %s 
              AND e.custom_is_support_staff = 1
            GROUP BY a.status
        """, (today), as_dict=True)
        
        raw_counts = {}
        for a in att_raw:
            raw_counts[a.status] = a.count
            if a.status in attendance_summary:
                attendance_summary[a.status] = a.count
                
        total_marked = sum(raw_counts.values())
        not_marked = max(0, headcount - total_marked)
        # Unmarked counts as Absent everywhere (kept key for UI compat).
        attendance_summary["Absent"] += not_marked
        attendance_summary["Not Marked"] = 0
        
        eff_present = raw_counts.get("Present", 0) + (raw_counts.get("Half Day", 0) * 0.5) + raw_counts.get("Work From Home", 0)
        att_percentage = round((eff_present / headcount * 100), 2) if headcount > 0 else 0

        # "Attendance Not Marked Today" alert removed.
        alert_list = []
        alert_title = ""
        working_days = 1
    else:
        # Monthly Averages
        working_days = frappe.db.sql("""
            SELECT count(distinct attendance_date) 
            FROM `tabAttendance` 
            WHERE attendance_date BETWEEN %s AND %s
        """, (first_day, last_day))[0][0] or 1
        
        att_raw = frappe.db.sql("""
            SELECT a.status, count(*) as total_count 
            FROM `tabAttendance` a
            JOIN `tabEmployee` e ON a.employee = e.name
            WHERE a.attendance_date BETWEEN %s AND %s 
              AND e.custom_is_support_staff = 1
            GROUP BY a.status
        """, (first_day, last_day), as_dict=True)
        
        for a in att_raw:
            if a.status in attendance_summary:
                attendance_summary[a.status] = round(a.total_count / working_days, 1)
        
        attendance_summary["Not Marked"] = "N/A"
        
        total_eff_present = frappe.db.sql("""
            SELECT SUM(CASE WHEN a.status IN ('Present', 'Work From Home') THEN 1 WHEN a.status = 'Half Day' THEN 0.5 ELSE 0 END)
            FROM `tabAttendance` a
            JOIN `tabEmployee` e ON a.employee = e.name
            WHERE a.attendance_date BETWEEN %s AND %s AND e.custom_is_support_staff = 1
        """, (first_day, last_day))[0][0] or 0
        
        total_possible = headcount * working_days
        att_percentage = round((total_eff_present / total_possible * 100), 2) if total_possible > 0 else 0
        
        # Actionable: Frequent Absentees (More than 2 absents)
        alert_list = frappe.db.sql("""
            SELECT e.name, e.employee_name, e.sahayog_branch, e.designation, COUNT(a.name) as absent_count
            FROM `tabEmployee` e
            JOIN `tabAttendance` a ON e.name = a.employee 
            WHERE e.custom_is_support_staff = 1 
              AND e.status = 'Active' 
              AND a.attendance_date BETWEEN %s AND %s 
              AND a.status = 'Absent'
            GROUP BY e.name
            HAVING absent_count > 2
            ORDER BY absent_count DESC
            LIMIT 15
        """, (first_day, last_day), as_dict=True)
        alert_title = "📉 Frequent Absentees (Month)"

    # 3. Leave Summary
    leave_statuses = frappe.db.sql("""
        SELECT l.status, count(*) as count 
        FROM `tabLeave Application` l
        JOIN `tabEmployee` e ON l.employee = e.name
        WHERE l.from_date >= %s AND l.to_date <= %s
          AND e.custom_is_support_staff = 1
        GROUP BY l.status
    """, (first_day, last_day), as_dict=True)
    
    leave_summary = {
        "Approved": 0, "Open": 0, "Rejected": 0,
        "by_type": [], "by_branch": []
    }
    for ls in leave_statuses:
        if ls.status == "Approved": leave_summary["Approved"] = ls.count
        elif ls.status == "Open": leave_summary["Open"] = ls.count
        elif ls.status == "Rejected": leave_summary["Rejected"] = ls.count

    leave_summary["by_type"] = frappe.db.sql("""
        SELECT l.leave_type, count(*) as count 
        FROM `tabLeave Application` l
        JOIN `tabEmployee` e ON l.employee = e.name
        WHERE l.from_date >= %s AND l.to_date <= %s
          AND e.custom_is_support_staff = 1
        GROUP BY l.leave_type
    """, (first_day, last_day), as_dict=True)

    leave_summary["by_branch"] = frappe.db.sql("""
        SELECT e.sahayog_branch as branch, count(l.name) as count 
        FROM `tabLeave Application` l
        JOIN `tabEmployee` e ON l.employee = e.name
        WHERE l.from_date >= %s AND l.to_date <= %s
          AND e.custom_is_support_staff = 1
        GROUP BY e.sahayog_branch
    """, (first_day, last_day), as_dict=True)

    # 4. Branch-wise Performance
    branch_data = frappe.db.sql("""
        SELECT e.sahayog_branch as branch, sb.branch as branch_name, count(*) as total 
        FROM `tabEmployee` e
        LEFT JOIN `tabSahayog Branch` sb ON e.sahayog_branch = CAST(sb.name AS CHAR)
        WHERE e.status = 'Active' AND e.custom_is_support_staff = 1
        GROUP BY e.sahayog_branch
    """, as_dict=True)
    
    if is_current_month:
        attendance_by_branch = frappe.db.sql("""
            SELECT e.sahayog_branch as branch, count(*) as count
            FROM `tabAttendance` a
            JOIN `tabEmployee` e ON a.employee = e.name
            WHERE a.attendance_date = %s 
              AND a.status IN ('Present', 'Work From Home')
              AND a.docstatus < 2
              AND e.custom_is_support_staff = 1
            GROUP BY e.sahayog_branch
        """, (today,), as_dict=True)
        att_map = {b.branch: b.count for b in attendance_by_branch if b.branch}
        for b in branch_data:
            b.present = att_map.get(b.branch, 0)
            b.att_pc = round((b.present / b.total * 100), 2) if b.total > 0 else 0
    else:
        branch_att = frappe.db.sql("""
            SELECT e.sahayog_branch as branch, 
                   SUM(CASE WHEN a.status IN ('Present', 'Work From Home') THEN 1 WHEN a.status = 'Half Day' THEN 0.5 ELSE 0 END) as total_present
            FROM `tabAttendance` a
            JOIN `tabEmployee` e ON a.employee = e.name
            WHERE a.attendance_date BETWEEN %s AND %s AND e.custom_is_support_staff = 1
            GROUP BY e.sahayog_branch
        """, (first_day, last_day), as_dict=True)
        att_map = {b.branch: b.total_present for b in branch_att if b.branch}
        for b in branch_data:
            possible = b.total * working_days
            b.present = round(att_map.get(b.branch, 0) / working_days, 1)
            b.att_pc = round((att_map.get(b.branch, 0) / possible * 100), 2) if possible > 0 else 0

    # 5. Birthdays (active support staff) — today and upcoming week
    tdate = getdate(today)
    bd_employees = frappe.db.sql("""
        SELECT name, employee_name, employee_number, designation,
               department, sahayog_branch, date_of_birth
        FROM `tabEmployee`
        WHERE status = 'Active' AND custom_is_support_staff = 1
          AND date_of_birth IS NOT NULL
    """, as_dict=True)

    birthdays_today = []
    birthdays_week = []
    for b in bd_employees:
        dob = getdate(b["date_of_birth"])
        try:
            bd_this = dob.replace(year=tdate.year)
        except ValueError:
            # Feb 29 in a non-leap year
            bd_this = dob.replace(year=tdate.year, day=28)
        delta = (bd_this - tdate).days
        person = {
            "name": b["name"],
            "employee_name": b["employee_name"],
            "employee_number": b.get("employee_number") or b["name"],
            "designation": b.get("designation"),
            "department": b.get("department"),
            "branch": b.get("sahayog_branch"),
            "date_of_birth": str(dob),
            "age": tdate.year - dob.year,
        }
        if delta == 0:
            birthdays_today.append(person)
        elif 0 < delta <= 7:
            person["days_until"] = delta
            birthdays_week.append(person)

    birthdays_today.sort(key=lambda x: x["employee_name"] or "")
    birthdays_week.sort(key=lambda x: x.get("days_until", 0))

    # 6. Attendance trend (last 7 days) — current month only
    attendance_trend = []
    if is_current_month and headcount:
        trend_raw = frappe.db.sql("""
            SELECT a.attendance_date as date,
                   SUM(CASE WHEN a.status IN ('Present', 'Work From Home') THEN 1
                            WHEN a.status = 'Half Day' THEN 0.5 ELSE 0 END) as present
            FROM `tabAttendance` a
            JOIN `tabEmployee` e ON a.employee = e.name
            WHERE a.attendance_date BETWEEN %s AND %s
              AND a.docstatus < 2
              AND e.custom_is_support_staff = 1
            GROUP BY a.attendance_date
        """, (first_day, today), as_dict=True)
        trend_map = {str(r.date): float(r.present or 0) for r in trend_raw}
        for i in range(6, -1, -1):
            d = add_days(tdate, -i)
            present = trend_map.get(str(d), 0)
            attendance_trend.append({
                "date": str(d),
                "present": present,
                "percentage": round(present / headcount * 100, 1),
            })

    return {
        "month": month,
        "is_current_month": is_current_month,
        "headcount": headcount,
        "lifecycle": lifecycle,
        "attendance": {
            "summary": attendance_summary,
            "percentage": att_percentage
        },
        "leaves": leave_summary,
        "branch_wise": branch_data,
        "alert_list": alert_list,
        "alert_title": alert_title,
        "birthdays_today": birthdays_today,
        "birthdays_week": birthdays_week,
        "attendance_trend": attendance_trend,
        "pending_requests": {
            "leaves": leave_summary["Open"],
            "corrections": frappe.db.count("Attendance Correction", {"status": "Pending"})
        }
    }

@frappe.whitelist()
def mark_attendance(employee, status, log_type=None, force=False):
    """
    Mark attendance or checkin for an employee.
    status: 'Present', 'Absent', 'Half Day'
    log_type: 'IN', 'OUT' (used when status is Present)
    force: if True, allows marking attendance on holidays (after user confirmation)
    """
    if not employee or not status:
        frappe.throw(_("Employee and Status are required"))

    # Normalize force param (comes as string from API call)
    if isinstance(force, str):
        force = force.lower() in ("true", "1", "yes")
    else:
        force = bool(force)

    today = nowdate()

    # Check if today is a holiday — return warning instead of hard block
    holiday_dates = _get_employee_holiday_dates(employee, today, today)
    if today in holiday_dates and not force:
        desc = holiday_dates[today]
        return {
            "success": False,
            "is_holiday": True,
            "holiday_name": desc,
            "message": "Today is a holiday: {0}".format(desc)
        }

    if status == "Present":
        # Create Employee Checkin record
        checkin = frappe.get_doc({
            "doctype": "Employee Checkin",
            "employee": employee,
            "time": frappe.utils.now_datetime(),
            "log_type": log_type or "IN",
            "device_id": "Portal"
        })
        checkin.insert(ignore_permissions=True)
        
        # Create Attendance record (if it doesn't exist)
        if not frappe.db.exists("Attendance", {"employee": employee, "attendance_date": today}):
            att = frappe.get_doc({
                "doctype": "Attendance",
                "employee": employee,
                "attendance_date": today,
                "status": "Present",
                "company": frappe.db.get_value("Employee", employee, "company")
            })
            att.insert(ignore_permissions=True)
            att.submit()
            
        return {"success": True, "message": "Check In and Marked Present"}

    elif status in ["Absent", "Half Day"]:
        # Create Attendance record
        if frappe.db.exists("Attendance", {"employee": employee, "attendance_date": today}):
            frappe.throw(_("Attendance already marked for today"))
            
        att = frappe.get_doc({
            "doctype": "Attendance",
            "employee": employee,
            "attendance_date": today,
            "status": status,
            "company": frappe.db.get_value("Employee", employee, "company")
        })
        att.insert(ignore_permissions=True)
        att.submit()
        return {"success": True, "message": f"Marked as {status}"}

@frappe.whitelist()
def request_attendance_correction(employee, attendance_date, requested_status, reason):
    """Create an Attendance Correction request from the portal."""
    if not employee or not attendance_date or not requested_status or not reason:
        frappe.throw(_("All fields are required"))

    # Attendance cycle lock: block correction requests for finalized (past) cycles
    if not can_override_cycle_lock() and is_cycle_locked(attendance_date):
        frappe.throw(_(
            "Attendance cycle for {0} is locked. Changes are not allowed; "
            "contact HR for an authorized override."
        ).format(formatdate(getdate(attendance_date), "dd-MMM-yyyy")))

    # Check if any correction request already exists for this date
    # (a pending one is still open; an approved one locks the date)
    existing_status = frappe.db.get_value("Attendance Correction", {
        "employee": employee,
        "attendance_date": attendance_date,
        "status": ["in", ["Draft", "Pending", "Approved"]]
    }, "status")
    if existing_status:
        if existing_status == "Approved":
            frappe.throw(_("This date is already locked — a correction request for it has been approved."))
        else:
            frappe.throw(_("A correction request for this date is already pending."))

    # Cross-lock: do not allow a correction if leave is already approved for this date
    approved_leave = frappe.db.exists("Leave Application", {
        "employee": employee,
        "status": "Approved",
        "from_date": ["<=", attendance_date],
        "to_date": [">=", attendance_date]
    })
    if approved_leave:
        frappe.throw(_("Leave is already approved for this date, so a correction request cannot be submitted."))

    # Get current status
    current_status = frappe.db.get_value("Attendance", {
        "employee": employee,
        "attendance_date": attendance_date
    }, "status")

    if not current_status:
        # Check if it was On Leave
        leave = frappe.get_all("Leave Application", filters={
            "employee": employee,
            "status": "Approved",
            "from_date": ["<=", attendance_date],
            "to_date": [">=", attendance_date]
        })
        if leave:
            current_status = "On Leave"

    # Unmarked dates count as "Not Marked" (valid Select option in Attendance Correction)
    current_status = current_status or "Not Marked"
    if current_status not in ["Present", "Absent", "Half Day", "On Leave", "Work From Home", "Not Marked"]:
        current_status = "Not Marked"

    doc = frappe.get_doc({
        "doctype": "Attendance Correction",
        "employee": employee,
        "attendance_date": attendance_date,
        "current_status": current_status,
        "requested_status": requested_status,
        "reason": reason,
        "requested_by": frappe.session.user,
        "status": "Pending"
    })
    doc.insert(ignore_permissions=True)
    
    return {"success": True, "message": _("Correction request submitted for approval")}

@frappe.whitelist()
def get_pending_attendance_corrections():
    """Fetch pending and historical attendance correction requests for the manager's branch or all for HR/Admin."""
    user = frappe.session.user
    roles = frappe.get_roles(user)

    # Get current manager's branch info
    emp_data = frappe.db.get_value("Employee", {"user_id": user, "status": "Active"}, ["name", "sahayog_branch", "sol_id"], as_dict=True)

    filters = {}

    # If Admin or HR, filter by support staff
    if "HR Manager" in roles or "HR User" in roles or "Administrator" in roles:
        support_staff = frappe.get_all("Employee", filters={"custom_is_support_staff": 1}, fields=["name"])
        filters["employee"] = ["in", [s.name for s in support_staff]]

    # If not Admin or HR, filter by branch staff
    if "HR Manager" not in roles and "HR User" not in roles and "Administrator" not in roles:
        is_bm = "Branch Manager" in roles
        is_sup = bool(emp_data) and _is_support_supervisor(emp_data.name)
        zone_sols = _zone_scope_sols(user)
        if zone_sols is not None and not is_bm:
            zone_staff = frappe.get_all("Employee", filters={"sahayog_branch": ["in", zone_sols], "custom_is_support_staff": 1}, fields=["name"])
            filters["employee"] = ["in", [s.name for s in zone_staff]]
        elif (is_bm or is_sup) and emp_data:
            branch_id = emp_data.sahayog_branch or emp_data.sol_id
            if is_bm and branch_id:
                # Get all employees in the branch
                branch_staff = frappe.get_all("Employee", filters={"sahayog_branch": branch_id, "custom_is_support_staff": 1}, fields=["name"])
                staff_names = [s.name for s in branch_staff]
                filters["employee"] = ["in", staff_names]
            else:
                # Fallback to direct reports if branch is missing
                subordinates = frappe.get_all("Employee", filters={"reports_to": emp_data.name, "custom_is_support_staff": 1}, fields=["name"])
                filters["employee"] = ["in", [s.name for s in subordinates]]
        else:
            return {"pending": [], "history": []}

    corrections = frappe.get_all("Attendance Correction",
        filters=filters,
        fields=["name", "employee", "employee_name", "attendance_date", "current_status", "requested_status", "reason", "requested_by", "status", "creation"],
        order_by="creation desc"
    )

    pending = [c for c in corrections if c.status == "Pending"]
    history = [c for c in corrections if c.status != "Pending"]

    return {"pending": pending, "history": history}

@frappe.whitelist()
def approve_attendance_correction(request_id, action="Approved"):
    """Approve or Reject an attendance correction request from the portal."""
    if not request_id:
        frappe.throw(_("Request ID is required"))
        
    doc = frappe.get_doc("Attendance Correction", request_id)
    
    if doc.status != "Pending":
        frappe.throw(_("This request is already {0}").format(doc.status))

    if _zone_scope_sols(frappe.session.user) is not None:
        frappe.throw(
            _("Zonal managers can view regularization requests but cannot approve or reject them."),
            frappe.PermissionError,
        )

    doc.status = action
    doc.approved_by = frappe.session.user
    doc.approval_date = frappe.utils.now_datetime()
    doc.save(ignore_permissions=True)
    
    # apply_correction is called inside on_update of the DocType
    
    return {"success": True, "message": _("Request {0} successfully").format(action)}

@frappe.whitelist()
def cancel_attendance_correction(employee, attendance_date):
    """Cancel a pending attendance correction request (mistake / change of mind)."""
    if not employee or not attendance_date:
        frappe.throw(_("Employee and date are required"))

    correction = frappe.db.get_value(
        "Attendance Correction",
        {
            "employee": employee,
            "attendance_date": attendance_date,
            "status": "Pending",
        },
        "name",
    )

    if not correction:
        frappe.throw(_("No pending correction request found for this date."))

    doc = frappe.get_doc("Attendance Correction", correction)

    user = frappe.session.user
    roles = frappe.get_roles(user)
    mgr_emp = frappe.db.get_value("Employee", {"user_id": user}, "name")
    is_supervisor = bool(mgr_emp) and frappe.db.exists(
        "Employee", {"name": doc.employee, "reports_to": mgr_emp})
    is_authorized = any(
        r in roles for r in ["HR Manager", "HR User", "Branch Manager", "Administrator"]
    ) or is_supervisor

    if doc.requested_by != user and not is_authorized:
        frappe.throw(
            _("You can only cancel your own correction requests."),
            frappe.PermissionError,
        )

    doc.status = "Cancelled"
    doc.save(ignore_permissions=True)

    return {"success": True, "message": _("Correction request cancelled")}

def _get_employee_holiday_dates(employee, from_date, to_date):
    """Return dict {date: description} of holidays for an employee within date range."""
    holiday_list = frappe.db.get_value("Employee", employee, "holiday_list")
    if not holiday_list:
        # State-based fallback (matches attendance report behaviour): support
        # staff usually have no holiday_list assigned, so derive it from the
        # branch's state. Falls back to "Standard Company Holidays".
        branch = frappe.db.get_value("Employee", employee, "sahayog_branch")
        state = ""
        if branch and frappe.db.exists("Sahayog Branch", branch):
            state = (frappe.db.get_value("Sahayog Branch", branch, "state") or "").strip()
        from frappe.utils import getdate
        _to = getdate(to_date) if not hasattr(to_date, "year") else to_date
        year = str(_to.year)
        all_lists = frappe.get_all("Holiday List", pluck="name")
        hl_by_state = {}
        for hl_name in all_lists:
            parts = hl_name.split(" - ")
            if len(parts) >= 2:
                hl_by_state[(parts[0].strip().upper(), parts[-1].strip())] = hl_name
        holiday_list = hl_by_state.get((state.upper(), year)) if state else None
        if not holiday_list and "Standard Company Holidays" in all_lists:
            holiday_list = "Standard Company Holidays"
    if not holiday_list:
        return {}

    holidays = frappe.db.sql("""
        SELECT holiday_date, description FROM `tabHoliday`
        WHERE parent = %(hl)s
          AND holiday_date BETWEEN %(from)s AND %(to)s
          AND weekly_off = 0
    """, {"hl": holiday_list, "from": from_date, "to": to_date}, as_dict=True)
    import re
    return {str(h.holiday_date): re.sub(r'<[^>]+>', '', h.description or '').strip() for h in holidays}


def get_sandwiched_holidays(employee, from_date, to_date, doj=None, lwd=None,
                            holiday_dates=None, attendance=None):
    """Holiday/weekly-off dates sandwiched between two absent working days.

    HR sandwich rule: if the nearest working day before and after a holiday
    (or Sunday) are both absent, the holiday itself counts as LOP. A submitted
    attendance/leave record on the holiday keeps it paid, and an approved
    leave/regularization on either side breaks the sandwich automatically.

    `attendance` may be passed as {date_str: status} to avoid extra queries
    (the attendance report already has the data). Returns a set of date
    strings (YYYY-MM-DD).
    """
    start = getdate(from_date)
    end = getdate(to_date)
    today = getdate(nowdate())
    win_start = max(start, getdate(doj)) if doj else start
    win_end = min(end, today)
    if lwd:
        win_end = min(win_end, getdate(lwd))
    if win_end < win_start:
        return set()

    if holiday_dates is None:
        holiday_dates = _get_employee_holiday_dates(employee, win_start, win_end)
    off_dates = {str(d) for d in holiday_dates}

    if attendance is None:
        rows = frappe.db.sql(
            """SELECT attendance_date, status FROM `tabAttendance`
               WHERE employee=%s AND attendance_date BETWEEN %s AND %s
                 AND docstatus = 1""",
            (employee, win_start, win_end), as_dict=True,
        )
        attendance = {str(r.attendance_date): r.status for r in rows}
    else:
        attendance = {str(k): v for k, v in attendance.items()}

    def is_off(day):
        return day.weekday() == 6 or str(day) in off_dates

    def is_absent(day):
        key = str(day)
        if key in attendance:
            return attendance[key] == "Absent"
        return not is_off(day)

    days = []
    day = win_start
    while day <= win_end:
        days.append(day)
        day = add_days(day, 1)

    sandwiched = set()
    for i, day in enumerate(days):
        # Only untouched off-days; a submitted record (leave/regularization)
        # on the holiday itself keeps it paid.
        if not is_off(day) or str(day) in attendance:
            continue
        prev_work = next((days[j] for j in range(i - 1, -1, -1)
                          if not is_off(days[j])), None)
        next_work = next((days[j] for j in range(i + 1, len(days))
                          if not is_off(days[j])), None)
        if prev_work and next_work and is_absent(prev_work) and is_absent(next_work):
            sandwiched.add(str(day))
    return sandwiched


@frappe.whitelist()
def get_employee_calendar(employee, month, year):
    """Fetch attendance and leave history for a specific employee and month."""
    from calendar import monthrange
    
    first_day = f"{year}-{month}-01"
    last_day = f"{year}-{month}-{monthrange(int(year), int(month))[1]}"
    
    # Fetch Attendance
    attendances = frappe.get_all("Attendance",
        filters={
            "employee": employee,
            "attendance_date": ["between", [first_day, last_day]]
        },
        fields=["attendance_date", "status"]
    )
    
    # Fetch Leaves
    leaves = frappe.get_all("Leave Application",
        filters={
            "employee": employee,
            "status": "Approved",
            "from_date": ["<=", last_day],
            "to_date": [">=", first_day]
        },
        fields=["from_date", "to_date", "leave_type", "half_day", "half_day_date"]
    )
    
    # Format for easy frontend mapping
    history = {str(att.attendance_date): att.status for att in attendances}
    
    # Add pending correction requests
    corrections = frappe.get_all("Attendance Correction",
        filters={
            "employee": employee,
            "attendance_date": ["between", [first_day, last_day]],
            "status": "Pending"
        },
        fields=["attendance_date"]
    )
    for corr in corrections:
        date_str = str(corr.attendance_date)
        if date_str not in history:
            history[date_str] = "Pending Correction"
        else:
            history[date_str] = f"{history[date_str]} (Correction Pending)"

    # Add approved correction context — appends to the actual attendance status
    # so the calendar CSS class (and approval workflow) remain completely untouched.
    approved_corrections = frappe.get_all("Attendance Correction",
        filters={
            "employee": employee,
            "attendance_date": ["between", [first_day, last_day]],
            "status": "Approved"
        },
        fields=["attendance_date"]
    )
    for corr in approved_corrections:
        date_str = str(corr.attendance_date)
        base = (history.get(date_str) or "Absent").replace(" (Unmarked)", "")
        history[date_str] = f"{base} (Regularization Approved)"
    
    # Add leave days — append approved context so the calendar tooltip shows
    # "(Leave Approved)" (mirrors the "(Regularization Approved)" pattern).
    for leave in leaves:
        start = getdate(leave.from_date)
        end = getdate(leave.to_date)
        curr = start
        while curr <= end:
            ds = str(curr)
            is_half = leave.half_day and (
                (leave.half_day_date and str(leave.half_day_date) == ds)
                or (not leave.half_day_date and start == end)
            )
            base = "Half Day" if is_half else "On Leave"
            history[ds] = f"{base} (Leave Approved)"
            curr = add_days(curr, 1)

    # Add pending (Open) leave requests
    pending_leaves = frappe.get_all("Leave Application",
        filters={
            "employee": employee,
            "status": "Open",
            "from_date": ["<=", last_day],
            "to_date": [">=", first_day]
        },
        fields=["from_date", "to_date", "half_day", "half_day_date"]
    )
    for pl in pending_leaves:
        start = getdate(pl.from_date)
        end = getdate(pl.to_date)
        curr = start
        while curr <= end:
            ds = str(curr)
            is_half = pl.half_day and (
                (pl.half_day_date and str(pl.half_day_date) == ds)
                or (not pl.half_day_date and start == end)
            )
            label = "Pending Half Day" if is_half else "Pending Leave"
            if ds not in history:
                history[ds] = label
            else:
                history[ds] = f"{history[ds]} (Leave Pending)"
            curr = add_days(curr, 1)

    # Add holiday dates (only if no attendance/leave already marked)
    holiday_info = _get_employee_holiday_dates(employee, first_day, last_day)
    for hd, desc in holiday_info.items():
        ds = str(hd)
        if ds not in history:
            history[ds] = f"Holiday: {desc}"

    # Unmarked past days count as Absent (never future days, holidays,
    # Sundays, or pre-joining days). Labelled so the reason is identifiable.
    doj = frappe.db.get_value("Employee", employee, "date_of_joining")
    doj_str = str(doj) if doj else ""
    today_str = str(getdate())
    cal_day = getdate(first_day)
    cal_end = getdate(last_day)
    while cal_day <= cal_end:
        ds = str(cal_day)
        if (ds not in history and ds <= today_str
                and cal_day.weekday() != 6
                and (not doj_str or ds >= doj_str)):
            history[ds] = "Absent (Unmarked)"
        cal_day = add_days(cal_day, 1)

    return history

@frappe.whitelist(allow_guest=False)
def get_leave_balances(employee):
    """Fetch accurate leave balances for the given employee.

    Computed from the Leave Ledger so the shown balance always reflects the
    initial allocation, monthly accrual credits, carry-forward and leave
    deductions (including half-day leaves).
    """
    from frappe.utils import today
    
    # Fetch active leave allocations (valid for today's date)
    allocations = frappe.get_all("Leave Allocation",
        filters={
            "employee": employee, 
            "docstatus": 1,
            "from_date": ["<=", today()],
            "to_date": [">=", today()]
        },
        fields=["name", "leave_type", "total_leaves_allocated", "unused_leaves", 
                "carry_forwarded_leaves_count", "from_date", "to_date"]
    )

    for alloc in allocations:
        # Total credited so far in this period (initial + monthly accrual + carry forward)
        total_allocated = frappe.db.sql("""
            SELECT COALESCE(SUM(leaves), 0)
            FROM `tabLeave Ledger Entry`
            WHERE employee = %s
              AND leave_type = %s
              AND docstatus = 1
              AND is_expired = 0
              AND leaves > 0
              AND from_date >= %s
              AND from_date <= %s
        """, (employee, alloc.leave_type, alloc.from_date, alloc.to_date))[0][0] or 0

        # Net available = credits minus debits (approved leave applications)
        unused = frappe.db.sql("""
            SELECT COALESCE(SUM(leaves), 0)
            FROM `tabLeave Ledger Entry`
            WHERE employee = %s
              AND leave_type = %s
              AND docstatus = 1
              AND is_expired = 0
              AND from_date >= %s
              AND from_date <= %s
        """, (employee, alloc.leave_type, alloc.from_date, alloc.to_date))[0][0] or 0

        alloc.total_leaves_allocated = flt(total_allocated)
        alloc.unused_leaves = flt(unused)
        
        # Remove internal fields not needed in frontend
        alloc.pop("from_date", None)
        alloc.pop("to_date", None)
        alloc.pop("name", None)

    return allocations

@frappe.whitelist()
def get_attendance_dashboard(employee, from_date=None, to_date=None):
    """Fetch attendance summary for dashboard."""
    from frappe.utils import get_first_day, get_last_day, today
    
    if not from_date:
        from_date = get_first_day(today())
    if not to_date:
        to_date = get_last_day(today())
        
    # Role-based validation
    user = frappe.session.user
    if user != "Administrator":
        roles = frappe.get_roles(user)
        if "HR Manager" not in roles and "HR User" not in roles:
            manager_data = frappe.db.get_value("Employee", {"user_id": user}, ["name", "sahayog_branch", "sol_id"], as_dict=True)
            manager_emp = manager_data.name if manager_data else None
            
            if employee != manager_emp:
                # 1. Check if it's a direct subordinate
                is_subordinate = frappe.db.exists("Employee", {"name": employee, "reports_to": manager_emp})
                
                # 2. Check if Branch Manager can see branch staff
                is_branch_staff = False
                if "Branch Manager" in roles and manager_data:
                    branch_id = manager_data.sahayog_branch or manager_data.sol_id
                    if branch_id:
                        emp_branch_data = frappe.db.get_value("Employee", employee, ["sahayog_branch", "sol_id"], as_dict=True)
                        if emp_branch_data and (emp_branch_data.sahayog_branch == branch_id or emp_branch_data.sol_id == branch_id):
                            is_branch_staff = True

                # 3. Check if zone-scoped user (Permission Manager) can see zone staff
                zone_sols = _zone_scope_sols(user)
                is_zone_staff = zone_sols is not None and _employee_in_zone_scope(employee, zone_sols)

                if not is_subordinate and not is_branch_staff and not is_zone_staff:
                    frappe.throw(_("You are not authorized to view this employee's dashboard"), frappe.PermissionError)

    filters = {
        "employee": employee,
        "attendance_date": ["between", [from_date, to_date]],
        "docstatus": 1
    }
    
    attendances = frappe.get_all("Attendance", filters=filters, fields=["status"])
    
    present_days = len([a for a in attendances if a.status in ["Present", "Work From Home"]])
    absent_days = len([a for a in attendances if a.status == "Absent"])
    leave_days = len([a for a in attendances if a.status == "On Leave"])
    half_days = len([a for a in attendances if a.status == "Half Day"])
    
    attendance_marked = len(attendances)
    
    # Calculate Monthly Summary & Find Missing Dates
    from frappe.utils import getdate, add_days, formatdate
    curr = getdate(from_date)
    end = getdate(to_date)
    today_dt = getdate(today())
    if end > today_dt:
        end = today_dt
        
    marked_dates = set([str(a.attendance_date) for a in frappe.get_all("Attendance", filters={"employee": employee, "attendance_date": ["between", [from_date, to_date]], "docstatus": ["<", 2]}, fields=["attendance_date"])])
    
    working_days_count = 0
    missing_dates = []
    
    temp_curr = curr
    while temp_curr <= end:
        if temp_curr.weekday() != 6: # Exclude Sundays
            working_days_count += 1
            date_str = str(temp_curr)
            if date_str not in marked_dates:
                missing_dates.append(formatdate(temp_curr, "dd-MMM"))
        temp_curr = add_days(temp_curr, 1)

    missing_days = len(missing_dates)

    # Unmarked past days count as Absent (missing list retained as action list).
    absent_days += missing_days

    # Correction Requests
    corrections_data = frappe.get_all("Attendance Correction", filters={
        "employee": employee,
        "attendance_date": ["between", [from_date, to_date]]
    }, fields=["name", "attendance_date", "current_status", "requested_status", "reason", "status"])
    
    corr_stats = {
        "pending_count": len([c for c in corrections_data if c.status == "Pending"]),
        "approved_count": len([c for c in corrections_data if c.status == "Approved"]),
        "rejected_count": len([c for c in corrections_data if c.status == "Rejected"]),
        "pending": [c for c in corrections_data if c.status == "Pending"],
        "approved": [c for c in corrections_data if c.status == "Approved"],
        "rejected": [c for c in corrections_data if c.status == "Rejected"],
        "total": len(corrections_data)
    }

    # Leave Requests
    leaves_data = frappe.get_all("Leave Application", filters={
        "employee": employee,
        "from_date": ["between", [from_date, to_date]]
    }, fields=["name", "leave_type", "from_date", "to_date", "status", "total_leave_days", "description"])
    
    leave_stats = {
        "pending_count": len([l for l in leaves_data if l.status == "Open"]),
        "approved_count": len([l for l in leaves_data if l.status == "Approved"]),
        "rejected_count": len([l for l in leaves_data if l.status == "Rejected"]),
        "pending": [l for l in leaves_data if l.status == "Open"],
        "approved": [l for l in leaves_data if l.status == "Approved"],
        "rejected": [l for l in leaves_data if l.status == "Rejected"]
    }

    # Employee & Manager Info
    emp_info = frappe.db.get_value("Employee", employee, ["employee_name", "designation", "branch", "reports_to"], as_dict=True)
    reporting_to = {"name": _("Not Set"), "designation": ""}
    if emp_info.reports_to:
        rep_data = frappe.db.get_value("Employee", emp_info.reports_to, ["employee_name", "designation"], as_dict=True)
        if rep_data:
            reporting_to = {"name": rep_data.employee_name, "designation": rep_data.designation}

    attendance_percentage = 0
    if working_days_count > 0:
        # HR Reporting Logic: (Present + HalfDay*0.5) / Expected Working Days
        effective_present = present_days + (half_days * 0.5)
        attendance_percentage = round((effective_present / working_days_count) * 100, 2)
        
    return {
        "employee_info": {
            "name": emp_info.employee_name,
            "designation": emp_info.designation,
            "branch": emp_info.branch
        },
        "statistics": {
            "marked_days": attendance_marked,
            "present_days": present_days,
            "absent_days": absent_days,
            "leave_days": leave_days,
            "half_days": half_days,
            "attendance_percentage": attendance_percentage,
        },
        "monthly_summary": {
            "total_working": working_days_count,
            "marked": attendance_marked,
            "missing": missing_days,
            "missing_dates": missing_dates
        },
        "corrections": corr_stats,
        "leaves": leave_stats,
        "leave_balances": get_leave_balances(employee),
        "reporting_to": reporting_to
    }

@frappe.whitelist()
def upload_leave_allocations():
    """Upload Leave Allocation via CSV/JSON.
    Expects a file upload (CSV/Excel) with columns:
      Employee Code, Leave Type, From Date, To Date, New Leaves
    Or a JSON payload with same fields.
    """
    from frappe.utils.csvutils import read_csv_content
    from frappe.utils.xlsxutils import read_xlsx_file_from_attached_file

    roles = frappe.get_roles(frappe.session.user)
    if not any(r in roles for r in ["Administrator", "HR Manager", "HR User"]):
        frappe.throw(_("Not authorized"), frappe.PermissionError)

    file_doc = frappe.request.files.get("file")
    if not file_doc:
        return {"success": False, "message": _("No file uploaded")}

    try:
        ext = file_doc.filename.rsplit(".", 1)[-1].lower() if "." in file_doc.filename else ""
        content = file_doc.read()

        if ext == "csv":
            rows = read_csv_content(content)
        elif ext in ("xlsx", "xls"):
            rows = read_xlsx_file_from_attached_file(fcontent=content)
        else:
            return {"success": False, "message": _("Unsupported file format: '{0}'. Please upload CSV or XLSX").format(ext or "unknown")}

        if not rows or len(rows) < 2:
            return {"success": False, "message": _("File is empty or has no data rows")}

        header = [h.strip().lower() for h in rows[0]]
        required = ["employee code", "leave type", "new leaves"]
        missing_cols = [r for r in required if r not in header]
        if missing_cols:
            return {"success": False, "message": _("Missing required column(s): {0}. Found columns: {1}").format(", ".join(missing_cols), ", ".join(header))}

        results = {"created": 0, "updated": 0, "errors": []}

        for i, row in enumerate(rows[1:], start=2):
            if not any(row):
                continue
            row_data = {}
            for j, col in enumerate(header):
                raw = row[j] if j < len(row) else None
                val = "" if raw is None else str(raw).strip()
                row_data[col] = val

            emp_code = row_data.get("employee code", "").strip()
            leave_type = row_data.get("leave type", "").strip()
            new_leaves = frappe.utils.flt(row_data.get("new leaves", 0))
            from_date = row_data.get("from date", "").strip()
            to_date = row_data.get("to date", "").strip()

            if not emp_code or not leave_type or new_leaves <= 0:
                results["errors"].append(f"Row {i}: Missing required fields (employee code, leave type, valid new leaves)")
                continue

            if not frappe.db.exists("Employee", emp_code):
                results["errors"].append(f"Row {i}: Employee '{emp_code}' not found")
                continue

            if not frappe.db.exists("Leave Type", leave_type):
                results["errors"].append(f"Row {i}: Leave Type '{leave_type}' not found")
                continue

            try:
                # Normalize dates to YYYY-MM-DD
                try:
                    from_date = str(getdate(from_date)) if from_date else ""
                    to_date = str(getdate(to_date)) if to_date else ""
                except Exception as de:
                    results["errors"].append(f"Row {i}: Invalid date format: {de}")
                    continue

                # Determine allocation period
                if not from_date:
                    from_date = frappe.utils.today()
                if not to_date:
                    to_date = f"{frappe.utils.getdate(from_date).year}-12-31"
                elif getdate(to_date) < getdate(from_date):
                    results["errors"].append(f"Row {i}: To Date ({to_date}) is before From Date ({from_date})")
                    continue

                # Check for existing allocation
                existing = frappe.db.get_value("Leave Allocation", {
                    "employee": emp_code,
                    "leave_type": leave_type,
                    "docstatus": 1,
                    "from_date": ("<=", to_date),
                    "to_date": (">=", from_date),
                }, "name")

                # Current balance before adjustment
                current_bal = 0
                for _b in get_leave_balances(emp_code):
                    if _b.leave_type == leave_type:
                        current_bal = flt(_b.unused_leaves)
                        break

                if existing:
                    doc = frappe.get_doc("Leave Allocation", existing)
                    orig_from = doc.from_date
                    orig_to = doc.to_date
                    # Do NOT update new_leaves_allocated here: saving a submitted
                    # allocation triggers on_update_after_submit which auto-creates
                    # a ledger entry (duplicate). Balance is adjusted manually below.
                    # Adjust ledger so actual balance becomes `new_leaves`
                    # Keep original period so existing ledger entries stay included.
                    delta = flt(new_leaves) - flt(current_bal)
                    if abs(delta) > 0.0001:
                        from hrms.hr.doctype.leave_ledger_entry.leave_ledger_entry import create_leave_ledger_entry
                        create_leave_ledger_entry(
                            doc,
                            frappe._dict(
                                leaves=delta,
                                from_date=orig_from,
                                to_date=orig_to,
                                is_carry_forward=0,
                                is_expired=0,
                                is_lwp=0,
                            ),
                            submit=True,
                        )
                    results["updated"] += 1
                else:
                    doc = frappe.get_doc({
                        "doctype": "Leave Allocation",
                        "employee": emp_code,
                        "leave_type": leave_type,
                        "from_date": from_date,
                        "to_date": to_date,
                        "new_leaves_allocated": new_leaves,
                        "carry_forward": 0,
                    })
                    doc.insert(ignore_permissions=True)
                    doc.submit()
                    # Adjust for any pre-existing balance so net balance = new_leaves
                    delta = -flt(current_bal)
                    if abs(delta) > 0.0001:
                        from hrms.hr.doctype.leave_ledger_entry.leave_ledger_entry import create_leave_ledger_entry
                        create_leave_ledger_entry(
                            doc,
                            frappe._dict(
                                leaves=delta,
                                from_date=from_date,
                                to_date=to_date,
                                is_carry_forward=0,
                                is_expired=0,
                                is_lwp=0,
                            ),
                            submit=True,
                        )
                    results["created"] += 1
            except Exception as e:
                results["errors"].append(f"Row {i}: {str(e)}")

        return {
            "success": True,
            "message": _("Created: {0}, Updated: {1}, Errors: {2}").format(
                results["created"], results["updated"], len(results["errors"])
            ),
            "details": results,
        }
    except Exception as e:
        import traceback
        frappe.log_error(traceback.format_exc(), "Upload Leave Allocations")
        return {
            "success": False,
            "message": _("Unexpected error during upload: {0}").format(str(e)),
        }
