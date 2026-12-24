import frappe
from frappe import _, cint
from frappe.utils import getdate, date_diff


@frappe.whitelist()
def get_next_support_staff_id():
    """Predict the next available 'P' series ID by checking existing employees."""
    # Find the maximum number used in P-series from employee_number field
    # We look for both 'P.00001' and 'P1' patterns
    query = """
        SELECT employee_number 
        FROM `tabEmployee` 
        WHERE employee_number LIKE 'P%' 
        ORDER BY LENGTH(employee_number) DESC, employee_number DESC 
        LIMIT 50
    """
    existing_p_numbers = frappe.db.sql(query, as_dict=True)
    
    max_num = 0
    for row in existing_p_numbers:
        emp_num = row.get("employee_number")
        if not emp_num: continue
        
        # Strip 'P.' or 'P' and try to get the number
        num_str = ""
        if emp_num.startswith("P."):
            num_str = emp_num[2:]
        elif emp_num.startswith("P"):
            num_str = emp_num[1:]
            
        try:
            val = cint(num_str)
            if val > max_num:
                max_num = val
        except:
            continue
            
    # Also check tabSeries for P. as a fallback/safety
    series_val = frappe.db.sql("SELECT current FROM `tabSeries` WHERE name='P.'")
    series_current = series_val[0][0] if series_val else 0
    
    if cint(series_current) > max_num:
        max_num = cint(series_current)

    next_id = max_num + 1
    return f"P{next_id}"


def _parse_date(val):
    """
    Convert any date format to a datetime.date object for safe use in frappe.get_doc.
    Handles multiple formats: YYYY-MM-DD, DD-MM-YYYY, DD/MM/YYYY, DD.MM.YYYY, 
    MM/DD/YYYY, and text dates like "01-Jan-2024"
    Returns a datetime.date object (not string) to bypass Frappe's internal string parser.
    """
    import datetime
    import re
    
    if not val:
        return None
    val = str(val).strip()
    if not val or val.lower() in ["none", "null", "na", "n/a"]:
        return None

    # ── Try common separators: - / . space ────────────────────────────────────
    for sep in ('-', '/', '.', ' '):
        parts = val.split(sep)
        if len(parts) != 3:
            continue
        
        try:
            a, b, c = parts[0].strip(), parts[1].strip(), parts[2].strip()

            # ── Handle text month (Jan, Feb, January, etc.) ──────────────────
            month_map = {
                "jan": 1, "january": 1, "feb": 2, "february": 2, "mar": 3, "march": 3,
                "apr": 4, "april": 4, "may": 5, "jun": 6, "june": 6,
                "jul": 7, "july": 7, "aug": 8, "august": 8, "sep": 9, "september": 9,
                "oct": 10, "october": 10, "nov": 11, "november": 11, "dec": 12, "december": 12
            }
            
            # Check if middle part is text month (DD-MMM-YYYY)
            if b.lower() in month_map:
                day, month, year = int(a), month_map[b.lower()], int(c)
                if len(c) == 2:  # 2-digit year → assume 20xx
                    year = 2000 + year
                return datetime.date(year, month, day)
            
            # Check if first part is text month (MMM-DD-YYYY)
            if a.lower() in month_map:
                month, day, year = month_map[a.lower()], int(b), int(c)
                if len(c) == 2:
                    year = 2000 + year
                return datetime.date(year, month, day)

            # ── Numeric-only dates ────────────────────────────────────────────
            # YYYY-??-?? format (year first)
            if len(a) == 4:
                year, p1, p2 = int(a), int(b), int(c)
                # If p1 > 12, it must be day → YYYY-DD-MM, swap to YYYY-MM-DD
                if p1 > 12:
                    month, day = p2, p1
                else:
                    # Could be YYYY-MM-DD or YYYY-DD-MM — assume MM-DD (US common)
                    month, day = p1, p2
                return datetime.date(year, month, day)

            # DD-MM-YYYY or MM-DD-YYYY (day/month first, year last)
            if len(c) == 4:
                year = int(c)
                p1, p2 = int(a), int(b)
                
                # Disambiguate: if p1 > 12, it's definitely DD-MM-YYYY
                if p1 > 12:
                    day, month = p1, p2
                # If p2 > 12, it's MM-DD-YYYY
                elif p2 > 12:
                    month, day = p1, p2
                # Both <= 12: assume DD-MM-YYYY (Indian format common)
                else:
                    day, month = p1, p2
                
                return datetime.date(year, month, day)
            
            # 2-digit year at end (DD-MM-YY) → assume 20YY
            if len(c) == 2:
                year = 2000 + int(c)
                p1, p2 = int(a), int(b)
                if p1 > 12:
                    day, month = p1, p2
                else:
                    day, month = p1, p2  # Assume DD-MM
                return datetime.date(year, month, day)

        except (ValueError, TypeError):
            continue

    # ── Try ISO format directly (YYYYMMDD) ────────────────────────────────────
    if len(val) == 8 and val.isdigit():
        try:
            return datetime.datetime.strptime(val, "%Y%m%d").date()
        except ValueError:
            pass

    # ── Last resort: Use Frappe's getdate (handles many formats) ──────────────
    try:
        from frappe.utils import getdate
        return getdate(val)
    except Exception:
        pass

    return None  # Return None for unparseable dates instead of crashing


@frappe.whitelist()
def create_support_staff(data):
    """
    Create a new Employee (Support Staff) from the portal.
    Only HR and Admins are allowed.
    """
    user = frappe.session.user
    roles = frappe.get_roles(user)
    
    if not any(r in roles for r in ["HR Manager", "HR User", "Administrator"]):
        frappe.throw(_("Not authorized to create employees"), frappe.PermissionError)

    if isinstance(data, str):
        import json
        data = json.loads(data)

    # Fetch existing columns and resolve custom field name aliases
    _emp_cols = {r[0] for r in frappe.db.sql("SHOW COLUMNS FROM `tabEmployee`")}
    _pan_col = "custom_pan_number" if "custom_pan_number" in _emp_cols else "pan_number" if "pan_number" in _emp_cols else None
    _aadhaar_col = "custom_aadhar_number" if "custom_aadhar_number" in _emp_cols else "aadhar_number" if "aadhar_number" in _emp_cols else None
    _uhid_col = "custom_uhid_number" if "custom_uhid_number" in _emp_cols else "uhid_number" if "uhid_number" in _emp_cols else None

    # Validations
    first = (data.get("first_name") or "").strip()
    middle = (data.get("middle_name") or "").strip()
    last = (data.get("last_name") or "").strip()
    if last == ".":
        last = ""

    # Check 1: full name (first + middle + last) — exact duplicate
    parts = [p for p in [first, middle, last] if p]
    full_name = " ".join(parts)
    if full_name:
        existing_full = frappe.db.sql("""
            SELECT name, employee_name FROM `tabEmployee`
            WHERE TRIM(UPPER(employee_name)) = TRIM(UPPER(%s))
              AND status != 'Left'
              AND custom_is_support_staff = 1
            LIMIT 1
        """, (full_name,), as_dict=True)
        if existing_full:
            frappe.throw(_("An employee with the name '{0}' already exists. Duplicate names are not allowed.").format(full_name))

    # Check 2: first_name + last_name (without middle) — catches variations
    if first and last:
        existing = frappe.db.sql("""
            SELECT name, employee_name FROM `tabEmployee`
            WHERE TRIM(UPPER(first_name)) = TRIM(UPPER(%s))
              AND TRIM(UPPER(last_name)) = TRIM(UPPER(%s))
              AND status != 'Left'
              AND custom_is_support_staff = 1
            LIMIT 1
        """, (first, last), as_dict=True)
        if existing:
            # Skip if already caught by check 1 (avoid duplicate error)
            if existing[0].employee_name != full_name:
                frappe.throw(_("An employee with name '{0}' (similar to '{1}') already exists. Duplicate names are not allowed.").format(
                    existing[0].employee_name, f"{first} {last}"))

    if data.get("employee_number") and frappe.db.exists("Employee", {"employee_number": data.get("employee_number")}):
        frappe.throw(_("Employee Code {0} already exists").format(data.get("employee_number")))

    if data.get("pan_number") and _pan_col and frappe.db.exists("Employee", {_pan_col: data.get("pan_number")}):
        frappe.throw(_("PAN Number {0} is already registered with another employee").format(data.get("pan_number")))

    if data.get("aadhaar_card_number") and _aadhaar_col and frappe.db.exists("Employee", {_aadhaar_col: data.get("aadhaar_card_number")}):
        frappe.throw(_("Aadhaar Number is already registered with another employee"))

    if data.get("uhid_number") and _uhid_col and frappe.db.exists("Employee", {_uhid_col: data.get("uhid_number")}):
        frappe.throw(_("UHID Number {0} is already registered with another employee").format(data.get("uhid_number")))
    
    # Date Validations
    doj = getdate(data.get("date_of_joining")) if data.get("date_of_joining") else None
    doc = getdate(data.get("final_confirmation_date")) if data.get("final_confirmation_date") else None
    if doj and doc and date_diff(doc, doj) < 0:
        frappe.throw(_("Date of Confirmation cannot be earlier than Date of Joining"))

    # Reporting Manager Validation
    if data.get("reports_to") and not frappe.db.exists("Employee", data.get("reports_to")):
        frappe.throw(_("Reporting Manager {0} does not exist").format(data.get("reports_to")))

    # Prepare Employee Doc
    # Map incoming data to standard Frappe/HRMS fields
    emp_data = {
        "doctype": "Employee",
        "employee_number": data.get("employee_number"),
        "first_name": data.get("first_name"),
        "middle_name": data.get("middle_name"),
        "last_name": last or None,
        "gender": data.get("gender"),
        "date_of_birth": _parse_date(data.get("date_of_birth")),
        "date_of_joining": _parse_date(data.get("date_of_joining")),
        "final_confirmation_date": _parse_date(data.get("final_confirmation_date")),
        "status": "Active",
        "company": data.get("company") or frappe.defaults.get_global_default("company"),
        "department": data.get("department"),
        "designation": data.get("designation"),
        "branch": data.get("branch"),
        "sahayog_branch": data.get("sol_id"),
        "sol_id": data.get("sol_id"),
        "reports_to": data.get("reports_to"),
        "cell_number": data.get("mobile_number"),
        "personal_email": data.get("personal_email"),
        "bank_name": data.get("bank_name"),
        "bank_ac_no": data.get("bank_account_number"),
        "marital_status": data.get("marital_status"),
        "blood_group": data.get("blood_group"),
        "permanent_address": data.get("permanent_address"),
        "current_address": data.get("current_address"),
        "relieving_date": data.get("relieving_date"),
        "resignation_letter_date": data.get("resignation_letter_date"),
        "default_shift": data.get("shift"),
        "employment_type": data.get("employment_type"),

        "custom_is_support_staff": 1,
        "custom_medical_deduction": 100,
    }
    if _pan_col:
        emp_data[_pan_col] = data.get("pan_number")
    if _aadhaar_col:
        emp_data[_aadhaar_col] = data.get("aadhaar_card_number")
    if _uhid_col:
        emp_data[_uhid_col] = data.get("uhid_number")

    new_emp = frappe.get_doc(emp_data)
    new_emp.insert(ignore_permissions=True, ignore_links=True, ignore_mandatory=True)

    # Set optional custom fields via raw SQL to bypass meta validation
    col_map = {
        "ctc": data.get("monthly_gross_salary"),
    }
    # Zone/Region/District: prefer user selection, fallback to branch master
    if data.get("sol_id") and frappe.db.exists("Sahayog Branch", data.get("sol_id")):
        branch_doc = frappe.db.get_value("Sahayog Branch", data.get("sol_id"),
            ["zone", "region", "district"], as_dict=True)
        col_map["custom_zone"] = data.get("zone") or branch_doc.get("zone")
        col_map["custom_region"] = data.get("region") or branch_doc.get("region")
        col_map["custom_district"] = data.get("district_name") or branch_doc.get("district")
    else:
        col_map["custom_zone"] = data.get("zone")
        col_map["custom_region"] = data.get("region")
        col_map["custom_district"] = data.get("district_name")

    existing_cols = [r[0] for r in frappe.db.sql("SHOW COLUMNS FROM `tabEmployee`")]
    for col, val in col_map.items():
        if val and col in existing_cols:
            frappe.db.sql(f"UPDATE `tabEmployee` SET `{col}`=%s WHERE name=%s", (val, new_emp.name))
    
    return {
        "success": True,
        "message": _("Employee {0} created successfully").format(new_emp.name),
        "employee": new_emp.name
    }

@frappe.whitelist()
def bulk_import_employees(rows, mode="insert", force_update=0):
    import json

    # ── Permission check ──────────────────────────────────────────────────────
    roles = frappe.get_roles(frappe.session.user)
    if not any(r in roles for r in ["HR Manager", "HR User", "Administrator"]):
        frappe.throw(_("Not authorized"), frappe.PermissionError)

    if isinstance(rows, str):
        rows = json.loads(rows)

    # ── Logger setup (writes to frappe.log / Error Log) ──────────────────────
    logger = frappe.logger("bulk_employee_import", allow_site=True, max_size=5, file_count=3)
    logger.info(f"[BulkImport] Started — {len(rows)} row(s) received by user: {frappe.session.user}, mode: {mode}")

    results = {"created": 0, "failed": 0, "skipped": 0, "updated": 0, "errors": [], "rows": []}

    # ── Only these fields are validated as mandatory during import ────────────
    MANDATORY_FIELDS = {
        "first_name": "First Name",
        "gender": "Gender",
        "date_of_joining": "Date of Joining",
        "designation": "Designation",
        "department": "Department",
    }
    if force_update:
        # While updating, only Employee Code is mandatory (HR requirement)
        MANDATORY_FIELDS = {"employee_number": "Employee Code"}

    # ── Fetch table columns ONCE outside the loop ─────────────────────────────
    existing_cols = set(r[0] for r in frappe.db.sql("SHOW COLUMNS FROM `tabEmployee`"))

    # ── Tell Frappe this is a bulk import ─────────────────────────────────────
    frappe.flags.in_import = True

    for i, row in enumerate(rows, start=2):
        emp_label = (
            (row.get("first_name") or "") + " " + (row.get("last_name") or "")
        ).strip() or f"Row {i}"

        try:
            # ── 1. Mandatory field validation ─────────────────────────────────
            missing = []
            for field, label in MANDATORY_FIELDS.items():
                if not row.get(field):
                    missing.append(label)
            if missing:
                reason = f"Missing mandatory fields: {', '.join(missing)}"
                logger.warning(f"[BulkImport] Row {i} ({emp_label}) SKIPPED — {reason}")
                results["failed"] += 1
                results["errors"].append({"row": i, "name": emp_label, "error": reason})
                results["rows"].append({"row": i, "employee": "", "name": emp_label, "status": "Failed"})
                continue

            # ── Resolve custom field column names for this DB ──────────────────
            _pan_col = "custom_pan_number" if "custom_pan_number" in existing_cols else "pan_number" if "pan_number" in existing_cols else None
            _aadhaar_col = "custom_aadhar_number" if "custom_aadhar_number" in existing_cols else "aadhar_number" if "aadhar_number" in existing_cols else None
            _uhid_col = "custom_uhid_number" if "custom_uhid_number" in existing_cols else "uhid_number" if "uhid_number" in existing_cols else None

            # ── 2. Duplicate checks (strongest ID first) ──────────────────────
            existing_employee = None

            if row.get("uhid_number") and _uhid_col:
                dup = frappe.db.exists("Employee", {_uhid_col: row["uhid_number"]})
                if dup:
                    existing_employee = dup
                    logger.info(f"[BulkImport] Row {i} ({emp_label}) — matched existing by UHID '{row['uhid_number']}' -> {dup}")

            if not existing_employee and row.get("pan_number") and _pan_col:
                dup = frappe.db.exists("Employee", {_pan_col: row["pan_number"]})
                if dup:
                    existing_employee = dup
                    logger.info(f"[BulkImport] Row {i} ({emp_label}) — matched existing by PAN '{row['pan_number']}' -> {dup}")

            if not existing_employee and row.get("aadhaar_card_number") and _aadhaar_col:
                dup = frappe.db.exists("Employee", {_aadhaar_col: row["aadhaar_card_number"]})
                if dup:
                    existing_employee = dup
                    logger.info(f"[BulkImport] Row {i} ({emp_label}) — matched existing by Aadhaar '{row['aadhaar_card_number']}' -> {dup}")

            # Name-based duplicate check — always runs regardless of IDs
            if not existing_employee:
                parts = [
                    (row.get('first_name') or '').strip(),
                    (row.get('middle_name') or '').strip(),
                    (row.get('last_name') or '').strip()
                ]
                parts = [p for p in parts if p]
                full_name = " ".join(parts)
                doj_val = _parse_date(row.get("date_of_joining"))

                if not doj_val:
                    logger.warning(f"[BulkImport] Row {i} ({emp_label}) — could not parse DOJ '{row.get('date_of_joining')}', trying name-only match")

                if full_name:
                    # Primary: exact match
                    filters = {
                        "employee_name": full_name,
                        "custom_is_support_staff": 1
                    }
                    if doj_val:
                        filters["date_of_joining"] = doj_val

                    name_dup = frappe.db.exists("Employee", filters)
                    if name_dup:
                        existing_employee = name_dup
                        logger.info(f"[BulkImport] Row {i} ({emp_label}) — matched existing by Name+DOJ -> {name_dup}")
                    else:
                        # Fallback: compare removing all spaces, case-insensitive
                        sql = "SELECT name FROM `tabEmployee` WHERE REPLACE(UPPER(employee_name), ' ', '') = REPLACE(UPPER(%s), ' ', '')"
                        params = [full_name]
                        if doj_val:
                            sql += " AND date_of_joining = %s"
                            params.append(doj_val)
                        sql += " AND custom_is_support_staff = 1 LIMIT 1"
                        dup_name = frappe.db.sql(sql, params)
                        if dup_name:
                            existing_employee = dup_name[0][0]
                            logger.info(f"[BulkImport] Row {i} ({emp_label}) — matched existing by Name+DOJ (fallback) -> {existing_employee}")

                    # Final fallback: name-only match (for records with NULL DOJ in DB)
                    if not existing_employee and doj_val:
                        sql_no_doj = """
                            SELECT name FROM `tabEmployee`
                            WHERE REPLACE(UPPER(employee_name), ' ', '') = REPLACE(UPPER(%s), ' ', '')
                            AND custom_is_support_staff = 1
                            ORDER BY creation ASC
                            LIMIT 1
                        """
                        dup_by_name = frappe.db.sql(sql_no_doj, [full_name])
                        if dup_by_name:
                            existing_employee = dup_by_name[0][0]
                            logger.info(f"[BulkImport] Row {i} ({emp_label}) — matched existing by Name-only (DOJ was NULL in DB) -> {existing_employee}")

            if existing_employee:
                if mode == "insert":
                    reason = f"Already exists — {existing_employee}"
                    logger.info(f"[BulkImport] Row {i} ({emp_label}) SKIPPED — {reason}")
                    results["skipped"] += 1
                    results["errors"].append({"row": i, "name": emp_label, "error": reason})
                    results["rows"].append({"row": i, "employee": existing_employee, "name": emp_label, "status": "Skipped"})
                    continue
                else:
                    # ── Update mode: fill missing fields using direct SQL ──────
                    logger.info(f"[BulkImport] Row {i} ({emp_label}) — updating existing {existing_employee}")
                    emp = frappe.db.get_value("Employee", existing_employee, "*", as_dict=True)
                    updated_fields = []

                    # ── Employee Code is special: never blind-overwrite it.
                    # A careless CSV value here used to stamp the same code on
                    # multiple employees (duplicates). Guard + rename instead.
                    csv_code = (row.get("employee_number") or "").strip()
                    if csv_code and csv_code != emp.get("employee_number"):
                        if not (force_update or not emp.get("employee_number")):
                            pass  # non-force mode: keep existing code
                        else:
                            clash = None
                            if frappe.db.exists("Employee", csv_code):
                                clash = csv_code
                            else:
                                clash = frappe.db.exists("Employee", {"employee_number": csv_code})
                            if clash and clash != existing_employee:
                                reason = (
                                    f"Employee Code {csv_code} is already used by {clash}. "
                                    "Skipped to avoid duplicate — use the Fix Duplicate Code tool."
                                )
                                logger.warning(f"[BulkImport] Row {i} ({emp_label}) FAILED — {reason}")
                                results["failed"] += 1
                                results["errors"].append({"row": i, "name": emp_label, "error": reason})
                                results["rows"].append({"row": i, "employee": existing_employee, "name": emp_label, "status": "Failed"})
                                continue
                            try:
                                frappe.rename_doc("Employee", existing_employee, csv_code, force=True)
                                frappe.db.set_value("Employee", csv_code, "employee_number", csv_code)
                                existing_employee = csv_code
                                emp = frappe.db.get_value("Employee", existing_employee, "*", as_dict=True)
                                updated_fields.append("employee_number")
                                logger.info(f"[BulkImport] Row {i} ({emp_label}) — re-coded to {csv_code} via rename")
                            except Exception as e:
                                reason = f"Could not change Employee Code to {csv_code}: {e}"
                                logger.warning(f"[BulkImport] Row {i} ({emp_label}) FAILED — {reason}")
                                results["failed"] += 1
                                results["errors"].append({"row": i, "name": emp_label, "error": reason})
                                results["rows"].append({"row": i, "employee": existing_employee, "name": emp_label, "status": "Failed"})
                                continue

                    field_map = {
                        "first_name": ("first_name", lambda v: v.strip()),
                        "middle_name": ("middle_name", lambda v: v.strip()),
                        "last_name": ("last_name", lambda v: "" if v.strip() == "." else v.strip()),
                        "gender": ("gender", lambda v: v.strip()),
                        "date_of_birth": ("date_of_birth", lambda v: _parse_date(v)),
                        "date_of_joining": ("date_of_joining", lambda v: _parse_date(v)),
                        "final_confirmation_date": ("final_confirmation_date", lambda v: _parse_date(v)),
                        "relieving_date": ("relieving_date", lambda v: _parse_date(v)),
                        "resignation_letter_date": ("resignation_letter_date", lambda v: _parse_date(v)),
                        "designation": ("designation", lambda v: v.strip()),
                        "department": ("department", lambda v: v.strip()),
                        "branch": ("branch", lambda v: v.strip()),
                        "sol_id": ("sol_id", lambda v: v.strip()),
                        "sahayog_branch": ("sahayog_branch", lambda v: v.strip()),
                        "custom_zone": ("custom_zone", lambda v: v.strip()),
                        "custom_region": ("custom_region", lambda v: v.strip()),
                        "custom_district": ("custom_district", lambda v: v.strip()),
                        "custom_division": ("custom_division", lambda v: v.strip()),
                        "mobile_number": ("cell_number", lambda v: v.strip()),
                        "personal_email": ("personal_email", lambda v: v.strip()),
                        "bank_name": ("bank_name", lambda v: v.strip()),
                        "bank_account_number": ("bank_ac_no", lambda v: v.strip()),
                        "marital_status": ("marital_status", lambda v: v.strip()),
                        "blood_group": ("blood_group", lambda v: v.strip()),
                        "permanent_address": ("permanent_address", lambda v: v.strip()),
                        "shift": ("default_shift", lambda v: v.strip()),
                        "employment_type": ("employment_type", lambda v: v.strip()),
                    }

                    update_dict = {}
                    for csv_key, (doc_field, transform) in field_map.items():
                        csv_val = row.get(csv_key)
                        if csv_val:
                            parsed = transform(csv_val)
                            if parsed is not None and parsed != "" and (force_update or not emp.get(doc_field)):
                                update_dict[doc_field] = parsed
                                updated_fields.append(doc_field)

                    custom_map = {}
                    if _pan_col:
                        custom_map["pan_number"] = _pan_col
                    if _aadhaar_col:
                        custom_map["aadhaar_card_number"] = _aadhaar_col
                    if _uhid_col:
                        custom_map["uhid_number"] = _uhid_col
                    for csv_key, doc_field in custom_map.items():
                        csv_val = row.get(csv_key)
                        if csv_val and (force_update or not emp.get(doc_field)):
                            update_dict[doc_field] = csv_val
                            updated_fields.append(doc_field)

                    if update_dict:
                        frappe.db.set_value("Employee", existing_employee, update_dict)
                        results["updated"] += 1
                        results["rows"].append({"row": i, "employee": existing_employee, "name": emp_label, "status": "Employee Updated"})
                        logger.info(f"[BulkImport] Row {i} ({emp_label}) — updated fields: {', '.join(updated_fields)}")

                        # Also update SQL-level fields if needed
                        col_map = {}
                        if row.get("monthly_gross_salary") and not emp.get("ctc"):
                            col_map["ctc"] = row.get("monthly_gross_salary")

                        sol_id = row.get("sol_id")
                        if sol_id:
                            clean_sol = sol_id.strip().replace(" ", "")
                            branch = frappe.db.sql("""
                                SELECT name FROM `tabSahayog Branch`
                                WHERE REPLACE(name, ' ', '') = %s
                                LIMIT 1
                            """, clean_sol)
                            if branch:
                                if not emp.get("sahayog_branch"):
                                    col_map["sahayog_branch"] = branch[0][0]
                                branch_doc = frappe.db.get_value(
                                    "Sahayog Branch", branch[0][0],
                                    ["zone", "region", "district"], as_dict=True
                                )
                                for col in ("custom_zone", "custom_region", "custom_district"):
                                    if not emp.get(col):
                                        col_map[col] = branch_doc.get(col.replace("custom_", ""))

                        for col, val in col_map.items():
                            if val and col in existing_cols:
                                frappe.db.sql(
                                    f"UPDATE `tabEmployee` SET `{col}`=%s WHERE name=%s",
                                    (val, existing_employee)
                                )

                        frappe.db.commit()
                    else:
                        logger.info(f"[BulkImport] Row {i} ({emp_label}) — no empty fields to update")
                        results["skipped"] += 1
                        results["rows"].append({"row": i, "employee": existing_employee, "name": emp_label, "status": "Skipped (No Changes)"})
                    continue

            # ── 3. Date range validation ───────────────────────────────────────
            doj = _parse_date(row.get("date_of_joining"))
            conf_date = _parse_date(row.get("final_confirmation_date"))
            if doj and conf_date and (conf_date - doj).days < 0:
                reason = "Final Confirmation Date cannot be earlier than Date of Joining"
                logger.warning(f"[BulkImport] Row {i} ({emp_label}) FAILED — {reason}")
                results["failed"] += 1
                results["errors"].append({"row": i, "name": emp_label, "error": reason})
                results["rows"].append({"row": i, "employee": "", "name": emp_label, "status": "Failed"})
                continue

            # ── 4. Reporting Manager — skip silently if not found ──────────────
            reports_to = row.get("reports_to") or None
            if reports_to and not frappe.db.exists("Employee", reports_to):
                logger.warning(
                    f"[BulkImport] Row {i} ({emp_label}) — reports_to '{reports_to}' not found, importing without manager"
                )
                reports_to = None

            # ── 4b. Parse dates and log if any raw value failed to parse ──────
            parsed_dob = _parse_date(row.get("date_of_birth"))
            parsed_doj = _parse_date(row.get("date_of_joining"))
            parsed_conf = _parse_date(row.get("final_confirmation_date"))

            if row.get("date_of_birth") and not parsed_dob:
                logger.warning(
                    f"[BulkImport] Row {i} ({emp_label}) — date_of_birth value '{row.get('date_of_birth')}' could not be parsed, will be saved as blank"
                )
            if row.get("date_of_joining") and not parsed_doj:
                logger.warning(
                    f"[BulkImport] Row {i} ({emp_label}) — date_of_joining value '{row.get('date_of_joining')}' could not be parsed, will be saved as blank"
                )

            # ── 5. Create Employee document ───────────────────────────────────
            # Honor the CSV's employee_number (else autoname invents a new P
            # code and the sheet's code is silently lost). Reject clashes so
            # a duplicate code can never be created from here.
            new_code = (row.get("employee_number") or "").strip()
            if new_code:
                clash = None
                if frappe.db.exists("Employee", new_code):
                    clash = new_code
                else:
                    clash = frappe.db.exists("Employee", {"employee_number": new_code})
                if clash:
                    reason = (
                        f"Employee Code {new_code} is already used by {clash}. "
                        "Skipped to avoid duplicate — use the Fix Duplicate Code tool."
                    )
                    logger.warning(f"[BulkImport] Row {i} ({emp_label}) FAILED — {reason}")
                    results["failed"] += 1
                    results["errors"].append({"row": i, "name": emp_label, "error": reason})
                    results["rows"].append({"row": i, "employee": "", "name": emp_label, "status": "Failed"})
                    continue

            logger.info(f"[BulkImport] Row {i} ({emp_label}) — creating employee...")

            # ── Honor CSV status so resigned staff stay 'Left' (not forced Active) ─
            _STATUS_MAP = {
                "active": "Active",
                "left": "Left",
                "resigned": "Left",
                "inactive": "Inactive",
                "suspended": "Suspended",
            }
            _status = _STATUS_MAP.get((row.get("status") or "").strip().lower())
            _relieving = _parse_date(row.get("relieving_date"))
            _resignation = _parse_date(row.get("resignation_letter_date"))
            if not _status:
                # Derive from relieving date: past -> Left, future/blank -> Active
                _status = (
                    "Left"
                    if (_relieving and _relieving < getdate(frappe.utils.today()))
                    else "Active"
                )

            _last_name = (row.get("last_name") or "").strip()
            if _last_name == ".":
                _last_name = ""
            emp_data = {
                "doctype": "Employee",
                "employee_number": new_code or None,
                "first_name": row.get("first_name"),
                "middle_name": row.get("middle_name"),
                "last_name": _last_name or None,
                "gender": row.get("gender"),
                "date_of_birth": parsed_dob,
                "date_of_joining": parsed_doj,
                "final_confirmation_date": parsed_conf,
                "relieving_date": _relieving,
                "resignation_letter_date": _resignation,
                # Insert as Active — ERPNext rejects 'Left' without a relieving
                # date; the real status is applied right after insert (below).
                "status": "Active",
                "company": frappe.defaults.get_global_default("company"),
                "department": row.get("department"),
                "designation": row.get("designation"),
                "branch": row.get("branch"),
                "custom_division": row.get("custom_division"),
                "sol_id": row.get("sol_id"),
                "reports_to": reports_to,
                "cell_number": row.get("mobile_number"),
                "personal_email": row.get("personal_email"),
                "bank_name": row.get("bank_name"),
                "bank_ac_no": row.get("bank_account_number"),
                "marital_status": row.get("marital_status"),
                "blood_group": row.get("blood_group"),
                "permanent_address": row.get("permanent_address"),
                "default_shift": row.get("shift") or row.get("default_shift"),
                "employment_type": row.get("employment_type"),

                "custom_is_support_staff": 1,
                "custom_medical_deduction": 100,
            }
            if _pan_col:
                emp_data[_pan_col] = row.get("pan_number")
            if _aadhaar_col:
                emp_data[_aadhaar_col] = row.get("aadhaar_card_number")
            if _uhid_col:
                emp_data[_uhid_col] = row.get("uhid_number")
            new_emp = frappe.get_doc(emp_data)
            # ignore_mandatory=True because zone/region/district are filled via SQL below
            new_emp.insert(ignore_permissions=True, ignore_links=True, ignore_mandatory=True)

            # Apply the real CSV status via SQL so 'Left' works even when the
            # sheet has no relieving date (ERPNext validate() requires one).
            if _status and _status != "Active":
                frappe.db.set_value("Employee", new_emp.name, "status", _status, update_modified=False)
                new_emp.status = _status

            # ── 6. Fill optional SQL-level fields (ctc, zone, region, district) ─
            col_map = {}

            if row.get("monthly_gross_salary"):
                col_map["ctc"] = row.get("monthly_gross_salary")

            sol_id = row.get("sol_id")
            if sol_id:
                clean_sol = sol_id.strip().replace(" ", "")
                branch = frappe.db.sql("""
                    SELECT name FROM `tabSahayog Branch`
                    WHERE REPLACE(name, ' ', '') = %s
                    LIMIT 1
                """, clean_sol)
                if branch:
                    branch_doc = frappe.db.get_value(
                        "Sahayog Branch", branch[0][0],
                        ["zone", "region", "district"], as_dict=True
                    )
                    col_map["sahayog_branch"]  = branch[0][0]
                    col_map["custom_zone"]     = branch_doc.get("zone")
                    col_map["custom_region"]   = branch_doc.get("region")
                    col_map["custom_district"] = branch_doc.get("district")
                    logger.info(
                        f"[BulkImport] Row {i} ({emp_label}) — mapped zone/region/district from Sahayog Branch '{branch[0][0]}'"
                    )
                else:
                    # Fallback: use whatever was in the CSV row
                    col_map["sahayog_branch"]  = sol_id
                    col_map["custom_zone"]     = row.get("zone")
                    col_map["custom_region"]   = row.get("region")
                    col_map["custom_district"] = row.get("district_name")
                    logger.warning(
                        f"[BulkImport] Row {i} ({emp_label}) — sol_id '{sol_id}' not found in Sahayog Branch, using CSV values for zone/region/district"
                    )
            else:
                col_map["sahayog_branch"]  = row.get("sol_id")
                col_map["custom_zone"]     = row.get("zone")
                col_map["custom_region"]   = row.get("region")
                col_map["custom_district"] = row.get("district_name")

            for col, val in col_map.items():
                if val and col in existing_cols:
                    frappe.db.sql(
                        f"UPDATE `tabEmployee` SET `{col}`=%s WHERE name=%s",
                        (val, new_emp.name)
                    )

            # Commit each employee individually so one failure doesn't roll back others
            frappe.db.commit()
            results["created"] += 1
            results["rows"].append({"row": i, "employee": new_emp.name, "name": emp_label, "status": "Employee Created"})
            logger.info(f"[BulkImport] Row {i} ({emp_label}) — SUCCESS, created as '{new_emp.name}'")

        except Exception as e:
            frappe.db.rollback()
            error_msg = str(e)
            results["failed"] += 1
            results["rows"].append({"row": i, "employee": "", "name": emp_label, "status": "Failed"})
            results["errors"].append({"row": i, "name": emp_label, "error": error_msg})
            logger.error(
                f"[BulkImport] Row {i} ({emp_label}) — EXCEPTION: {error_msg}",
                exc_info=True
            )
            # Log to Frappe Error Log so it shows in desk
            frappe.log_error(
                message=f"Row {i} | Employee: {emp_label}\n\nError: {error_msg}",
                title="Bulk Employee Import Error"
            )

    logger.info(
        f"[BulkImport] Finished — Created: {results['created']}, "
        f"Updated: {results['updated']}, "
        f"Failed: {results['failed']}, Skipped: {results['skipped']}"
    )

    # Reset import flag
    frappe.flags.in_import = False

    return results


# ── DISABLED: 'Fix Duplicate Code' feature retired (kept for reference) ──
'''
@frappe.whitelist()
def get_duplicate_employee_codes():
    """List employee_number values shared by 2+ employees (support staff).

    Used by the portal's 'Fix Duplicate Code' tool. Returns groups ordered
    by count desc, keeping earliest-created record first in each group so
    the UI can suggest keeping it as-is and re-coding the rest.
    """
    roles = frappe.get_roles(frappe.session.user)
    if not any(r in roles for r in ["HR Manager", "HR User", "Administrator"]):
        frappe.throw(_("Not authorized"), frappe.PermissionError)

    dup_codes = frappe.db.sql("""
        SELECT employee_number, COUNT(*) AS c
        FROM `tabEmployee`
        WHERE custom_is_support_staff = 1
          AND employee_number IS NOT NULL AND employee_number != ''
        GROUP BY employee_number
        HAVING c > 1
        ORDER BY c DESC, employee_number ASC
        LIMIT 100
    """, as_dict=True)

    groups = []
    for row in dup_codes:
        code = row["employee_number"]
        employees = frappe.get_all(
            "Employee",
            filters={"employee_number": code, "custom_is_support_staff": 1},
            fields=["name", "employee_name", "employee_number", "status",
                    "designation", "department", "sahayog_branch", "sol_id",
                    "date_of_joining", "cell_number", "creation"],
            order_by="creation asc",
            limit=50,
        )
        # Rightful owner first: the doc whose name matches the code is
        # almost certainly the original (update-bug leaves name != code
        # on the wrongly overwritten record). Fall back to creation order.
        employees.sort(key=lambda e: (e["name"] != code, str(e.get("creation") or "")))
        groups.append({
            "employee_number": code,
            "count": row["c"],
            "employees": employees,
        })

    # Verified-free suggestions: scan upward from current max and keep only
    # codes free BOTH as doc name and as employee_number field, so applying
    # a suggestion can never create a fresh duplicate. One per fixable row.
    fixable = sum(max(len(g["employees"]) - 1, 0) for g in groups)
    suggested_codes = _next_verified_free_codes(max(fixable, 1))

    return {"groups": groups, "suggested_next": suggested_codes[0],
            "suggested_codes": suggested_codes}


def _next_verified_free_codes(n):
    """Return n P-codes guaranteed unused as name and as employee_number."""
    used_names = {r[0] for r in frappe.db.sql(
        "SELECT name FROM `tabEmployee` WHERE name LIKE 'P%'")}
    used_codes = {r[0] for r in frappe.db.sql(
        "SELECT employee_number FROM `tabEmployee` "
        "WHERE employee_number LIKE 'P%'")}
    used = used_names | used_codes

    max_num = 0
    for val in used:
        num_str = val[2:] if val.startswith("P.") else val[1:]
        try:
            num = cint(num_str)
            if num > max_num:
                max_num = num
        except Exception:
            continue

    out, i = [], max_num + 1
    while len(out) < n:
        for prefix in ("P",):  # portal convention is P<number>
            code = f"{prefix}{i}"
            if code not in used:
                out.append(code)
                used.add(code)
                if len(out) >= n:
                    break
        i += 1
    return out


@frappe.whitelist()
def fix_duplicate_employee_code(employee, new_code):
    """Re-code one duplicate employee to a fresh unique code via rename.

    Keeps name == employee_number convention: renames the doc and syncs
    the employee_number field. Linked records (Attendance, Leave, etc.)
    are updated automatically by frappe.rename_doc.
    """
    roles = frappe.get_roles(frappe.session.user)
    if not any(r in roles for r in ["HR Manager", "Administrator"]):
        frappe.throw(_("Not authorized"), frappe.PermissionError)

    if not employee or not frappe.db.exists("Employee", employee):
        frappe.throw(_("Employee {0} not found").format(employee))

    # Support-staff tool only — never re-code regular (HR-EMP) employees
    if not frappe.db.get_value("Employee", employee, "custom_is_support_staff"):
        frappe.throw(_("This tool is only for Support Staff employees"))

    new_code = (new_code or "").strip()
    if not new_code:
        frappe.throw(_("New employee code cannot be empty"))

    current = frappe.db.get_value(
        "Employee", employee,
        ["name", "employee_number", "employee_name"], as_dict=True,
    )
    if current["employee_number"] == new_code and employee == new_code:
        return {"success": True, "message": _("Already on code {0}").format(new_code),
                "employee": new_code}

    # New code must be free both as doc name and as employee_number field
    if frappe.db.exists("Employee", new_code):
        frappe.throw(_("Employee code {0} already exists").format(new_code))
    other = frappe.db.exists("Employee", {"employee_number": new_code})
    if other and other != employee:
        frappe.throw(_("Employee code {0} is already used by {1}").format(new_code, other))

    frappe.rename_doc("Employee", employee, new_code, force=True)
    # rename_doc only changes `name` — sync the field too
    frappe.db.set_value("Employee", new_code, "employee_number", new_code)

    return {"success": True,
            "message": _("Employee {0} re-coded to {1}").format(
                current["employee_name"] or employee, new_code),
            "employee": new_code}


'''
@frappe.whitelist()
def process_employee_exit(employee, resignation_letter_date, relieving_date, reason_for_leaving, resignation_type=None, attachment_url=None):
    roles = frappe.get_roles(frappe.session.user)
    is_hr = any(r in roles for r in ["HR Manager", "HR User", "Administrator"])
    is_branch_manager = "Branch Manager" in roles

    is_supervisor = False
    if not is_hr and not is_branch_manager:
        _mgr = frappe.db.get_value("Employee", {"user_id": frappe.session.user}, "name")
        is_supervisor = bool(_mgr) and frappe.db.get_value("Employee", employee, "reports_to") == _mgr

    is_zone_staff = False
    if not is_hr and not is_branch_manager and not is_supervisor:
        from sahayog.api.attendance import _zone_scope_sols, _employee_in_zone_scope
        _zone_sols = _zone_scope_sols(frappe.session.user)
        is_zone_staff = _zone_sols is not None and _employee_in_zone_scope(employee, _zone_sols)

    if not is_hr and not is_branch_manager and not is_supervisor and not is_zone_staff:
        frappe.throw(_("Not authorized"), frappe.PermissionError)

    if is_branch_manager:
        emp_branch = frappe.db.get_value("Employee", employee, "sahayog_branch")
        mgr = frappe.db.get_value("Employee", {"user_id": frappe.session.user}, "sahayog_branch")
        if emp_branch != mgr:
            frappe.throw(_("Not authorized to exit this employee"), frappe.PermissionError)

    if not frappe.db.exists("Employee", employee):
        frappe.throw(_("Employee {0} not found").format(employee))

    dor = getdate(resignation_letter_date)
    dreliev = getdate(relieving_date)
    doj = getdate(frappe.db.get_value("Employee", employee, "date_of_joining"))

    if doj and dor < doj:
        frappe.throw(_("Resignation date cannot be before Date of Joining"))
    if dreliev < dor:
        frappe.throw(_("Relieving date cannot be before Resignation date"))

    update_values = {
        "resignation_letter_date": dor,
        "relieving_date": dreliev,
        "reason_for_leaving": reason_for_leaving,
        "status": "Left"
    }
    if resignation_type:
        update_values["custom_resignation_type"] = resignation_type

    if attachment_url:
        update_values["custom_resignation_letter"] = attachment_url

    frappe.db.set_value("Employee", employee, update_values)

    return {"success": True, "message": _("Employee {0} has been marked as exited").format(employee)}


@frappe.whitelist()
def update_employee_profile(employee, data):
    roles = frappe.get_roles(frappe.session.user)
    if not any(r in roles for r in ["HR Manager", "HR User", "Administrator"]):
        frappe.throw(_("Not authorized"), frappe.PermissionError)

    if isinstance(data, str):
        import json
        data = json.loads(data)

    _emp_cols = {r[0] for r in frappe.db.sql("SHOW COLUMNS FROM `tabEmployee`")}

    allowed_fields = [
        "cell_number", "personal_email", "permanent_address",
        "designation", "department", "branch", "reports_to",
        "bank_name", "bank_ac_no", "blood_group", "marital_status",
        "employment_type",
        "first_name", "middle_name", "last_name", "employee_name",
        "gender", "date_of_birth", "date_of_joining",
        "final_confirmation_date", "status",
        "sahayog_branch", "custom_zone", "custom_region", "custom_district",
        "relieving_date", "resignation_letter_date",
        "default_shift", "custom_division", "company", "current_address",
    ]
    # salary & loan only for HR Manager / Admin
    if any(r in roles for r in ["HR Manager", "Administrator"]):
        allowed_fields.append("ctc")
        allowed_fields.append("custom_medical_deduction")

    # Map frontend keys (custom_pan_number / custom_aadhar_number / custom_uhid_number) to actual DB column names
    _col_map = {}
    if "pan_number" in _emp_cols:
        _col_map["custom_pan_number"] = "pan_number"
    elif "custom_pan_number" in _emp_cols:
        allowed_fields.append("custom_pan_number")
    if "aadhar_number" in _emp_cols:
        _col_map["custom_aadhar_number"] = "aadhar_number"
    elif "custom_aadhar_number" in _emp_cols:
        allowed_fields.append("custom_aadhar_number")
    if "uhid_number" in _emp_cols:
        _col_map["custom_uhid_number"] = "uhid_number"
    elif "custom_uhid_number" in _emp_cols:
        allowed_fields.append("custom_uhid_number")

    # Handle employee code change
    if "employee_number" in data and data["employee_number"] != employee:
        new_code = data["employee_number"].strip()
        if not new_code:
            frappe.throw(_("Employee code cannot be empty"))
        if frappe.db.exists("Employee", new_code):
            frappe.throw(_("Employee code {0} already exists").format(new_code))
        other = frappe.db.exists("Employee", {"employee_number": new_code})
        if other and other != employee:
            frappe.throw(_("Employee code {0} is already used by {1}").format(new_code, other))
        frappe.rename_doc("Employee", employee, new_code, force=True)
        frappe.db.set_value("Employee", new_code, "employee_number", new_code)
        employee = new_code

    update = {}
    for k in allowed_fields:
        if k in data:
            val = data[k]
            if isinstance(val, str):
                val = val.strip()
            
            if val == "" or val is None:
                if k in ["ctc", "custom_medical_deduction"]:
                    update[k] = 0.0
                else:
                    update[k] = None
            else:
                update[k] = val
    # Remap frontend key to actual DB column
    for frontend_key, db_col in _col_map.items():
        if frontend_key in data:
            update[db_col] = data[frontend_key] or None
    if not update:
        return {"success": True, "message": _("No changes")}

    frappe.db.set_value("Employee", employee, update)

    # Update user full name if employee_name changed
    if "employee_name" in update:
        user = frappe.db.get_value("Employee", employee, "user_id")
        if user:
            frappe.db.set_value("User", user, "full_name", update["employee_name"])

    msg = _("Employee {0} updated successfully").format(employee)
    return {"success": True, "message": msg, "employee": employee}


@frappe.whitelist()
def get_employee_profile(employee):
    roles = frappe.get_roles(frappe.session.user)
    is_hr = any(r in roles for r in ["HR Manager", "HR User", "Administrator"])
    is_branch_manager = "Branch Manager" in roles

    is_supervisor = False
    if not is_hr and not is_branch_manager:
        _mgr = frappe.db.get_value("Employee", {"user_id": frappe.session.user}, "name")
        is_supervisor = bool(_mgr) and frappe.db.get_value("Employee", employee, "reports_to") == _mgr

    is_zone_staff = False
    if not is_hr and not is_branch_manager and not is_supervisor:
        from sahayog.api.attendance import _zone_scope_sols, _employee_in_zone_scope
        _zone_sols = _zone_scope_sols(frappe.session.user)
        is_zone_staff = _zone_sols is not None and _employee_in_zone_scope(employee, _zone_sols)

    if not is_hr and not is_branch_manager and not is_supervisor and not is_zone_staff:
        frappe.throw(_("Not authorized"), frappe.PermissionError)

    if is_branch_manager:
        emp_branch = frappe.db.get_value("Employee", employee, "sahayog_branch")
        mgr = frappe.db.get_value("Employee", {"user_id": frappe.session.user}, "sahayog_branch")
        if emp_branch != mgr:
            frappe.throw(_("Not authorized to view this employee"), frappe.PermissionError)

    _emp_cols = {r[0] for r in frappe.db.sql("SHOW COLUMNS FROM `tabEmployee`")}
    _profile_fields = [
        "name", "employee_number", "employee_name",
        "first_name", "middle_name", "last_name",
        "gender", "date_of_birth", "date_of_joining",
        "final_confirmation_date", "status", "relieving_date", "resignation_letter_date",
        "designation", "department", "employment_type", "branch", "sahayog_branch",
        "custom_zone", "custom_region", "custom_district",
        "cell_number", "personal_email", "permanent_address", "current_address",
        "bank_name", "bank_ac_no", "reports_to",
        "marital_status", "blood_group", "ctc",
        "custom_medical_deduction", "custom_resignation_letter", "default_shift", "custom_division",
        "company",
    ]
    for f in ("custom_pan_number", "pan_number", "custom_aadhar_number", "custom_uhid_number"):
        if f in _emp_cols:
            _profile_fields.append(f)

    e = frappe.db.get_value("Employee", employee, _profile_fields, as_dict=True)

    if not e:
        frappe.throw(_("Employee not found"))

    # Normalize field keys so frontend always reads custom_pan_number / custom_aadhar_number
    if "pan_number" in e and "custom_pan_number" not in e:
        e["custom_pan_number"] = e["pan_number"]
    if "aadhar_number" in e and "custom_aadhar_number" not in e:
        e["custom_aadhar_number"] = e["aadhar_number"]
    if "uhid_number" in e and "custom_uhid_number" not in e:
        e["custom_uhid_number"] = e["uhid_number"]

    # fetch reporting manager name
    if e.get("reports_to"):
        e["reports_to_name"] = frappe.db.get_value("Employee", e.reports_to, "employee_name") or e.reports_to

    # hide salary from HR User (only HR Manager sees it)
    if "HR Manager" not in roles and "Administrator" not in roles:
        e["ctc"] = None
        e["custom_medical_deduction"] = None

    return e


@frappe.whitelist()
def get_active_support_staff():
    return frappe.get_all(
        "Employee",
        filters={"custom_is_support_staff": 1, "status": "Active"},
        fields=["name", "employee_name", "designation", "branch"],
        order_by="employee_name"
    )


@frappe.whitelist()
def get_designations():
    return frappe.get_all("Designation", fields=["name"], order_by="name")

@frappe.whitelist()
def get_departments():
    return frappe.get_all("Department", fields=["name"], order_by="name")

@frappe.whitelist()
def get_divisions():
    return frappe.get_all("Division", fields=["name"], order_by="name")

def _zone_region_key(name, kind):
    import re
    s = (name or "").strip().upper()
    if kind == "region":
        if s == "HO" or "HEAD" in s:
            return "HEADOFFICE"
        m = re.search(r"REGION\s*-?\s*(\d+)", s)
        if m:
            return "REGION-" + m.group(1)
    else:
        m = re.search(r"ZONE\s*-?\s*(\d+)", s)
        if m:
            return "ZONE-" + m.group(1)
    return re.sub(r"[^A-Z0-9]", "", s)


def _dedupe_zone_region(doctype, kind):
    """Return one entry per normalized zone/region, with canonical display name."""
    records = frappe.get_all(doctype, fields=["name"], order_by="name")
    groups = {}
    for r in records:
        groups.setdefault(_zone_region_key(r.name, kind), []).append(r.name)

    result = []
    for key, names in groups.items():
        if key == "HEADOFFICE":
            display = "Head Office"
        elif key.startswith("ZONE-"):
            display = "Zone -" + key.split("-", 1)[1]
        elif key.startswith("REGION-"):
            display = "Region-" + key.split("-", 1)[1]
        else:
            display = names[0]
        value = next(
            (n for n in names if n.strip().upper() == display.strip().upper()),
            names[0],
        )
        result.append({"name": display, "value": value})

    result.sort(key=lambda x: x["name"])
    return result


@frappe.whitelist()
def get_zones():
    return _dedupe_zone_region("Zone", "zone")

@frappe.whitelist()
def get_regions():
    return _dedupe_zone_region("Region", "region")

@frappe.whitelist()
def get_shifts():
    return frappe.get_all("Shift Type", fields=["name"], order_by="name")

@frappe.whitelist()
def get_sahayog_branches():
    from sahayog.api.employee_creation import format_branch_display

    branches = frappe.get_all(
        "Sahayog Branch", fields=["name", "branch"], order_by="branch"
    )
    for b in branches:
        b["branch"] = format_branch_display(b.get("name"), b.get("branch"))
    return branches


@frappe.whitelist()
def get_districts():
    names = {d.upper(): d for d in frappe.get_all("District", pluck="name") if d and d.strip()}
    for (d,) in frappe.db.sql(
        "SELECT DISTINCT district FROM `tabSahayog Branch` "
        "WHERE district IS NOT NULL AND TRIM(district) != ''"
    ):
        if d and d.strip():
            names.setdefault(d.strip().upper(), d.strip())
    return [{"name": names[k], "value": names[k]} for k in sorted(names)]

@frappe.whitelist()
def get_employment_types():
    return frappe.get_all("Employment Type", fields=["name"], order_by="name")

@frappe.whitelist()
def get_all_sol_ids():
    return frappe.get_all("Sahayog Branch", fields=["sol_id"], order_by="sol_id", filters={"sol_id": ["is", "set"]})

@frappe.whitelist()
def get_branch_details(branch):
    if not branch: return {}
    return frappe.db.get_value("Sahayog Branch", branch, ["zone", "region", "district", "state", "sol_id"], as_dict=True)

@frappe.whitelist()
def get_branch_details_by_sol_id(sol_id):
    if not sol_id: return {}
    # Since SOL ID is the name of the 'Sahayog Branch' document:
    branch_doc = frappe.get_doc("Sahayog Branch", sol_id)
    return {
        "branch": branch_doc.branch,
        "zone": branch_doc.zone,
        "region": branch_doc.region,
        "district": branch_doc.district,
        "state": branch_doc.state
    }

@frappe.whitelist()
def get_employees_for_reporting():
    return frappe.get_all(
        "Employee",
        filters={"status": "Active"},
        fields=["name", "employee_name", "designation"],
        order_by="employee_name"
    )


@frappe.whitelist()
def get_logged_in_employee():
    if frappe.session.user == "Administrator":
        return {
            "employee_name": "ADMIN",
            "employee": "ADMIN",
            "reports_to": "ADMIN",
            "designation": "ADMIN",
            "branch": "ADMIN",
            "custom_zone": "ADMIN",
            "custom_region": "ADMIN",
            "custom_division": "ADMIN",
            "date_of_joining": "ADMIN",
            "cell_number": "ADMIN",
            "gender": "ADMIN"
        }

    employee = frappe.get_value(
        "Employee",
        {"user_id": frappe.session.user},
        [
            "employee_name",
            "employee",  # employee code
            "reports_to",
            "designation",
            "branch",
            "custom_zone",
            "custom_region",
            "custom_division",
            "date_of_joining",
            "cell_number",
            "gender"
        ],
        as_dict=True
    )

    if not employee:
        return {}

    # If reports_to is set (it should be an employee ID), fetch its employee_name
    if employee.get("reports_to"):
        reports_to_name = frappe.get_value(
            "Employee",
            employee["reports_to"],
            "employee_name"
        )
        employee["reports_to"] = reports_to_name or employee["reports_to"]

    return employee


@frappe.whitelist()
def get_user_tickets():
    tickets = frappe.get_all(
        "Sahayog Ticket",
        filters={"owner": frappe.session.user},
        fields=["name", "status", "priority", "creation","branch_name","employee_name","region","call_log_date","ticket_type","description"],
        order_by="creation desc"
    )
    return tickets
