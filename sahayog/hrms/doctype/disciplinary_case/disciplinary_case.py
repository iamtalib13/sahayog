# Copyright (c) 2025
# For license information, please see license.txt

import re
import frappe
from frappe.model.document import Document
from frappe.core.doctype.communication.email import make
from frappe.utils import formatdate, validate_email_address

class DisciplinaryCase(Document):

    
    def on_submit(self):
        """
        Auto-send SCN email on submit.
        [DISABLED TEMPORARILY]
        """
        return
        try:
            # Fetch employee
            emp = frappe.get_doc("Employee", self.employee_id)

            # If employee email missing → do not block submit
            if not emp.company_email:
                frappe.msgprint(
                    "Case submitted successfully, but email was not sent because employee email is missing.",
                    indicator="orange"
                )
                return

            # Send SCN email
            send_scn_email(docname=self.name)

            frappe.msgprint(
                "Case submitted successfully and SCN email sent to employee.",
                indicator="green"
            )

        except Exception:
            # Never block submit
            frappe.log_error(
                frappe.get_traceback(),
                "Auto SCN Email Failed on Submit"
            )

    def before_insert(self):
        user = frappe.session.user

        # If user is Administrator
        if user == "Administrator":
            self.hr_employee_id = "Administrator"
            self.hr_name = "Administrator"
            return

        hr_employee_data = frappe.db.get_value(
            "Employee",
            {"user_id": user},
            ["name", "employee_name"]
        )
        if hr_employee_data:
            self.hr_employee_id, self.hr_name = hr_employee_data
        else:
            frappe.throw("Please set User ID in Employee record.")

    def after_insert(self):
        # Set case_id = name after record is created
        self.db_set("case_id", self.name, update_modified=False)

    def validate(self):
        if self.employee_id:
            cxo = frappe.db.get_value("Employee", self.employee_id, "cxo_level")
            if cxo:
                frappe.throw("CXO / Higher Management employees cannot be added in Disciplinary Case")

        self.update_employee_emails_in_master()

    def on_update_after_submit(self):
        self.update_employee_emails_in_master()

    def update_employee_emails_in_master(self):
        sync_employee_emails_to_master(self)


STRICT_EMAIL_RE = re.compile(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$")


def _is_strict_valid_email(val):
    val = (val or "").strip()
    if not val or ".." in val or not STRICT_EMAIL_RE.fullmatch(val):
        return False
    parsed = validate_email_address(val, throw=False)
    return bool(parsed and parsed.lower() == val.lower())


def validate_case_emails(doc):
    """Normalize and strictly validate employee_email and personal_email fields."""
    for fieldname in ("employee_email", "personal_email"):
        val = (doc.get(fieldname) or "").strip()
        if val:
            parsed = validate_email_address(val, throw=True)
            if not STRICT_EMAIL_RE.fullmatch(val) or ".." in val or parsed.lower() != val.lower():
                frappe.throw(
                    frappe._("Invalid email format in {0}: {1}. Expected format like user123@email.com").format(
                        fieldname.replace("_", " ").title(), val
                    )
                )
            doc.set(fieldname, val)
        elif doc.get(fieldname):
            doc.set(fieldname, "")


STAGE_EMAIL_DOCTYPES = (
    "Suspension Process",
    "Response to SCN",
    "Domestic Enquiry",
    "Enquiry Reminder",
    "Ex Parte Enquiry",
    "Reminder Of Unauthorized Absence",
    "Case Closure",
)


def propagate_case_emails_to_stages(doc, emp_email, personal_email):
    """Propagate valid case emails to linked stages when blank, invalid/dirty, or changed on main case."""
    case_id = doc.get("case_id") or doc.get("name")
    if not case_id or (hasattr(doc, "is_new") and doc.is_new()) or (not emp_email and not personal_email):
        return

    emp_changed = bool(hasattr(doc, "has_value_changed") and doc.has_value_changed("employee_email"))
    personal_changed = bool(hasattr(doc, "has_value_changed") and doc.has_value_changed("personal_email"))

    for dt in STAGE_EMAIL_DOCTYPES:
        rows = frappe.get_all(
            dt,
            filters={"case_id": case_id, "docstatus": ["!=", 2]},
            fields=["name", "employee_email", "personal_email"],
        )
        for row in rows:
            updates = {}
            for fieldname, new_val, changed in (
                ("employee_email", emp_email, emp_changed),
                ("personal_email", personal_email, personal_changed),
            ):
                if not new_val:
                    continue
                existing = (row.get(fieldname) or "").strip()
                if existing != new_val and (
                    not existing or not _is_strict_valid_email(existing) or changed
                ):
                    updates[fieldname] = new_val
            if updates:
                frappe.db.set_value(dt, row.name, updates, update_modified=False)


def sync_employee_emails_to_master(doc):
    """Validate case emails and save missing or invalid emails to Employee master and linked stages."""
    validate_case_emails(doc)

    emp_email = (doc.get("employee_email") or "").strip()
    personal_email = (doc.get("personal_email") or "").strip()
    if not emp_email and not personal_email:
        return

    propagate_case_emails_to_stages(doc, emp_email, personal_email)

    employee_id = doc.get("employee_id")
    if not employee_id:
        return

    emp = frappe.get_doc("Employee", employee_id)
    updates = {}

    if emp_email and (not emp.company_email or not _is_strict_valid_email(emp.company_email)):
        emp.company_email = emp_email
        updates["company_email"] = emp_email

    if personal_email and (not emp.personal_email or not _is_strict_valid_email(emp.personal_email)):
        emp.personal_email = personal_email
        updates["personal_email"] = personal_email

    if not updates:
        return

    try:
        emp.save(ignore_permissions=True)
    except Exception:
        # Fallback if unrelated Employee master validations fail
        frappe.db.set_value("Employee", employee_id, updates, update_modified=False)

    frappe.msgprint("Employee email addresses updated in Employee master.")


def get_case_emails(employee=None, case_id=None):
    """Resolve employee_email and personal_email from main case, Employee master, or fallback cases."""
    result = {"employee_email": None, "personal_email": None}

    if case_id:
        for dt in ("Unauthorized Absence", "Disciplinary Case"):
            row = frappe.db.get_value(
                dt,
                {"name": case_id},
                ["employee_id", "employee_email", "personal_email"],
                as_dict=True,
            )
            if row:
                if not employee and row.get("employee_id"):
                    employee = row.get("employee_id")
                if not result["employee_email"] and row.get("employee_email"):
                    result["employee_email"] = row.get("employee_email").strip()
                if not result["personal_email"] and row.get("personal_email"):
                    result["personal_email"] = row.get("personal_email").strip()

    if employee:
        emp_row = frappe.db.get_value(
            "Employee",
            employee,
            ["company_email", "personal_email"],
            as_dict=True,
        )
        if emp_row:
            if not result["employee_email"] and emp_row.get("company_email"):
                result["employee_email"] = emp_row.get("company_email").strip()
            if not result["personal_email"] and emp_row.get("personal_email"):
                result["personal_email"] = emp_row.get("personal_email").strip()

    if employee and (not result["employee_email"] or not result["personal_email"]):
        for dt in ("Disciplinary Case", "Unauthorized Absence"):
            if not result["employee_email"]:
                val = frappe.db.get_value(
                    dt,
                    {"employee_id": employee, "employee_email": ["not in", ["", None]]},
                    "employee_email",
                    order_by="modified desc",
                )
                if val:
                    result["employee_email"] = val.strip()
            if not result["personal_email"]:
                val = frappe.db.get_value(
                    dt,
                    {"employee_id": employee, "personal_email": ["not in", ["", None]]},
                    "personal_email",
                    order_by="modified desc",
                )
                if val:
                    result["personal_email"] = val.strip()

    return result


def populate_stage_emails(doc):
    """Auto-fill employee_email and personal_email on subsequent stages without overwriting."""
    emails = get_case_emails(doc.get("employee_id"), doc.get("case_id"))
    if not doc.get("employee_email") and emails.get("employee_email"):
        doc.employee_email = emails["employee_email"]
    if not doc.get("personal_email") and emails.get("personal_email"):
        doc.personal_email = emails["personal_email"]
    validate_case_emails(doc)

@frappe.whitelist()
def get_case_stages(case_id):
    if case_id and case_id.startswith("UA"):
        all_stages = [
            "Unauthorized Absence",
            "Reminder Of Unauthorized Absence",
            "Ex Parte Enquiry",
            "Case Closure",
        ]
    else:
        all_stages = [
            "Disciplinary Case",
            "Suspension Process",
            "Response to SCN",
            "Domestic Enquiry",
            "Enquiry Reminder",
            "Ex Parte Enquiry",
            "Case Closure",
        ]

    timeline = []

    for stage in all_stages:
        # 1️⃣ fetch non-cancelled docs first
        docs = frappe.get_all(
            stage,
            filters={"case_id": case_id, "docstatus": ["!=", 2]},
            fields=["name", "docstatus", "modified"],
            order_by="modified desc"
        )

        if docs:
            # pick the latest active doc
            docinfo = docs[0]
            docstatus = docinfo.docstatus or 0

            if docstatus == 1:
                status = "submitted"  # 🟢
            else:
                status = "saved"      # 🟠
            
            # Fetch additional metadata for branching logic
            fields_to_fetch = ["status_of_response", "response_of_ua", "suspension_required", "response_of_reminder", "enquiry_status"]
            
            # Only query fields that exist on the specific doctype to avoid SQL errors
            meta = frappe.get_meta(stage)
            valid_fields = [f for f in fields_to_fetch if meta.has_field(f)]
            extra_meta = frappe.db.get_value(stage, docinfo.name, valid_fields, as_dict=True) or {}

            timeline.append({
                "stage": stage,
                "doctype": stage,
                "status": status,
                "modified": docinfo.modified,
                "meta": extra_meta
            })
        else:
            # fallback: only cancelled exists
            cancelled_doc = frappe.get_all(
                stage,
                filters={"case_id": case_id, "docstatus": 2},
                fields=["name", "modified"],
                order_by="modified desc",
                limit=1
            )
            if cancelled_doc:
                timeline.append({
                    "stage": stage,
                    "doctype": stage,
                    "status": "cancelled",  # grey
                    "modified": cancelled_doc[0].modified
                })
            else:
                # no doc at all
                timeline.append({
                    "stage": stage,
                    "doctype": stage,
                    "status": "current",    # ⚪
                    "modified": None
                })

    return {"timeline": timeline}


@frappe.whitelist()
def get_case_stage_counts(case_id):
    """
    Return count + record names for each DAMS doctype linked to a case_id.
    Used for timeline hover tooltip.
    """

    if not case_id:
        return {}

    if case_id and case_id.startswith("UA"):
        dams_doctypes = [
            "Unauthorized Absence",
            "Reminder Of Unauthorized Absence",
            "Ex Parte Enquiry",
            "Case Closure",
        ]
    else:
        dams_doctypes = [
            "Disciplinary Case",
            "Suspension Process",
            "Response to SCN",
            "Domestic Enquiry",
            "Enquiry Reminder",
            "Ex Parte Enquiry",
            "Case Closure",
        ]

    result = {}

    for dt in dams_doctypes:
        records = frappe.db.sql(
            f"""SELECT name FROM `tab{dt}` WHERE case_id = %s ORDER BY creation ASC""",
            case_id,
            as_dict=1
        )

        result[dt] = {
            "count": len(records),
            "names": [r.name for r in records]
        }

    return result


# check if employee has company or personal email
@frappe.whitelist()
def check_employee_email(employee=None, case_id=None):
    return get_employee_email(employee, case_id=case_id)


def get_employee_email(employee=None, case_id=None):
    """Resolve an employee's primary email from active case or Employee master."""
    emails = get_case_emails(employee, case_id=case_id)
    return emails.get("employee_email") or emails.get("personal_email")


@frappe.whitelist()
def search_employee_emails(query=""):
    """Search Employee and Sahayog Branch emails by name, code/SOL ID, or email."""
    q = (query or "").strip()
    if not q:
        return []

    like = f"%{q}%"
    employees = frappe.db.sql(
        """
        SELECT name, employee_name, company_email, personal_email
        FROM `tabEmployee`
        WHERE (
            name LIKE %(like)s
            OR employee_name LIKE %(like)s
            OR company_email LIKE %(like)s
            OR personal_email LIKE %(like)s
        )
        AND (
            COALESCE(company_email, '') != ''
            OR COALESCE(personal_email, '') != ''
        )
        ORDER BY (status = 'Active') DESC, employee_name ASC
        LIMIT 10
        """,
        {"like": like},
        as_dict=True,
    )

    branches = frappe.db.sql(
        """
        SELECT name, sol_id, branch, email
        FROM `tabSahayog Branch`
        WHERE (
            name LIKE %(like)s
            OR sol_id LIKE %(like)s
            OR branch LIKE %(like)s
            OR branch_code LIKE %(like)s
            OR email LIKE %(like)s
        )
        AND COALESCE(email, '') != ''
        ORDER BY branch ASC
        LIMIT 10
        """,
        {"like": like},
        as_dict=True,
    )

    results = []
    seen = set()
    for emp in employees:
        for field, label in (("company_email", "Company"), ("personal_email", "Personal")):
            email = (emp.get(field) or "").strip()
            if not email or "@" not in email:
                continue
            key = (emp.name, email.lower())
            if key in seen:
                continue
            seen.add(key)
            results.append({
                "employee_id": emp.name,
                "employee_name": emp.employee_name or emp.name,
                "email": email,
                "email_type": label,
            })

    for b in branches:
        email = (b.get("email") or "").strip()
        if not email or "@" not in email:
            continue
        branch_code = b.get("sol_id") or b.name
        key = (f"branch:{branch_code}", email.lower())
        if key in seen:
            continue
        seen.add(key)
        results.append({
            "employee_id": branch_code,
            "employee_name": b.get("branch") or b.name,
            "email": email,
            "email_type": "Branch",
        })

    return results[:15]

# save email and send SCN email
@frappe.whitelist()
def save_and_send_email(employee, email, docname):
    """
    Save manually entered employee email, then send SCN email immediately.
    """
    # Save email into Employee Doctype
    emp = frappe.get_doc("Employee", employee)
    emp.company_email = email
    emp.save(ignore_permissions=True)

    # Send SCN email directly
    send_scn_email(docname)

    return "OK"

# send SCN email with attachment
# send SCN email function ko optimize kiya gaya hai
# @frappe.whitelist()
# def send_scn_email(docname):
#     doc = frappe.get_doc("Disciplinary Case", docname)
#     recipient = frappe.db.get_value("Employee", doc.employee_id, "company_email")

#     if not recipient:
#         frappe.throw("Employee email missing.")

#     # Render Template
#     template = frappe.get_doc("Email Template", "Disciplinary - SCN")
#     doc_dict = doc.as_dict()
#     # Date formatting logic here...

#     # Production Fix: Attachments as a list of dict for Queue compatibility
#     frappe.sendmail(
#         recipients=[recipient],
#         subject=frappe.render_template(template.subject, doc_dict),
#         message=frappe.render_template(template.response_html, doc_dict),
#         reference_doctype="Disciplinary Case",
#         reference_name=docname,
#         attachments=[{
#             "print_format": "Disciplinary Case Notice",
#             "doctype": "Disciplinary Case",
#             "name": docname,
#             "file_name": f"{docname}.pdf"
#         }],
#         now=False 
#     )
#     return "Queued"

@frappe.whitelist()
def send_custom_email(docname, recipients, cc, subject, message):
    if not recipients:
        frappe.throw("Recipients are mandatory.")

    # Convert recipients and cc strings/lists to lists if they are strings
    if isinstance(recipients, str):
        recipients = [r.strip() for r in recipients.split(",") if r.strip()]
    if isinstance(cc, str):
        cc = [c.strip() for c in cc.split(",") if c.strip()]

    frappe.sendmail(
        recipients=recipients,
        sender="dcm@sahayogmultistate.com",
        cc=cc,
        subject=subject,
        content=message,
        reference_doctype="Disciplinary Case",
        reference_name=docname,
        attachments=[{
            "print_format": "Disciplinary Case Notice",
            "doctype": "Disciplinary Case",
            "name": docname,
            "file_name": f"{docname}.pdf"
        }],
        now=True
    )
    return "OK"

@frappe.whitelist()
def send_scn_email(docname):
        """Send welcome notification for first time membership"""
        try:
            notification = frappe.get_doc("Notification", "Show Cause Notice")
            doc = frappe.get_doc("Disciplinary Case", docname)
            notification.send(doc=doc)
            frappe.logger().info(f"Show Cause Notice notification sent to employee: {doc.employee_id}")
        except frappe.DoesNotExistError:
            frappe.log_error("Notification 'Show Cause Notice' not found")
        except Exception as e:
            frappe.log_error(f"Failed to send show cause notice notification: {str(e)}")


# save employee email only
@frappe.whitelist()
def save_employee_email(employee, email):
    emp = frappe.get_doc("Employee", employee)
    emp.company_email = email
    emp.db_update()
    return "OK"
