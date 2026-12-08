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
