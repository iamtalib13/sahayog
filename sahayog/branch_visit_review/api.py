import frappe


@frappe.whitelist()
def get_branch_manager(sol_id):
    return frappe.get_list(
        "Employee",
        filters={"sol_id": sol_id, "designation": "BRANCH MANAGER"},
        fields=["name", "employee_name", "sol_id", "designation", "user_id"],
        limit_page_length=0,
    )


def _map_ticket_status_to_action_status(ticket_status):
    status = (ticket_status or "").strip()
    if status in ("Resolved", "Closed"):
        return "Resolved"
    if status in ("In-Progress", "Read", "Re-Opened"):
        return "In Progress"
    return "Open"


def sync_ticket_status_to_branch_visit_action(doc, method=None):
    """Sync Sahayog Ticket status to linked Branch Visit Action Item row(s)."""
    try:
        ticket_status = getattr(doc, "status", None)
        if not ticket_status:
            return

        action_status = _map_ticket_status_to_action_status(ticket_status)
        rows = frappe.get_all(
            "Branch Visit Action Item",
            filters={"sahayog_ticket": doc.name},
            fields=["name", "status", "parent"],
        )
        for row in rows:
            if row.status != action_status:
                frappe.db.set_value(
                    "Branch Visit Action Item",
                    row.name,
                    "status",
                    action_status,
                    update_modified=False,
                )
    except Exception:
        frappe.log_error(
            title="Failed to sync Sahayog Ticket status to Branch Visit Action Item",
            message=frappe.get_traceback(),
        )


@frappe.whitelist()
def get_template_items(template):
    return frappe.get_all(
        "Branch Visit Template Item",
        filters={"parent": template},
        fields=["category", "parameter_name", "response_type", "is_mandatory", "for"],
        order_by="idx asc",
        limit_page_length=0,
    )


@frappe.whitelist()
def get_employee_list():
    employees = frappe.get_all(
        "Employee",
        fields=["name", "employee_name", "user_id"],
        order_by="employee_name asc",
        limit_page_length=0,
    )

    user_ids = list({emp.user_id for emp in employees if emp.user_id})
    user_map = {}
    if user_ids:
        users = frappe.get_all(
            "User",
            filters={"name": ["in", user_ids]},
            fields=["name", "full_name", "username"],
            limit_page_length=0,
        )
        user_map = {user.name: user for user in users}

    for emp in employees:
        user = user_map.get(emp.user_id or "", {})
        emp["user_name"] = (
            user.get("full_name")
            or user.get("username")
            or emp.employee_name
            or emp.name
        )

    return employees


def can_sign_visitor(visited_by=None, user=None):
    user = user or frappe.session.user
    if user == "Administrator":
        return True
    if not visited_by:
        return False
    if frappe.db.get_value("Employee", visited_by, "user_id") == user:
        return True
    return frappe.db.get_value("Employee", {"user_id": user}, "name") == visited_by


@frappe.whitelist()
def can_visitor_sign_off(visited_by=None):
    return can_sign_visitor(visited_by)


def can_sign_branch_head(branch=None, user=None):
    user = user or frappe.session.user
    if user == "Administrator":
        return True
    if not branch:
        return False
    sol_id = frappe.db.get_value("Sahayog Branch", branch, "sol_id")
    if not sol_id:
        return False
    managers = get_branch_manager(sol_id) or []
    return any(manager.get("user_id") == user for manager in managers)


@frappe.whitelist()
def can_branch_head_sign_off(branch=None):
    return can_sign_branch_head(branch)


VISIT_DETAILS_DESIGNATIONS = ("Cluster Head", "Regional Head (RH)", "Zonal Head (ZH)")


def can_edit_visit_details(visited_by=None, user=None):
    user = user or frappe.session.user
    if user == "Administrator":
        return True
    if can_sign_visitor(visited_by, user):
        return True
    return bool(
        frappe.db.get_value(
            "Employee",
            {"user_id": user, "designation": ("in", VISIT_DETAILS_DESIGNATIONS)},
            "name",
        )
    )


@frappe.whitelist()
def can_user_edit_visit_details(visited_by=None):
    return can_edit_visit_details(visited_by)


@frappe.whitelist()
def get_visit_details_designations():
    return list(VISIT_DETAILS_DESIGNATIONS)


def auto_assign_bvr_ticket_on_stage_date():
    """Nightly (10 PM) job: move BVR Sahayog Tickets to the due stage handler.

    For every open BVR Sahayog Ticket, find its latest Ticket Status Log
    stage whose stage_tat_date is today or earlier and, when that stage's
    handled-by employee differs from the current assignee, update
    assigned_to to that employee's user and log the auto-assignment.
    Returns the number of tickets reassigned.
    """
    if not frappe.db.exists("DocType", "Ticket Status Log"):
        return 0
    if not frappe.db.has_column("Ticket Status Log", "stage_tat_date"):
        return 0
    if not frappe.db.has_column("Ticket Status Log", "handled_by_employee"):
        return 0

    today = frappe.utils.getdate()
    tickets = frappe.get_all(
        "Sahayog Ticket",
        filters={
            "dept_name": "Admin",
            "ticket_type": "Branch Visit Review Queary",
            "status": ["in", ["Open", "In-Progress"]],
        },
        fields=["name", "status", "assigned_to"],
        limit_page_length=0,
    )

    updated = 0
    for ticket in tickets:
        stages = frappe.get_all(
            "Ticket Status Log",
            filters={
                "parent": ticket.name,
                "parenttype": "Sahayog Ticket",
                "parentfield": "status_log",
                "stage_tat_date": ["<=", today],
                "handled_by_employee": ["is", "set"],
            },
            fields=["stage", "stage_tat_date", "handled_by_employee"],
            order_by="stage_tat_date desc, idx desc",
            limit=1,
        )
        if not stages:
            continue

        stage = stages[0]
        stage_user = frappe.db.get_value("Employee", stage.handled_by_employee, "user_id")
        if not stage_user or stage_user == ticket.assigned_to:
            continue

        frappe.db.set_value(
            "Sahayog Ticket",
            ticket.name,
            {
                "assigned_to": stage_user,
                "assigned_to_name": frappe.db.get_value("User", stage_user, "full_name"),
            },
        )

        frappe.get_doc(
            {
                "doctype": "Ticket Status Log",
                "parent": ticket.name,
                "parenttype": "Sahayog Ticket",
                "parentfield": "status_log",
                "idx": frappe.db.count("Ticket Status Log", {"parent": ticket.name}) + 1,
                "stage": stage.stage,
                "stage_tat_date": stage.stage_tat_date,
                "handled_by_employee": stage.handled_by_employee,
                "from_status": ticket.status,
                "to_status": ticket.status,
                "status_change_by": frappe.session.user or "Administrator",
                "status_change_on": frappe.utils.now_datetime(),
                "status_remark": f"Auto-assigned to {stage.stage} handler on stage TAT date",
            }
        ).insert(ignore_permissions=True)

        updated += 1

    return updated


def _is_branch_visit_review_admin(user):
    return user == "Administrator" or "System Manager" in frappe.get_roles(user)


def _branch_head_matches_employee(branch_head, employee_name):
    value = (branch_head or "").strip()
    if not employee_name or not value:
        return False
    return value == employee_name or value.endswith(f"({employee_name})")


def get_branch_visit_review_permission_query(user=None, doctype=None):
    """List visibility for Branch Visit Review.

    Administrator/System Manager see all. Everyone else sees records they
    own, records they visited, records where they are the branch_head
    (e.g. "Name(90)"), records with no visitor yet, and -- for
    Administration-department employees -- Administration records.
    """
    user = user or frappe.session.user
    if _is_branch_visit_review_admin(user):
        return ""

    t = "`tabBranch Visit Review`"
    clauses = [
        f"{t}.owner = {frappe.db.escape(user)}",
        f"ifnull({t}.visited_by, '') = ''",
    ]

    employee = frappe.db.get_value(
        "Employee", {"user_id": user}, ["name", "department"], as_dict=True
    )
    if employee:
        clauses.append(f"{t}.visited_by = {frappe.db.escape(employee.name)}")
        clauses.append(f"{t}.branch_head = {frappe.db.escape(employee.name)}")
        like_pattern = "%(" + employee.name.replace("%", "\\%").replace("_", "\\_") + ")%"
        clauses.append(f"{t}.branch_head LIKE {frappe.db.escape(like_pattern)}")
        if (employee.department or "").strip() in ("Administration", "Admin"):
            clauses.append(f"{t}.department in ('Administration', 'Admin')")

    return "(" + " or ".join(clauses) + ")"


def has_branch_visit_review_permission(doc, ptype=None, user=None):
    """Read/write access for Branch Visit Review records."""
    if ptype not in (None, "read", "write", "submit", "cancel", "delete"):
        return None

    user = user or frappe.session.user
    if _is_branch_visit_review_admin(user):
        return True

    def _get(fieldname):
        return doc.get(fieldname) if hasattr(doc, "get") else getattr(doc, fieldname, None)

    def _has(fieldname):
        if isinstance(doc, dict):
            return fieldname in doc
        return hasattr(doc, fieldname)

    # Partial dicts from linked-doctype queries only carry selected
    # fields; stay inconclusive there instead of denying the query.
    if not any(_has(field) for field in ("owner", "visited_by", "branch_head", "department")):
        return None

    if _get("owner") == user:
        return True

    employee = frappe.db.get_value(
        "Employee", {"user_id": user}, ["name", "department"], as_dict=True
    )
    if not employee:
        return False

    if _get("visited_by") == employee.name:
        return True

    # Edit-like actions: only creator, visited_by, Administrator/System Manager.
    # Branch head is allowed at permission level; controller restricts to BM-only fields.
    if ptype in ("write", "submit", "cancel", "delete"):
        if _branch_head_matches_employee(_get("branch_head"), employee.name):
            return True
        return False

    # Read access: allow branch head and same admin-department users.
    if _branch_head_matches_employee(_get("branch_head"), employee.name):
        return True
    if (employee.department or "").strip() in (
        "Administration",
        "Admin",
    ) and (_get("department") or "").strip() in ("Administration", "Admin"):
        return True

    return False
