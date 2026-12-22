import frappe
from frappe import _
from hrms.hr.doctype.leave_application.leave_application import (
    LeaveApplication,
    get_number_of_leave_days,
)


class CustomLeaveApplication(LeaveApplication):
    def validate_balance_leaves(self):
        # Portal applies (sahayog.api.leave.apply_leave) set this flag: the
        # portal has already validated the balance using Sahayog's ledger
        # definition (is_expired=0 entries in the allocation period, which is
        # what the balance cards/reports show). Skipping HRMS's re-check here
        # avoids false 417s for employees whose ledger has mid-period
        # is_expired=1 expiry entries (e.g. P335): HRMS excludes the expired
        # credit from the allocation total AND subtracts the expiry entry
        # again via get_manually_expired_leaves, driving its balance negative
        # while the portal balance is positive. Desk-created applications
        # (flag unset) keep the standard HRMS validation.
        if not frappe.flags.get("sahayog_skip_balance_validation"):
            return super().validate_balance_leaves()

        if self.from_date and self.to_date:
            self.total_leave_days = get_number_of_leave_days(
                self.employee,
                self.leave_type,
                self.from_date,
                self.to_date,
                self.half_day,
                self.half_day_date,
            )
            if self.total_leave_days <= 0:
                frappe.throw(
                    _(
                        "The day(s) on which you are applying for leave are holidays. You need not apply for leave."
                    )
                )
    def validate_back_dated_application(self):
        # Allow applications inside the current active allocation period even if
        # a future carry-forward allocation already exists. Falls through to the
        # standard HRMS check, which still blocks truly back-dated/gap leaves.
        alloc_on_to_date = self.get_allocation_based_on_application_dates()[1]
        if alloc_on_to_date:
            return
        super().validate_back_dated_application()
