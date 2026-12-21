import frappe
from frappe import _
from frappe.share import add_docshare
from frappe.utils import add_days, cint, flt, getdate, strip_html, today

# Workflow states (kept here so notifications stay easy to change).
PENDING_MANAGER = "Pending Reporting Manager"
PENDING_FNA = "Pending F&A Approval"
PENDING_COO = "Pending COO Approval"
APPROVED = "Approved"
REJECTED = "Rejected"


def before_insert(doc, method=None):
    # The workflow auto-created field is hidden; make sure a new request
    # always starts in the first state even if the client omitted it.
    if not doc.get("workflow_state"):
        doc.workflow_state = "Draft"


def validate(doc, method=None):
    sync_from_itinerary(doc)
    validate_dates(doc)
    validate_manager(doc)
    validate_advance(doc)
    validate_deviation(doc)
    validate_rejection_remarks(doc)
    show_policy_hints(doc)


def sync_from_itinerary(doc):
    legs = doc.get("itinerary") or []
    if not legs:
        if not (doc.from_city and doc.to_city and doc.departure_date and doc.mode_of_travel):
            frappe.throw(_("Please add at least one travel leg in Travel Itinerary."))
        return

    dep_dates = []
    end_dates = []
    modes = []
    total_cost = 0.0

    for idx, row in enumerate(legs, start=1):
        row.travel_from = (row.get("travel_from") or "").strip()
        row.travel_to = (row.get("travel_to") or "").strip()

        if not row.travel_from or not row.travel_to:
            frappe.throw(
                _("Row #{0}: Travel From and Travel To are required.").format(idx)
            )
        if not row.get("departure_date"):
            frappe.throw(_("Row #{0}: Departure Date is required.").format(idx))
        if not row.get("mode_of_travel"):
            frappe.throw(_("Row #{0}: Mode of Travel is required.").format(idx))

        dep = getdate(row.departure_date)
        dep_dates.append(dep)

        if row.get("arrival_date"):
            arr = getdate(row.arrival_date)
            if arr < dep:
                frappe.throw(
                    _("Row #{0}: Arrival Date cannot be before Departure Date.").format(idx)
                )
            end_dates.append(arr)
        else:
            end_dates.append(dep)

        if cint(row.get("lodging_required")) and row.get("check_in_date") and row.get("check_out_date"):
            if getdate(row.check_out_date) < getdate(row.check_in_date):
                frappe.throw(
                    _("Row #{0}: Check-out Date cannot be before Check-in Date.").format(idx)
                )

        modes.append(row.mode_of_travel)
        total_cost += flt(row.get("estimated_cost"))

    doc.from_city = legs[0].travel_from
    doc.to_city = legs[-1].travel_to
    doc.departure_date = str(min(dep_dates))
    doc.return_date = str(max(end_dates))
    doc.mode_of_travel = "Air" if "Air" in modes else modes[0]
    doc.estimated_travel_cost = total_cost


def on_update(doc, method=None):
    share_with_reporting_manager(doc)
    notify_state_change(doc)


def validate_dates(doc):
    if doc.departure_date and doc.return_date:
        if getdate(doc.return_date) < getdate(doc.departure_date):
            frappe.throw(_("Return Date cannot be before Departure Date."))


def validate_manager(doc):
    if not doc.reporting_manager:
        return

    if doc.reporting_manager == doc.employee:
        frappe.throw(_("Reporting Manager cannot be the same as the Employee."))

    manager_user = frappe.db.get_value("Employee", doc.reporting_manager, "user_id")
    if not manager_user:
        frappe.throw(
            _(
                "Reporting Manager {0} does not have a linked User. "
                "Please ask HR to link a User before submitting the request."
            ).format(frappe.bold(doc.reporting_manager))
        )


def validate_advance(doc):
    if not cint(doc.advance_required):
        return

    if flt(doc.advance_amount) <= 0:
        frappe.throw(_("Advance Amount is required when Advance Required is checked."))

    if not doc.advance_justification:
        frappe.throw(
            _("Advance Justification is required when Advance Required is checked.")
        )

    if doc.departure_date:
        earliest = add_working_days(today(), 2)
        if getdate(doc.departure_date) < earliest:
            frappe.msgprint(
                _(
                    "Travel advance should normally be applied at least "
                    "2 working days before departure (policy 3.9)."
                ),
                title=_("Advance Timing"),
                indicator="orange",
            )


def validate_deviation(doc):
    if cint(doc.deviation_requested) and not doc.deviation_reason:
        frappe.throw(
            _("Deviation Reason is required when Deviation Requested is checked.")
        )


def validate_rejection_remarks(doc):
    """A rejection must always carry a reason.

    The portal enforces this before calling the workflow, but Desk users and
    direct API calls can bypass the UI, so validate it here as well.
    """
    if doc.get("workflow_state") != REJECTED:
        return

    previous = doc.get_doc_before_save()
    if previous and previous.get("workflow_state") == REJECTED:
        return

    if not (doc.get("approver_remarks") or "").strip():
        frappe.throw(
            _("Please add a reason in Approver Remarks before rejecting this travel request.")
        )


def show_policy_hints(doc):
    has_air = doc.mode_of_travel == "Air" or any(
        row.get("mode_of_travel") == "Air" for row in (doc.get("itinerary") or [])
    )
    if has_air:
        frappe.msgprint(
            _(
                "Air travel must be Economy class on the lowest fare. "
                "Any exception is a policy deviation and needs COO approval."
            ),
            title=_("Travel Policy"),
            indicator="blue",
            alert=True,
        )


def add_working_days(start_date, days):
    """Add working days, skipping Saturdays and Sundays."""
    date = getdate(start_date)
    added = 0
    while added < days:
        date = add_days(date, 1)
        if date.weekday() < 5:
            added += 1
    return date


def share_with_reporting_manager(doc):
    """Give the selected reporting manager access to this request.

    Employee role is restricted to own documents, so a DocShare is the
    lightest way to let the manager open and approve the request without
    creating a separate manager role for every employee.
    """
    if not doc.reporting_manager:
        return

    manager_user = frappe.db.get_value("Employee", doc.reporting_manager, "user_id")
    if not manager_user or manager_user == doc.owner:
        return

    add_docshare(
        doc.doctype,
        doc.name,
        user=manager_user,
        read=1,
        write=1,
        share=1,
        submit=1,
        notify=0,
        flags={"ignore_share_permission": True},
    )


def notify_state_change(doc):
    previous = doc.get_doc_before_save()
    old_state = previous.get("workflow_state") if previous else None
    new_state = doc.get("workflow_state")

    if not new_state or new_state == old_state:
        return

    if new_state == PENDING_MANAGER:
        _notify_employee(
            doc.reporting_manager,
            _("Travel request {0} is waiting for your approval").format(doc.name),
            doc,
        )
    elif new_state == PENDING_COO:
        _notify_role(
            "Travel Policy Approver",
            _("Travel request {0} has a policy deviation and needs approval").format(
                doc.name
            ),
            doc,
        )
    elif new_state in (APPROVED, REJECTED):
        _notify_user(
            doc.owner,
            _("Travel request {0} has been {1}").format(doc.name, new_state.lower()),
            doc,
        )


def _notify_employee(employee, subject, doc):
    if not employee:
        return
    user = frappe.db.get_value("Employee", employee, "user_id")
    if user:
        _notify_user(user, subject, doc)


def _notify_role(role, subject, doc):
    for user in frappe.get_all(
        "Has Role", filters={"role": role, "parenttype": "User"}, pluck="parent"
    ):
        _notify_user(user, subject, doc)


def _notify_user(user, subject, doc):
    if not user or user in ("Administrator", "Guest"):
        return

    try:
        frappe.get_doc(
            {
                "doctype": "Notification Log",
                "subject": subject,
                "for_user": user,
                "document_type": doc.doctype,
                "document_name": doc.name,
            }
        ).insert(ignore_permissions=True)
    except Exception:
        frappe.log_error(frappe.get_traceback(), "Travel Request notification failed")

    email = frappe.db.get_value("Employee", {"user_id": user}, "company_email") or frappe.db.get_value(
        "User", user, "email"
    )
    if not email:
        return

    try:
        frappe.sendmail(
            recipients=[email],
            subject=subject,
            message=(
                f"<p>{subject}</p>"
                f"<p>Employee: <b>{doc.employee_name or doc.employee}</b></p>"
                f"<p>Route: {doc.from_city or ''} → {doc.to_city or ''}</p>"
                f"<p><a href=\"{frappe.utils.get_url()}/app/travel-request/{doc.name}\">"
                "Open Travel Request</a></p>"
            ),
            delayed=True,
        )
    except Exception:
        frappe.log_error(frappe.get_traceback(), "Travel Request email failed")


ITINERARY_FIELDS = [
    "name",
    "parent",
    "idx",
    "travel_from",
    "travel_to",
    "departure_date",
    "arrival_date",
    "mode_of_travel",
    "estimated_cost",
    "lodging_required",
    "preferred_area_for_lodging",
    "check_in_date",
    "check_out_date",
    "other_details",
]

ALLOWED_REQUEST_FIELDS = (
    "employee",
    "purpose_of_travel",
    "travel_type",
    "reporting_manager",
    "advance_required",
    "advance_amount",
    "advance_justification",
    "deviation_requested",
    "deviation_reason",
    "description",
    "from_city",
    "to_city",
    "departure_date",
    "return_date",
    "mode_of_travel",
    "estimated_travel_cost",
)

ALLOWED_ITINERARY_FIELDS = (
    "travel_from",
    "travel_to",
    "departure_date",
    "arrival_date",
    "mode_of_travel",
    "estimated_cost",
    "lodging_required",
    "preferred_area_for_lodging",
    "check_in_date",
    "check_out_date",
    "other_details",
)


def _normalize_leg_datetime(value):
    if not value:
        return None
    text = str(value).strip()
    if len(text) == 10:
        return f"{text} 00:00:00"
    return text


def _normalize_itinerary_rows(rows):
    normalized = []
    for row in rows or []:
        if not isinstance(row, dict):
            continue
        item = {key: row.get(key) for key in ALLOWED_ITINERARY_FIELDS if key in row}
        item["departure_date"] = _normalize_leg_datetime(item.get("departure_date"))
        item["arrival_date"] = _normalize_leg_datetime(item.get("arrival_date"))
        item["lodging_required"] = cint(item.get("lodging_required"))
        if not item["lodging_required"]:
            item["preferred_area_for_lodging"] = ""
            item["check_in_date"] = None
            item["check_out_date"] = None
        item["estimated_cost"] = flt(item.get("estimated_cost"))
        normalized.append(item)
    return normalized


@frappe.whitelist()
def get_travel_itineraries(names=None):
    if isinstance(names, str):
        names = frappe.parse_json(names)
    if not names or not isinstance(names, list):
        return {}

    permitted = frappe.get_list(
        "Travel Request",
        filters={"name": ["in", names]},
        pluck="name",
        limit_page_length=0,
    )
    if not permitted:
        return {}

    rows = frappe.get_all(
        "Travel Itinerary",
        filters={"parenttype": "Travel Request", "parent": ["in", permitted]},
        fields=ITINERARY_FIELDS,
        order_by="parent asc, idx asc",
        limit_page_length=0,
    )

    grouped = {}
    for row in rows:
        grouped.setdefault(row.parent, []).append(row)
    return grouped


@frappe.whitelist()
def get_my_actioned_travel_requests():
    """Names of Travel Requests the current user has actioned via workflow.

    The Team Request tab keeps requests visible to the approver who already
    approved/rejected them. ``frappe.client.get_list`` on Workflow Action
    cannot be used for this: its permission query conditions only return
    Open records for non-admin users, so Completed history would be empty.
    ``frappe.get_all`` bypasses those query conditions; this helper only
    returns request names completed by the session user.
    """
    rows = frappe.get_all(
        "Workflow Action",
        fields=["reference_name"],
        filters={
            "reference_doctype": "Travel Request",
            "status": "Completed",
            "completed_by": frappe.session.user,
        },
        limit_page_length=0,
    )
    return sorted({row.reference_name for row in rows if row.reference_name})


# Approval stages shown in the details history, in flow order. The Draft
# completion (employee submitting) is used only to infer decisions and is
# not displayed as an approval entry.
APPROVAL_STAGE_LABELS = {
    PENDING_MANAGER: "Reporting Manager",
    PENDING_FNA: "Accounts Manager",
    PENDING_COO: "COO (Travel Policy Approver)",
}

# Remark comments are saved by the frontend as "<action label>: <remark>".
APPROVAL_ACTION_LABELS = {
    "Approve",
    "Reject",
    "HR Approve",
    "HR Reject",
    "Approve with Deviation",
    "HR Approve with Deviation",
    "Approve Deviation",
    "Reject Deviation",
}


@frappe.whitelist()
def get_travel_approval_history(name):
    """Stage-wise approval history for one Travel Request.

    Returns completed approval stages (Reporting Manager, Accounts Manager,
    COO) with who actioned, when, the decision and their remark. Decision
    comes from the remark comment's action label when present, otherwise
    from the stage progression (a later stage / Approved means the previous
    stage approved; returning to the same stage or Rejected means it
    rejected). Remarks only exist when the approver entered one, because
    the frontend stores them as timeline comments; the single
    ``approver_remarks`` field is overwritten by each approver and cannot
    attribute remarks per stage.
    """
    if not name:
        frappe.throw(_("Travel Request name is required."))
    doc = frappe.get_doc("Travel Request", name)
    doc.check_permission("read")

    actions = frappe.get_all(
        "Workflow Action",
        fields=["workflow_state", "completed_by", "completed_by_role", "modified"],
        filters={
            "reference_doctype": "Travel Request",
            "reference_name": name,
            "status": "Completed",
        },
        order_by="modified asc",
        limit_page_length=0,
    )
    stages = [a for a in actions if a.workflow_state in APPROVAL_STAGE_LABELS]
    if not stages:
        return []

    comments = frappe.get_all(
        "Comment",
        fields=["content", "comment_by", "creation"],
        filters={"reference_doctype": "Travel Request", "reference_name": name},
        order_by="creation asc",
        limit_page_length=0,
    )

    user_names = {
        row.name: row.full_name or row.name
        for row in frappe.get_all(
            "User",
            fields=["name", "full_name"],
            filters={"name": ["in", sorted({a.completed_by for a in stages if a.completed_by})]},
            limit_page_length=0,
        )
    }

    stage_order = {state: index for index, state in enumerate(APPROVAL_STAGE_LABELS)}
    used_comments = set()
    history = []

    for index, action in enumerate(stages):
        remark = None
        decision = None
        # Remarks are added as timeline comments by the same approver around
        # their action, so match the earliest unused comment from that user
        # in this stage's round (after the previous stage completed).
        lower_bound = stages[index - 1].modified if index > 0 else None
        for comment_index, comment in enumerate(comments):
            if comment_index in used_comments:
                continue
            if not comment.comment_by or comment.comment_by != action.completed_by:
                continue
            if lower_bound and comment.creation and comment.creation < lower_bound:
                continue
            text = strip_html(comment.content or "").strip()
            label, separator, body = text.partition(": ")
            if separator and label in APPROVAL_ACTION_LABELS:
                used_comments.add(comment_index)
                remark = body.strip() or None
                decision = "Rejected" if "Reject" in label else "Approved"
                break

        if decision is None:
            if index + 1 < len(stages):
                next_stage = stages[index + 1].workflow_state
                decision = (
                    "Approved"
                    if stage_order[next_stage] > stage_order[action.workflow_state]
                    else "Rejected"
                )
            else:
                decision = "Rejected" if doc.workflow_state == REJECTED else "Approved"

        history.append(
            {
                "stage_label": APPROVAL_STAGE_LABELS[action.workflow_state],
                "decision": decision,
                "by": user_names.get(action.completed_by) or action.completed_by,
                "by_role": action.completed_by_role,
                "remark": remark,
                "at": str(action.modified) if action.modified else None,
            }
        )

    # Fallback for the latest stage: Desk-side approvals may only set the
    # single approver_remarks field without leaving a timeline comment.
    field_remark = strip_html(doc.get("approver_remarks") or "").strip()
    if (
        history
        and not history[-1]["remark"]
        and field_remark
        and all(entry["remark"] != field_remark for entry in history)
    ):
        history[-1]["remark"] = field_remark

    return history


@frappe.whitelist()
def has_team_request_access():
    """Whether the Team Request tab is useful for the current user.

    True for approvers who can have requests pending with them: Accounts
    Manager (F&A stage), Travel Policy Approver (COO stage), HR Manager
    (manager-stage fallback), or anyone who is the reporting manager of at
    least one employee. Everyone else only sees My Request.
    """
    user = frappe.session.user
    if not user or user == "Guest":
        return False
    if {"Accounts Manager", "Travel Policy Approver", "HR Manager"} & set(
        frappe.get_roles(user)
    ):
        return True
    employee = frappe.db.get_value("Employee", {"user_id": user}, "name")
    return bool(
        employee and frappe.db.exists("Employee", {"reports_to": employee})
    )


@frappe.whitelist()
def get_travel_request_detail(name):
    if not name:
        frappe.throw(_("Travel Request name is required."))
    doc = frappe.get_doc("Travel Request", name)
    doc.check_permission("read")
    return doc.as_dict()


@frappe.whitelist()
def save_travel_request(values, name=None):
    if isinstance(values, str):
        values = frappe.parse_json(values)
    if not isinstance(values, dict):
        frappe.throw(_("Invalid payload."))

    payload = {key: values.get(key) for key in ALLOWED_REQUEST_FIELDS if key in values}
    legs = _normalize_itinerary_rows(values.get("itinerary"))

    if name:
        doc = frappe.get_doc("Travel Request", name)
        doc.check_permission("write")
        if doc.get("workflow_state") and doc.get("workflow_state") != "Draft":
            frappe.throw(_("Only draft requests can be edited."))
        doc.update(payload)
        if "itinerary" in values:
            doc.set("itinerary", legs)
        doc.save()
    else:
        doc = frappe.get_doc(
            {
                "doctype": "Travel Request",
                **payload,
                "itinerary": legs,
            }
        )
        doc.insert()

    return doc.as_dict()
