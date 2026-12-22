import frappe
from frappe import _
from frappe.utils import getdate


def validate(doc, method):
    """Restrict Earned Leave before confirmation — EL credits from DOJ but
    can only be availed after the date of confirmation."""
    if doc.leave_type != "Earned Leave":
        return

    # Use db.get_value (not get_doc): get_doc enforces Employee read
    # permission and throws PermissionError (403) for users whose Employee
    # User Permission restricts them to their own record, even when the
    # Leave Application insert itself uses ignore_permissions=True.
    confirmation_date = frappe.db.get_value("Employee", doc.employee, "final_confirmation_date")
    if not confirmation_date:
        frappe.throw(
            _("Earned Leave cannot be availed before confirmation. Your employment is not yet confirmed."),
            title=_("Earned Leave Restricted"),
        )

    if getdate(doc.from_date) < getdate(confirmation_date):
        frappe.throw(
            _("Earned Leave can only be availed after the date of confirmation ({0}).").format(
                frappe.format(confirmation_date)
            ),
            title=_("Earned Leave Restricted"),
        )
