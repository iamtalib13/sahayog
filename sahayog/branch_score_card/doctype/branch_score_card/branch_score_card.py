import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import cint, flt, getdate, get_time
from datetime import time


class BranchScoreCard(Document):

    def validate(self):
        self.set_title()
        self.validate_one_record_per_branch_per_month()
        self.generate_score()

    # ---------------------------------------------------------
    # BRANCH NAME
    # ---------------------------------------------------------

    def set_title(self):
        if self.branch:
            self.branch_name = self.get_branch_name_safely()

    def get_branch_name_safely(self):
        if not self.branch:
            return ""

        try:
            branch_name = frappe.db.get_value(
                "Sahayog Branch", self.branch, "branch"
            )
            return branch_name or self.branch
        except Exception:
            return self.branch

    # ---------------------------------------------------------
    # DUPLICATE VALIDATION
    # ---------------------------------------------------------

    def validate_one_record_per_branch_per_month(self):
        if not self.branch or not self.month or not self.year:
            return

        filters = {
            "branch": self.branch,
            "month": self.month,
            "year": str(self.year).strip(),
        }

        if not self.is_new():
            filters["name"] = ["!=", self.name]

        if frappe.db.exists("Branch Score Card", filters):
            frappe.throw(
                _(
                    "Branch Score Card already exists for "
                    "Branch <b>{0}</b> - <b>{1} {2}</b>"
                ).format(
                    self.branch,
                    self.month,
                    self.year,
                ),
                title=_("Duplicate Record"),
            )

    # ---------------------------------------------------------
    # MAIN SCORE GENERATION
    # ---------------------------------------------------------

    def generate_score(self):

        # 1. CLEAR OLD CHILD TABLE DATA
        self.set("table_cxyy", [])

        # 2. SET ACTUAL BRANCH NAME
        self.branch_name = self.get_branch_name_safely()

        # 3. GET SCORE CARD SETTINGS
        settings = frappe.get_single("Branch Score Card Settings")

        # 4. GET SOL ID
        sol_id = self.branch
        meta_sb = frappe.get_meta("Sahayog Branch")

        if meta_sb.has_field("sol_id"):
            sol_id = (
                frappe.db.get_value("Sahayog Branch", self.branch, "sol_id")
                or self.branch
            )

        # 5. MONTH NUMBER
        clean_month = (
            str(self.month).strip().capitalize() if self.month else ""
        )

        month_no = {
            "January": "01",
            "February": "02",
            "March": "03",
            "April": "04",
            "May": "05",
            "June": "06",
            "July": "07",
            "August": "08",
            "September": "09",
            "October": "10",
            "November": "11",
            "December": "12",
        }.get(clean_month)

        year_str = str(self.year).strip()
        year_val = cint(year_str.split("-")[0]) if "-" in year_str else cint(year_str)

        # -----------------------------------------------------
        # 6. READ CRL DATA (Updated with Day-wise Cutoff Logic)
        # -----------------------------------------------------
        
        crl_doc = None
        crl_count = 0
        opening_delay_count = 0
        closing_delay_count = 0

        if month_no and year_val and sol_id:
            crl_doc_name = f"{sol_id}-{self.month}-{year_val}"

            if not frappe.db.exists(
                "CRL Monitoring and Branch Opening and Closing", crl_doc_name
            ):
                crl_doc_name = f"{sol_id}-{month_no}-{year_val}"

            if frappe.db.exists(
                "CRL Monitoring and Branch Opening and Closing", crl_doc_name
            ):
                crl_doc = frappe.get_doc(
                    "CRL Monitoring and Branch Opening and Closing",
                    crl_doc_name,
                )
                
                # Directly read pre-calculated actual values from CRL DocType if available
                if getattr(crl_doc, "crl_monitoring_actual_value", None) is not None:
                    crl_count = cint(crl_doc.crl_monitoring_actual_value)
                    opening_delay_count = cint(crl_doc.branch_opening_actual_value)
                    closing_delay_count = cint(crl_doc.branch_closing_actual_value)
                else:
                    # Fallback loop with accurate time & weekday logic
                    crl_rows = getattr(crl_doc, "table_nzzy", []) or []

                    for d in crl_rows:
                        if not d.date or d.sync_status == "No Record in Finacle":
                            continue

                        date_value = getdate(d.date)
                        weekday = date_value.weekday()

                        # Skip Sunday
                        if weekday == 6:
                            continue

                        # 1. CRL Count
                        if (
                            d.cash_above_crl is not None
                            and str(d.cash_above_crl).strip() != ""
                            and flt(d.cash_above_crl) > 0
                        ):
                            crl_count += 1

                        # 2. Opening Delay (> 10:00:00 AM)
                        if d.branch_opening_time:
                            o_time = self.convert_to_time(d.branch_opening_time) if hasattr(self, "convert_to_time") else get_time(d.branch_opening_time)
                            if o_time and o_time > time(10, 0, 0):
                                opening_delay_count += 1

                        # 3. Closing Delay (Sat > 16:30:00, Mon-Fri > 18:00:00)
                        if d.branch_closing_time:
                            c_time = self.convert_to_time(d.branch_closing_time) if hasattr(self, "convert_to_time") else get_time(d.branch_closing_time)
                            if c_time:
                                # Saturday (Weekday 5): > 4:30 PM
                                if weekday == 5 and c_time > time(16, 30, 0):
                                    closing_delay_count += 1
                                # Mon-Fri (Weekday 0-4): > 6:00 PM
                                elif weekday < 5 and c_time > time(18, 0, 0):
                                    closing_delay_count += 1

        # -----------------------------------------------------
        # 7. READ ACCOUNT OPENING DATA (Defaults to 0.0 / 0 if missing)
        # -----------------------------------------------------
        account_opening_doc = None
        ftnr_pct_value = 0.0
        zero_ip_count_value = 0

        if clean_month and year_val and sol_id:
            acc_doc_name = f"{sol_id}-{clean_month}-{year_val}"

            if frappe.db.exists("Account Opening Operations", acc_doc_name):
                account_opening_doc = frappe.get_doc(
                    "Account Opening Operations", acc_doc_name
                )

                raw_ftnr = getattr(
                    account_opening_doc, "ftnr_percentage", None
                )
                if (
                    raw_ftnr is not None
                    and str(raw_ftnr).strip() != ""
                    and str(raw_ftnr).strip().lower() != "none"
                ):
                    ftnr_pct_value = flt(raw_ftnr, 2)

                raw_zero_ip = getattr(
                    account_opening_doc, "zero_ip_funding_count", None
                )
                if (
                    raw_zero_ip is not None
                    and str(raw_zero_ip).strip() != ""
                    and str(raw_zero_ip).strip().lower() != "none"
                ):
                    zero_ip_count_value = cint(raw_zero_ip)

            
        # -----------------------------------------------------
        # 7.5. READ MISCELLANEOUS DATA
        # -----------------------------------------------------
        account_opening_error_count = 0
        reconciliation_discrepancy_count = 0

        if clean_month and year_val and sol_id:
            misc_doc_name = f"{sol_id}-{clean_month}-{year_val}"

            if frappe.db.exists("Miscellaneous", misc_doc_name):
                misc_doc = frappe.get_doc("Miscellaneous", misc_doc_name)
                account_opening_error_count = cint(getattr(misc_doc, "account_opening_error_count", 0))
                reconciliation_discrepancy_count = cint(getattr(misc_doc, "reconciliation_discrepancy_count", 0))
            else:
                misc_data = frappe.get_all(
                    "Miscellaneous",
                    filters={"sol_id": sol_id, "month": clean_month, "year": year_val},
                    fields=["account_opening_error_count", "reconciliation_discrepancy_count"],
                    limit=1
                )
                if misc_data:
                    account_opening_error_count = cint(misc_data[0].account_opening_error_count)
                    reconciliation_discrepancy_count = cint(misc_data[0].reconciliation_discrepancy_count)
                    
        # -----------------------------------------------------
        # 7.6. READ AUDIT AND COMPLIANCE DATA
        # -----------------------------------------------------
        iad_audit_risk = None
        iad_closure_days = None
        com_visit_rating = None
        com_visit_score_obtain = None
        com_visit_closure_days = None

        if clean_month and sol_id:
            audit_doc_name = None
            if year_val:
                audit_doc_name = frappe.db.get_value(
                    "Audit and Compliance", {"sol_id": sol_id, "year": year_val}, "name"
                )
            if not audit_doc_name:
                audit_doc_name = frappe.db.get_value("Audit and Compliance", {"sol_id": sol_id}, "name")
            
            if audit_doc_name:
                audit_doc = frappe.get_doc("Audit and Compliance", audit_doc_name)
                
                # 1. Audit Score Table
                for row in getattr(audit_doc, "audit_score_table", []) or []:
                    if str(row.month).strip().capitalize() == clean_month:
                        iad_audit_risk = row.risk_level
                        break

                # 2. Audit Closure Table
                for row in getattr(audit_doc, "audit_closure_table", []) or []:
                    if str(row.month).strip().capitalize() == clean_month:
                        iad_closure_days = str(row.delay_in_closure).strip() if row.delay_in_closure is not None else None
                        break

                # 3. COM Visit Table
                for row in getattr(audit_doc, "com_visit", []) or []:
                    if str(row.month).strip().capitalize() == clean_month:
                        com_visit_rating = row.performance_rating
                        raw_score = row.get("score_obtain")
                        if raw_score is not None and str(raw_score).strip() != "":
                            com_visit_score_obtain = raw_score
                        break

                # 4. COM Visit Compliance Table
                for row in getattr(audit_doc, "com_visit_compliance", []) or []:
                    if str(row.month).strip().capitalize() == clean_month:
                        com_visit_closure_days = str(row.turnaround_time_days).strip() if row.turnaround_time_days is not None else None
                        break
                    
                    
        # -----------------------------------------------------
        # 7.7. READ BRANCH SCORE CARD DEDUCTIONS (KYC Deviations)
        # -----------------------------------------------------
        kyc_deviation_days = 0

        if clean_month and year_val and sol_id:
            deduction_doc_name = frappe.db.get_value(
                "Branch Score Card Deductions",
                {"sol_id": sol_id, "year": year_val},
                "name"
            )
            if deduction_doc_name:
                deduction_doc = frappe.get_doc("Branch Score Card Deductions", deduction_doc_name)
                for row in getattr(deduction_doc, "kyc_deviation", []) or []:
                    if str(row.month).strip().capitalize() == clean_month:
                        kyc_deviation_days = flt(row.deviation_days)
                        break
                    
                    
        #-----------------------------------------------------
        # READ UNFROZEN SECURITY DEPOSIT ACCOUNT OPENING DATA
        # -----------------------------------------------------
        unfrozen_deduction_val = 0

        if clean_month and year_val and sol_id:
            unfrozen_records = frappe.get_all(
                "Unfrozen Security Deposit Account Opening",
                filters={"sol_id": sol_id, "month": clean_month},
                fields=["date"]
            )
            for row in unfrozen_records:
                if row.date:
                    record_year = getdate(row.date).year
                    if cint(record_year) == cint(year_val):
                        unfrozen_deduction_val = -2
                        break
                    

        # -----------------------------------------------------
        # 8. UNIVERSAL DYNAMIC SCORING (Evaluates 0 Values directly)
        # -----------------------------------------------------

        for row in settings.get("score_card_settings", []):

            row_weightage = flt(row.weightage)
            score_obtained = 0
            data_source = row.data_source or ""

            if row.scoring_methodology:
                jinja_context = {
                    "doc": self,
                    "row": row,
                    "weight": row_weightage,
                    "weightage": row_weightage,
                    "crl_count": crl_count,
                    "opening_delay_count": opening_delay_count,
                    "closing_delay_count": closing_delay_count,
                    "ftnr_pct": ftnr_pct_value,
                    "ftnr_percentage": ftnr_pct_value,
                    "zero_ip": zero_ip_count_value,
                    "zero_ip_count": zero_ip_count_value,
                    "zero_ip_funding_count": zero_ip_count_value,
                    "account_opening_error_count": account_opening_error_count,
                    "reconciliation_discrepancy_count": reconciliation_discrepancy_count,
                    "iad_audit_risk": iad_audit_risk,
                    "iad_closure_days": iad_closure_days,
                    "com_visit_rating": com_visit_rating,
                    "com_visit_score_obtain": com_visit_score_obtain,
                    "com_visit_closure_days": com_visit_closure_days,
                    "kyc_deviation_days": kyc_deviation_days,
                    "deviation_days": kyc_deviation_days,
                    "unfrozen_deduction": unfrozen_deduction_val,
                }
                try:
                    rendered = frappe.render_template(
                        row.scoring_methodology, jinja_context
                    )
                    rendered_str = rendered.strip() if rendered else ""

                    if rendered_str != "":
                        score_obtained = cint(flt(rendered_str))

                        # Cap score dynamically to row_weightage
                        if row_weightage > 0 and score_obtained > row_weightage:
                            score_obtained = cint(row_weightage)
                except Exception as e:
                    frappe.log_error(
                        title=f"Rule Execution Error: {row.parameter}",
                        message=str(e),
                    )
                    score_obtained = 0

            # Always populate row into child table
            if row.function and row.parameter:
                self.append(
                    "table_cxyy",
                    {
                        "function": row.function,
                        "parameter": row.parameter,
                        "weightage": row.weightage,
                        "data_source": data_source,
                        "scoring_rule": row.scoring_rule,
                        "scoring_methodology": row.scoring_methodology,
                        "score_obtain": score_obtained,
                    },
                )


# -------------------------------------------------------------
# AUTO-GET OR CREATE & UPDATE LOGIC
# -------------------------------------------------------------


def get_or_create_score_card(branch, month, year):
    clean_year = str(year).strip() if year else ""
    clean_month = str(month).strip().capitalize() if month else ""

    expected_name = f"{branch}-{clean_month}-{clean_year}"

    if frappe.db.exists("Branch Score Card", expected_name):
        doc = frappe.get_doc("Branch Score Card", expected_name)
    else:
        existing_name = frappe.db.get_value(
            "Branch Score Card",
            {"branch": branch, "month": clean_month, "year": clean_year},
            "name",
        )
        if existing_name:
            doc = frappe.get_doc("Branch Score Card", existing_name)
        else:
            doc = frappe.new_doc("Branch Score Card")
            doc.branch = branch
            doc.month = clean_month
            doc.year = clean_year

    return doc


@frappe.whitelist()
def fetch_score_card_data(branch, month, year):
    if not branch or not month or not year:
        return None

    doc = get_or_create_score_card(branch, month, year)
    doc.generate_score()

    doc.flags.ignore_permissions = True
    doc.save()
    frappe.db.commit()

    return doc


# =============================================================================
# AUTO TRIGGER HOOK
# =============================================================================


def trigger_score_card_creation(doc, method=None):
    if getattr(frappe.flags, "in_score_card_trigger", False):
        return

    ignored_doctypes = {
        "Branch Score Card", "User", "Role", "File", "Error Log", 
        "Activity Log", "Version", "Communication", "Employee Checkin", 
        "Sessions", "Custom Field", "Property Setter", "DocType"
    }

    if not doc or getattr(doc, "doctype", None) in ignored_doctypes:
        return

    # Strictly fetch sol_id first instead of branch/branch_name
    branch = (
        getattr(doc, "sol_id", None)
        or getattr(doc, "branch_code", None)
        or getattr(doc, "branch", None)
        or getattr(doc, "sahayog_branch", None)
    )
    
    if doc.doctype == "Audit and Compliance":
        clean_branch = str(branch).strip() if branch else ""
        sol_id = (
            frappe.db.get_value("Sahayog Branch", {"branch": clean_branch}, "sol_id")
            or frappe.db.get_value("Sahayog Branch", clean_branch, "sol_id")
            or clean_branch
        )
        
        year_val = getattr(doc, "year", None)
        if not sol_id or not year_val:
            return

        months_to_trigger = set()
        
        # 1. Audit Score Table
        for row in getattr(doc, "audit_score_table", []) or []:
            if row.month:
                months_to_trigger.add(str(row.month).strip().capitalize())

        # 2. Audit Closure Table
        for row in getattr(doc, "audit_closure_table", []) or []:
            if row.month:
                months_to_trigger.add(str(row.month).strip().capitalize())

        # 3. COM Visit Table
        for row in getattr(doc, "com_visit", []) or []:
            if row.month:
                months_to_trigger.add(str(row.month).strip().capitalize())

        # 4. COM Visit Compliance Table
        for row in getattr(doc, "com_visit_compliance", []) or []:
            if row.month:
                months_to_trigger.add(str(row.month).strip().capitalize())

        try:
            frappe.flags.in_score_card_trigger = True
            clean_year = str(year_val).strip()
            for clean_month in months_to_trigger:
                fetch_score_card_data(branch=sol_id, month=clean_month, year=clean_year)
        except Exception as e:
            frappe.log_error(
                title=f"Auto Score Card Creation Failed [{doc.doctype} : {doc.name}]",
                message=f"Branch SOL: {sol_id}, Year: {year_val}\nError: {str(e)}",
            )
        finally:
            frappe.flags.in_score_card_trigger = False
        
        return
    
    # -------------------------------------------------------------------------
    # Branch Score Card Deductions
    # -------------------------------------------------------------------------
    if doc.doctype == "Branch Score Card Deductions":
        clean_branch = str(branch).strip() if branch else ""
        sol_id = (
            frappe.db.get_value("Sahayog Branch", {"branch": clean_branch}, "sol_id")
            or frappe.db.get_value("Sahayog Branch", clean_branch, "sol_id")
            or clean_branch
        )
        year_val = getattr(doc, "year", None)
        
        if not sol_id or not year_val:
            return

        months_to_trigger = set()
        for row in getattr(doc, "kyc_deviation", []) or []:
            if row.month:
                months_to_trigger.add(str(row.month).strip().capitalize())

        try:
            frappe.flags.in_score_card_trigger = True
            clean_year = str(year_val).strip()
            for clean_month in months_to_trigger:
                fetch_score_card_data(branch=sol_id, month=clean_month, year=clean_year)
        except Exception as e:
            frappe.log_error(
                title=f"Auto Score Card Creation Failed [{doc.doctype} : {doc.name}]",
                message=f"Branch SOL: {sol_id}, Year: {year_val}\nError: {str(e)}",
            )
        finally:
            frappe.flags.in_score_card_trigger = False
        
        return

    # -------------------------------------------------------------------------
    # Unfrozen Security Deposit Account Opening
    # -------------------------------------------------------------------------
    if doc.doctype == "Unfrozen Security Deposit Account Opening":
        clean_branch = str(branch).strip() if branch else ""
        sol_id = (
            frappe.db.get_value("Sahayog Branch", {"branch": clean_branch}, "sol_id")
            or frappe.db.get_value("Sahayog Branch", clean_branch, "sol_id")
            or clean_branch
        )
        month_val = getattr(doc, "month", None)
        date_val = getattr(doc, "date", None)

        if not sol_id or not month_val or not date_val:
            return

        year_val = getdate(date_val).year
        clean_month = str(month_val).strip().capitalize()
        clean_year = str(year_val).strip()

        try:
            frappe.flags.in_score_card_trigger = True
            fetch_score_card_data(branch=sol_id, month=clean_month, year=clean_year)
        except Exception as e:
            frappe.log_error(
                title=f"Auto Score Card Creation Failed [{doc.doctype} : {doc.name}]",
                message=f"Branch SOL: {sol_id}, Month: {clean_month}, Year: {clean_year}\nError: {str(e)}",
            )
        finally:
            frappe.flags.in_score_card_trigger = False
        
        return

    month = getattr(doc, "month", None)
    year = getattr(doc, "year", None)

    if (
        not (branch and month and year)
        and hasattr(doc, "name")
        and isinstance(doc.name, str)
        and "-" in doc.name
    ):
        parts = doc.name.split("-")
        if len(parts) >= 3:
            branch = branch or parts[0]
            month = month or parts[1]
            year = year or parts[2]

    if not (branch and month and year):
        return

    # Resolve Branch Name to SOL ID if Branch Name was passed instead of SOL ID
    clean_branch = str(branch).strip()
    sol_id = frappe.db.get_value("Sahayog Branch", {"branch": clean_branch}, "sol_id") \
             or frappe.db.get_value("Sahayog Branch", clean_branch, "sol_id") \
             or clean_branch

    clean_month = str(month).strip().capitalize()
    clean_year = str(year).strip() if year else ""

    if not sol_id or not clean_month or not clean_year:
        return

    try:
        frappe.flags.in_score_card_trigger = True

        fetch_score_card_data(
            branch=sol_id, month=clean_month, year=clean_year
        )
    except Exception as e:
        frappe.log_error(
            title=f"Auto Score Card Creation Failed [{doc.doctype} : {doc.name}]",
            message=f"Branch SOL: {sol_id}, Month: {clean_month}, Year: {clean_year}\nError: {str(e)}",
        )
    finally:
        frappe.flags.in_score_card_trigger = False