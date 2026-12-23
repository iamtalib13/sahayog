import frappe


def execute():
    """Set Division to Retail Branch Banking for support staff without one."""
    frappe.db.sql(
        """
        UPDATE `tabEmployee`
        SET custom_division = %s
        WHERE IFNULL(custom_is_support_staff, 0) = 1
          AND IFNULL(TRIM(custom_division), '') = ''
        """,
        ("Retail Branch Banking",),
    )
    frappe.db.commit()
