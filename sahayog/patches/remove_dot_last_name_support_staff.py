import frappe


def _clean_name(name):
    """Remove standalone '.' tokens (e.g. 'Ramya .' -> 'Ramya')."""
    return " ".join(p for p in (name or "").split() if p != ".")


def execute():
    # Support staff created with '.' as last_name (single-name employees).
    # HRMS last_name is optional, so blank it and clean employee_name.
    employees = frappe.db.sql(
        """SELECT name, employee_name, first_name, middle_name, user_id
           FROM `tabEmployee`
           WHERE custom_is_support_staff = 1 AND TRIM(last_name) = '.'""",
        as_dict=True,
    )

    for emp in employees:
        clean_name = _clean_name(emp.employee_name) or _clean_name(
            f"{emp.first_name or ''} {emp.middle_name or ''}"
        )
        frappe.db.set_value(
            "Employee",
            emp.name,
            {"last_name": None, "employee_name": clean_name or None},
            update_modified=False,
        )

        # Most linked login users mirror the same trailing-dot name.
        if emp.user_id and frappe.db.exists("User", emp.user_id):
            full_name = frappe.db.get_value("User", emp.user_id, "full_name")
            cleaned = _clean_name(full_name)
            if cleaned and cleaned != (full_name or ""):
                frappe.db.set_value(
                    "User", emp.user_id, "full_name", cleaned, update_modified=False
                )

    frappe.db.commit()
