# Copyright (c) 2026, Developer Team and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document

from sahayog.agent_and_bdo.ld_holidays import (
    evaluate_training_holidays,
    parse_scheduled_dates,
)

COMPLETION_FIELDS = [
    "training_delivered",
    "attendance_marked",
    "pre_assessment_taken",
    "post_assessment_taken",
    "feedback_taken",
]


MANUAL_STATUSES = ("Rescheduled", "Cancelled", "Postponed")

def get_training_status(doc, for_date=None):
    """
    Derive the calendar status of a Training (plain, non-submittable form).

    Completed      -> all 5 completion checks ticked
    In Progress    -> 1-4 completion checks ticked
    Rescheduled/Cancelled/Postponed -> manual lifecycle override (0 checks)
    Draft          -> no schedule yet (dates missing)
    Upcoming       -> 0 checks, on/after today
    Pending        -> 0 checks, before today
    """
    score = sum(1 for f in COMPLETION_FIELDS if doc.get(f))
    if score == len(COMPLETION_FIELDS):
        return "Completed"
    if score > 0:
        return "In Progress"

    override = doc.get("status_override")
    if override in MANUAL_STATUSES:
        return override

    ref = for_date or frappe.utils.getdate()
    end = doc.get("to_date") or doc.get("from_date")
    scheduled = parse_scheduled_dates(doc.get("scheduled_dates"))
    if scheduled:
        # Actual conducted days may exclude Sundays/holidays at the range edge.
        end = max(scheduled)
    if not end:
        return "Draft"
    training_date = frappe.utils.getdate(end)
    if training_date and training_date >= ref:
        return "Upcoming"
    return "Pending"


class Training(Document):
    def before_insert(self):
        if not self.trainer:
            self.set_trainer_from_user()

    def before_save(self):
        self.status = get_training_status(self)
        self._sync_geographies()

    def validate(self):
        _flags = getattr(self, "flags", None)
        if (
            self.program_duration_hours
            and (not self.start_time or not self.end_time)
            and not (_flags and _flags.get("ignore_time_autofill"))
        ):
            try:
                h = float(self.program_duration_hours)
                if h > 0:
                    if not self.start_time:
                        self.start_time = "10:00:00"
                    if not self.end_time:
                        start_sec = 10 * 3600
                        end_sec = min(18 * 3600, start_sec + int(round(h * 3600)))
                        eh = end_sec // 3600
                        em = (end_sec % 3600) // 60
                        self.end_time = f"{eh:02d}:{em:02d}:00"
            except (ValueError, TypeError):
                pass
        if self.from_date and self.to_date:
            if frappe.utils.getdate(self.to_date) < frappe.utils.getdate(self.from_date):
                frappe.throw(_("To Date cannot be before From Date."))
        if self.start_time and self.end_time:
            if frappe.utils.get_time(self.end_time) < frappe.utils.get_time(self.start_time):
                frappe.throw(_("End Time cannot be before Start Time."))
        self._validate_geographies()
        self._validate_no_holiday_sunday()
        self._validate_participant_types()
        self._validate_completed_budget()
        self._validate_budget_cap()

    def _sync_geographies(self):
        if self.get("geographies"):
            for row in self.geographies:
                if row.branch:
                    geo = frappe.db.get_value(
                        "Sahayog Branch", row.branch, ["zone", "region", "district"], as_dict=True
                    )
                    if geo:
                        row.zone = geo.zone or row.zone or ""
                        row.region = geo.region or row.region or ""
                        row.district = geo.district or row.district or ""
            first = self.geographies[0]
            self.branch = first.branch or self.branch
            self.zone = first.zone or self.zone
            self.region = first.region or self.region
            self.district = first.district or self.district
        elif self.branch:
            geo = frappe.db.get_value(
                "Sahayog Branch", self.branch, ["zone", "region", "district"], as_dict=True
            )
            zone = (geo.zone if geo else None) or self.zone or ""
            region = (geo.region if geo else None) or self.region or ""
            district = (geo.district if geo else None) or self.district or ""
            self.append("geographies", {
                "branch": self.branch,
                "zone": zone,
                "region": region,
                "district": district,
            })

    def _validate_geographies(self):
        if self.get("geographies"):
            seen = set()
            for row in self.geographies:
                if not row.branch:
                    frappe.throw(_("Branch is required in Geographies table (row {0}).").format(row.idx))
                if row.branch in seen:
                    frappe.throw(_("Duplicate branch '{0}' in Geographies.").format(row.branch))
                seen.add(row.branch)

    def _validate_no_holiday_sunday(self):
        if not self.from_date:
            return
        # Historical bulk migration inserts past conducted trainings, which
        # may legitimately fall on a Sunday/holiday. The upload sets this
        # per-document flag; normal scheduling validation is untouched.
        flags = getattr(self, "flags", None)
        if flags and flags.get("ignore_holiday_check"):
            return
        # Rule: block only when the trainer (or the whole training) is on
        # holiday. A holiday in *some* selected states is allowed with a
        # warning because the trainer may belong to a different state.
        geos = self.get("geographies") or []
        branches = [g.branch for g in geos if g.branch] if geos else (
            [self.branch] if self.branch else []
        )
        trainer = (self.trainer or "").strip() or None
        scheduled = parse_scheduled_dates(self.get("scheduled_dates"))
        warnings = []
        if scheduled:
            # Portal multi-day trainings persist only actual conducted dates.
            # Validate those dates (not the full inclusive range) so an
            # excluded Sunday/holiday inside the range does not block.
            for day in scheduled:
                block, day_warnings = evaluate_training_holidays(
                    trainer=trainer,
                    from_date=day,
                    to_date=day,
                    branches=branches,
                )
                if block:
                    frappe.throw(block)
                warnings.extend(day_warnings)
        else:
            block, warnings = evaluate_training_holidays(
                trainer=trainer,
                from_date=self.from_date,
                to_date=self.to_date or self.from_date,
                branches=branches,
            )
            if block:
                frappe.throw(block)
        if warnings:
            frappe.msgprint(
                "<br>".join(warnings),
                title=_("Holiday notice"),
                indicator="orange",
                alert=True,
            )

    def _validate_completed_budget(self):
        # Completed = all 5 checks ticked -> both budget fields mandatory, min ₹1.
        # (Completion itself is never blocked: the portal ticks checks via
        # set_value which bypasses validate; desk completions are done by
        # L&D Admin who can fill budget on the same form.)
        if not all(self.get(f) for f in COMPLETION_FIELDS):
            return
        for fld, label in (
            ("budget_amount", _("Budget Amount")),
            ("actual_expense", _("Actual Expense")),
        ):
            if not self.get(fld) or frappe.utils.flt(self.get(fld)) < 1:
                frappe.throw(
                    _("{0} is mandatory (minimum ₹1) when training is Completed.").format(label)
                )

    def _validate_checks_require_participants(self):
        # Any completion check needs participants; agent trainings additionally
        # need every agent's attendance marked (Present/Absent).
        if not any(self.get(f) for f in COMPLETION_FIELDS):
            return
        parts = self.get("participants") or []
        if not parts:
            frappe.throw(_("Add participants before marking completion."))
        agents = [p for p in parts if (p.reference_doctype or "Employee") == "Agent"]
        if agents and any((p.attendance_status or "") not in ("Present", "Absent") for p in agents):
            frappe.throw(_("Mark attendance for all swayamsevikas before marking completion."))

    def _validate_participant_types(self):
        if self.get("participants"):
            types = {p.reference_doctype or "Employee" for p in self.participants if p.agent_employee}
            if len(types) > 1:
                frappe.throw(_("A training cannot have mixed participants. Please select either Employees or SwayamSevikas only."))

    def _validate_budget_cap(self):
        # Actual Expense can never exceed Budget Amount (when both are set).
        b = self.get("budget_amount")
        a = self.get("actual_expense")
        if b in (None, "") or a in (None, ""):
            return
        if frappe.utils.flt(a) > frappe.utils.flt(b):
            frappe.throw(_("Actual Expense (₹{0}) cannot exceed Budget Amount (₹{1}).").format(
                frappe.utils.fmt_money(a), frappe.utils.fmt_money(b)))

    def set_trainer_from_user(self):
        # System Manager / Administrator may create trainings without a linked Employee
        roles = frappe.get_roles(frappe.session.user)
        if "Administrator" in roles or "System Manager" in roles:
            return
        employee = frappe.db.get_value(
            "Employee", {"user_id": frappe.session.user}, ["name", "employee_name"], as_dict=True
        )
        if not employee:
            frappe.throw(_("No active Employee is linked to your account. Please contact the L&D Admin."))
        self.trainer = employee.employee_name


@frappe.whitelist()
def get_branch_geo(branch):
    """Return zone / region / district for a Sahayog Branch (autofill on the form)."""
    if not branch:
        return {}
    geo = frappe.db.get_value(
        "Sahayog Branch", branch, ["zone", "region", "district"], as_dict=True
    )
    return geo or {}


@frappe.whitelist()
def get_branch_employees(branch, enabled_only=True):
    """Return employees posted at a branch to auto-fill the participants table."""
    if not branch:
        return []
    filters = {"sahayog_branch": branch}
    if enabled_only:
        filters["status"] = "Active"
    rows = frappe.db.get_all(
        "Employee", filters=filters, fields=["name", "employee_name"], order_by="employee_name asc"
    )
    return rows