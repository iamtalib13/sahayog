import re

import frappe
from frappe import _
from erpnext.stock.report.stock_balance.stock_balance import execute

@frappe.whitelist()
def get_csrf_token():
    """Return (and create if needed) the CSRF token for the current session."""
    return frappe.sessions.get_csrf_token()


# sahayog/procurement/api/stock_balance_ledger.get_stock_balance_data
@frappe.whitelist(allow_guest=True)
def get_stock_balance_data(company=None, from_date=None, to_date=None, item_code=None, warehouse=None):

    """
    API to fetch Stock Balance Report records using Frappe's own report logic
    """

    # Convert to frappe._dict
    filters = frappe._dict({
        "company": company or frappe.defaults.get_user_default("Company"),
        "from_date": from_date or frappe.utils.add_days(frappe.utils.today(), -30),
        "to_date": to_date or frappe.utils.today()
    })

    if item_code:
        filters["item_code"] = item_code
    if warehouse:
        filters["warehouse"] = warehouse

    try:
        _, data = execute(filters)
        return {
            "status": "success",
            "total_records": len(data),
            "data": data
        }

    except Exception as e:
        frappe.log_error(frappe.get_traceback(), "Stock Balance API Error")
        return {
            "status": "error",
            "message": str(e)
        }


# api:/api/method/sahayog.procurement.api.stock_balance_ledger.get_asset_combine_data
@frappe.whitelist(allow_guest=True)
def get_asset_combine_data(asset_name=None, asset_category=None, status=None, item_code=None, location=None,
                       asset=None, movement_type=None, from_date=None, to_date=None):
    """
    Combined API:
    Assets WITHOUT movement -> shown in asset list
    Assets WITH movement:
        - If latest movement.source_location is NULL -> show asset
        - If latest movement.source_location NOT NULL -> hide asset
    """

    # ======================================================
    # 1. ASSET LIST SECTION
    # ======================================================
    asset_filters = {}

    if asset_name:
        asset_filters["asset_name"] = ["like", f"%{asset_name}%"]

    if asset_category:
        asset_filters["asset_category"] = asset_category

    if status:
        asset_filters["status"] = status

    if item_code:
        asset_filters["item_code"] = item_code

    if location:
        asset_filters["location"] = location

    all_assets = frappe.get_all(
        "Asset",
        filters=asset_filters,
        fields=[
            "name",
            "asset_name",
            "item_name",
            "item_code",
            "asset_category",
            "location",
            "custodian",
            "status",
        ],
        order_by="modified desc"
    )

    # ======================================================
    # 2. ASSET MOVEMENT SECTION
    # ======================================================
    movement_filters = {}

    if movement_type:
        movement_filters["purpose"] = movement_type

    if from_date and to_date:
        movement_filters["transaction_date"] = ["between", [from_date, to_date]]
    elif from_date:
        movement_filters["transaction_date"] = [">=", from_date]
    elif to_date:
        movement_filters["transaction_date"] = ["<=", to_date]

    parent_records = frappe.get_all(
        "Asset Movement",
        filters=movement_filters,
        fields=[
            "name",
            "company",
            "purpose",
            "transaction_date",
            "reference_doctype",
            "reference_name",
            "modified"
        ],
        order_by="transaction_date desc"
    )

    movement_data = []

    for mv in parent_records:
        child_filters = {"parent": mv.name}
        if asset:
            child_filters["asset"] = asset

        children = frappe.get_all(
            "Asset Movement Item",
            filters=child_filters,
            fields=[
                "asset",
                "asset_name",
                "source_location",
                "target_location",
                "from_employee",
                "to_employee"
            ]
        )

        for c in children:
            movement_data.append({
                "movement_id": mv.name,
                "company": mv.company,
                "purpose": mv.purpose,
                "transaction_date": mv.transaction_date,
                "reference_doctype": mv.reference_doctype,
                "reference_name": mv.reference_name,
                "modified": mv.modified,

                # child data
                "asset": c.asset,
                "asset_name": c.asset_name,
                "source_location": c.source_location,
                "target_location": c.target_location,
                "from_employee": c.from_employee,
                "to_employee": c.to_employee
            })

    # ======================================================
    # 3. NEW FILTER LOGIC FOR ASSETS
    # ======================================================

    # Build dictionary: latest movement per asset
    latest_movement = {}

    for row in movement_data:
        asset_id = row["asset"]

        # First occurrence OR newer date? then update
        if asset_id not in latest_movement or \
           row["transaction_date"] > latest_movement[asset_id]["transaction_date"]:
            latest_movement[asset_id] = row

    # Apply new business rule
    filtered_assets = []

    for a in all_assets:

        # CASE 1: asset has no movement → keep it
        if a.name not in latest_movement:
            filtered_assets.append(a)
            continue

        # CASE 2: has movement → check latest record
        mv = latest_movement[a.name]

        # RULE:
        # If latest movement has source_location = NULL → KEEP
        # Else → hide (do not append)
        if mv.get("source_location") is None:
            filtered_assets.append(a)

    # ======================================================
    # 4. FINAL RESPONSE
    # ======================================================
    return {
        "status": "success",
        "asset_count": len(filtered_assets),
        "assets": filtered_assets,

        "movement_count": len(movement_data),
        "movements": movement_data
    }



@frappe.whitelist()
def ensure_locations_exist(locations):
    if isinstance(locations, str):
        locations = frappe.parse_json(locations)
    
    for loc in locations:
        if not loc:
            continue
            
        loc = str(loc).strip()
        if not frappe.db.exists("Location", loc):
            try:
                # Create Location with SOL ID as both name and location_name
                loc_doc = frappe.new_doc("Location")
                loc_doc.name = loc
                loc_doc.location_name = loc
                loc_doc.is_group = 0
                loc_doc.insert(ignore_permissions=True)
                frappe.db.commit()
                print(f"Created missing location: {loc}")
            except Exception:
                # Fallback
                try:
                    frappe.db.sql("""INSERT INTO `tabLocation` (name, location_name, is_group, docstatus) 
                                  VALUES (%s, %s, 0, 0)""", (loc, loc))
                    frappe.db.commit()
                except Exception:
                    pass

@frappe.whitelist()
def create_asset_movement_from_emmr(emmr, assets):
    if not assets:
        frappe.throw(_("No assets selected"))

    assets = frappe.parse_json(assets)
    emmr_doc = frappe.get_doc("Employee Material Request", emmr)

    # -------------------------------------------------
    # Prevent duplicate Asset Movement
    # -------------------------------------------------
    existing = frappe.db.exists(
        "Asset Movement",
        {
            "custom_reference_doctype": "Employee Material Request",
            "custom_reference_name": emmr_doc.name,
            "docstatus": ["!=", 2],
        }
    )

    # if existing:
    #     frappe.throw(_("Asset Movement already exists for this request"))

    # -------------------------------------------------
    # Create Asset Movement
    # -------------------------------------------------
    am = frappe.new_doc("Asset Movement")
    am.company = emmr_doc.company
    am.transaction_date = date.today().strftime("%Y-%m-%d")
    am.purpose = "Issue"
    am.custom_reference_doctype = "Employee Material Request"
    am.custom_reference_name = emmr_doc.name

# Child table (MANDATORY employee)
    for row in assets:
        source_loc = row.get("location")
        from_emp = row.get("custodian")
        to_emp = row.get("employee")
        target_loc = row.get("target_location") or emmr_doc.target_location

        print(target_loc)

        # 1. Clean Asset: Clear composite flag and prepare for movement
        asset_name = row["asset"]
        frappe.db.sql("""UPDATE `tabAsset` SET is_composite_asset=0, booked_fixed_asset=1 WHERE name=%s""", asset_name)

        am.append(
            "assets", {
                "asset": asset_name,
                "source_location": source_loc,
                "target_location": target_loc,
                "from_employee": from_emp,
                "to_employee": to_emp,
            })
    am.insert(ignore_permissions=True)
    am.submit()

    # 2. FINAL FORCE UPDATE: Override all standard status logic
    for row in assets:
        source_loc = row.get("location")
        from_emp = row.get("custodian")
        
        # Determine target values
        if not source_loc and not from_emp:
            t_state, t_status = "Available", "Available"
        else:
            t_state, t_status = "Assign", "Issue"

        # Force docstatus=1 to ensure get_status() does not return Work In Progress/Draft
        # Force is_composite_asset=0 to bypass capitalization logic
        frappe.db.sql("""UPDATE `tabAsset` 
                      SET workflow_state=%s, status=%s, docstatus=1, is_composite_asset=0 
                      WHERE name=%s""", (t_state, t_status, row["asset"]))
    
    frappe.db.commit()
    am.submit()

    # 2. FINAL Force Sync: Set Available/Available or Assign/Issue
    for row in assets:
        source_loc = row.get("location")
        from_emp = row.get("custodian")
        to_emp = row.get("employee")

        # 1. Clean Asset: Clear composite flag and prepare for movement
        asset_name = row["asset"]
        frappe.db.sql("""UPDATE `tabAsset` SET is_composite_asset=0, booked_fixed_asset=1 WHERE name=%s""", asset_name)

        am.append(
            "assets", {
                "asset": asset_name,
                "source_location": source_loc,
                "from_employee": from_emp,
                "to_employee": to_emp,
            })
    for row in assets:
        source_loc = row.get("location")
        from_emp = row.get("custodian")
        to_emp = row.get("employee")

        # 1. Clean Asset: Clear composite flag and prepare for movement
        asset_name = row["asset"]
        frappe.db.sql("""UPDATE `tabAsset` SET is_composite_asset=0, booked_fixed_asset=1 WHERE name=%s""", asset_name)

        am.append(
            "assets", {
                "asset": asset_name,
                "source_location": source_loc,
                "from_employee": from_emp,
                "to_employee": to_emp,
            })
    for row in assets:
        source_loc = row.get("location")
        from_emp = row.get("custodian")
        to_emp = row.get("employee")

        # 1. Clean Asset: Clear composite flag and prepare for movement
        asset_name = row["asset"]
        frappe.db.sql("""UPDATE `tabAsset` SET is_composite_asset=0, booked_fixed_asset=1 WHERE name=%s""", asset_name)

        am.append(
            "assets", {
                "asset": asset_name,
                "source_location": source_loc,
                "from_employee": from_emp,
                "to_employee": to_emp,
            })
    return am.name

@frappe.whitelist()
def get_emr_list(limit=20, start=0, search_text=None, status=None, department=None, employee=None, start_date=None, end_date=None, request=None):
    from sahayog.permissions import get_employee_material_request_permission
    perm_cond = get_employee_material_request_permission(frappe.session.user)
    
    conditions = []
    if perm_cond:
        conditions.append(perm_cond.replace("`tabEmployee Material Request`", "emr"))
        
    if search_text:
        conditions.append(f"emr.name LIKE '%%{search_text}%%'")
        
    if request:
        conditions.append(f"emr.name = '{request}'")
        
    if status:
        conditions.append(f"emr.status = '{status}'")
        
    if department:
        conditions.append(f"emr.department = '{department}'")
        
    if employee:
        conditions.append(f"emr.employee = '{employee}'")
        
    if start_date:
        conditions.append(f"emr.creation >= '{start_date} 00:00:00'")
        
    if end_date:
        conditions.append(f"emr.creation <= '{end_date} 23:59:59'")
        
    where_clause = " WHERE " + " AND ".join(conditions) if conditions else ""
    
    query = f"""
        SELECT emr.*, emp.employee_name
        FROM `tabEmployee Material Request` emr
        LEFT JOIN `tabEmployee` emp ON emp.name = emr.employee
        {where_clause}
        ORDER BY emr.creation DESC
        LIMIT {int(limit)} OFFSET {int(start)}
    """
    data = frappe.db.sql(query, as_dict=True)
    
    # Get total count with the same logic
    count_query = f"SELECT COUNT(*) FROM `tabEmployee Material Request` emr {where_clause}"
    total_count = frappe.db.sql(count_query)[0][0]

    for row in data:
        row["items"] = frappe.get_all(
            "Material Request Items",
            filters={"parent": row.name},
            fields=["name", "status", "item_code", "quantity", "item_category", "description"]
        )

    return {"data": data, "total": total_count}

@frappe.whitelist()
def get_asset_list(limit=20, start=0, search_text=None):
    """
    Fetch Assets joined with Employee Name for Custodian
    """
    conditions = []
    values = {}

    if search_text:
        conditions.append("(ast.name LIKE %(search)s OR ast.asset_name LIKE %(search)s OR ast.serial_no LIKE %(search)s OR ast.location LIKE %(search)s OR sb.branch LIKE %(search)s OR ast.status LIKE %(search)s OR emp.employee_name LIKE %(search)s)")
        values["search"] = f"%{search_text}%"

    where_clause = "WHERE " + " AND ".join(conditions) if conditions else ""
    
    # Get total count
    total_count = frappe.db.sql(f"""
        SELECT COUNT(*) 
        FROM `tabAsset` ast
        LEFT JOIN `tabEmployee` emp ON emp.name = ast.custodian
        LEFT JOIN `tabSahayog Branch` sb ON sb.name = ast.location
        {where_clause}
    """, values)[0][0]

    # Get data
    data = frappe.db.sql(f"""
        SELECT 
            ast.*, 
            emp.employee_name as custodian_name,
            sb.branch as location_name
        FROM `tabAsset` ast
        LEFT JOIN `tabEmployee` emp ON emp.name = ast.custodian
        LEFT JOIN `tabSahayog Branch` sb ON sb.name = ast.location
        {where_clause}
        ORDER BY ast.creation DESC
        LIMIT %(limit)s OFFSET %(offset)s
    """, {**values, "limit": int(limit), "offset": int(start)}, as_dict=True)

    return {
        "data": data,
        "total": total_count
    }

@frappe.whitelist()
def get_serial_no_list(limit=20, start=0, search_text=None):
    """
    Fetch Serial Nos with configuration count
    """
    conditions = []
    values = {}

    if search_text:
        conditions.append("(sn.name LIKE %(search)s OR sn.item_code LIKE %(search)s OR sn.serial_no LIKE %(search)s)")
        values["search"] = f"%{search_text}%"

    where_clause = "WHERE " + " AND ".join(conditions) if conditions else ""

    total_count = frappe.db.sql(f"SELECT COUNT(*) FROM `tabSerial No` sn {where_clause}", values)[0][0]

    config_count_sql = (
        "(SELECT COUNT(*) FROM `tabSahayog Serial Configuration` WHERE parent = sn.name) as config_count"
        if frappe.db.table_exists("Sahayog Serial Configuration")
        else "0 as config_count"
    )
    data = frappe.db.sql(f"""
        SELECT
            sn.*,
            {config_count_sql}
        FROM `tabSerial No` sn
        {where_clause}
        ORDER BY sn.creation DESC
        LIMIT %(limit)s OFFSET %(offset)s
    """, {**values, "limit": int(limit), "offset": int(start)}, as_dict=True)

    return {
        "data": data,
        "total": total_count
    }

@frappe.whitelist()
def get_serial_no_list(limit=20, start=0, search_text=None):
    """
    Fetch Serial Nos with configuration count
    """
    conditions = []
    values = {}

    if search_text:
        conditions.append("(sn.name LIKE %(search)s OR sn.item_code LIKE %(search)s OR sn.serial_no LIKE %(search)s)")
        values["search"] = f"%{search_text}%"

    where_clause = "WHERE " + " AND ".join(conditions) if conditions else ""

    total_count = frappe.db.sql(f"SELECT COUNT(*) FROM `tabSerial No` sn {where_clause}", values)[0][0]

    config_count_sql = (
        "(SELECT COUNT(*) FROM `tabSahayog Serial Configuration` WHERE parent = sn.name) as config_count"
        if frappe.db.table_exists("Sahayog Serial Configuration")
        else "0 as config_count"
    )
    data = frappe.db.sql(f"""
        SELECT
            sn.*,
            {config_count_sql}
        FROM `tabSerial No` sn
        {where_clause}
        ORDER BY sn.creation DESC
        LIMIT %(limit)s OFFSET %(offset)s
    """, {**values, "limit": int(limit), "offset": int(start)}, as_dict=True)

    return {
        "data": data,
        "total": total_count
    }

@frappe.whitelist()
def get_serial_no_by_item():
    """
    Fetch Serial Nos grouped by item_code with count
    """
    data = frappe.db.sql("""
        SELECT
            item_code,
            COUNT(*) as count
        FROM `tabSerial No`
        GROUP BY item_code
        ORDER BY item_code ASC
    """, as_dict=True)

    total = sum(row.count for row in data)

    return {
        "data": data,
        "total": total
    }

@frappe.whitelist()
def get_movement_list(limit=20, start=0, search_text=None):
    """
    Fetch Asset Movements joined with first child item fields
    """
    conditions = []
    values = {}

    if search_text:
        conditions.append("(am.name LIKE %(search)s OR am.purpose LIKE %(search)s OR ami.source_location LIKE %(search)s OR ami.to_employee LIKE %(search)s)")
        values["search"] = f"%{search_text}%"

    where_clause = "WHERE " + " AND ".join(conditions) if conditions else ""
    
    # Get total count (using distinct parent because of join)
    total_count = frappe.db.sql("""
        SELECT COUNT(DISTINCT am.name)
        FROM `tabAsset Movement` am
        LEFT JOIN `tabAsset Movement Item` ami ON ami.parent = am.name
        {where_clause}
    """.format(where_clause=where_clause), values)[0][0]

    # Get data - using a subquery to get only the first child row per parent
    data = frappe.db.sql("""
        SELECT
            am.name,
            am.purpose,
            am.transaction_date,
            am.docstatus,
            am.company,
            am.creation,
            ami.source_location,
            ami.to_employee,
            emp.employee_name as custodian_name
        FROM `tabAsset Movement` am
        LEFT JOIN (
            SELECT parent, source_location, to_employee,
                   ROW_NUMBER() OVER (PARTITION BY parent ORDER BY name ASC) as rn
            FROM `tabAsset Movement Item`
        ) ami ON ami.parent = am.name AND ami.rn = 1
        LEFT JOIN `tabEmployee` emp ON emp.name = ami.to_employee
        {where_clause}
        ORDER BY am.creation DESC
        LIMIT %(limit)s OFFSET %(offset)s
    """.format(where_clause=where_clause), {**values, "limit": int(limit), "offset": int(start)}, as_dict=True)

    return {
        "data": data,
        "total": total_count
    }


def _name_key(value):
    return re.sub(r"[^A-Z0-9]", "", (value or "").upper())


def get_user_division_warehouse(user=None):
    """
    Resolve the warehouse of a non-admin user's Employee division
    (`custom_division` / `sub_department`), e.g. division JLL -> warehouse "Gondia JLL"
    for branch GONDIA HO.

    Division takes precedence over the Sahayog Settings warehouse.
    Returns the warehouse name, or None when no division warehouse applies.
    """
    if not user:
        user = frappe.session.user

    if user == "Administrator" or "Administrator" in frappe.get_roles(user):
        return None

    emp = frappe.db.get_value(
        "Employee",
        {"user_id": user},
        ["branch", "custom_division", "sub_department"],
        as_dict=True,
    )
    if not emp:
        return None

    division = (emp.custom_division or emp.sub_department or "").strip()
    if not division:
        return None

    warehouses = frappe.get_all(
        "Warehouse",
        filters={"is_group": 0, "name": ("like", "%{0}%".format(division))},
        pluck="name",
    )
    if not warehouses:
        return None

    branch_key = _name_key(emp.branch)
    matches = []
    for wh in warehouses:
        base = wh
        if base[:9].lower() == "branch - ":
            base = base[9:]
        base = re.sub(re.escape(division), "", base, flags=re.IGNORECASE).strip()
        base_key = _name_key(base)
        if not base_key or not branch_key:
            continue
        if base_key == branch_key:
            score = 0
        elif branch_key.startswith(base_key):
            score = 1
        elif base_key.startswith(branch_key):
            score = 2
        else:
            continue
        if not wh.upper().endswith(division.upper()):
            score += 10
        if wh[:9].lower() == "branch - ":
            score += 5
        matches.append((score, len(wh), wh))

    if not matches:
        return None
    matches.sort()
    return matches[0][2]


@frappe.whitelist()
def get_branch_stock(warehouse=None, limit=20, start=0, search_text=None, filter_type=None, item_code=None, warehouse_filter=None):
    """
    API to fetch Branch Stock data (reusing report logic)
    """
    from sahayog.procurement.report.branch_stock.branch_stock import execute

    user = frappe.session.user
    user_warehouse = None

    # 1. Get assigned warehouse from settings
    assigned_warehouse = frappe.db.get_value(
        "Default Warehouse",
        {"parent": "Sahayog Settings", "parenttype": "Sahayog Settings", "user_id": user},
        "warehouse"
    )
    
    # 2. Get sol_id from Employee as fallback
    sol_id = frappe.db.get_value("Employee", {"user_id": user}, "sol_id")

    filters = {}
    if warehouse_filter:
        filters["warehouse"] = warehouse_filter
    elif warehouse:
        filters["warehouse"] = warehouse
    
    if item_code:
        filters["item_code"] = item_code

    _, data = execute(filters)

    # Determine user_warehouse with fallback logic
    # Division warehouse (e.g. JLL) wins over the Sahayog Settings warehouse
    division_warehouse = get_user_division_warehouse(user)
    if division_warehouse:
        user_warehouse = division_warehouse
    elif assigned_warehouse:
        # Check if the assigned warehouse exists in the data
        has_match = any(row.get("warehouse") == assigned_warehouse for row in data)
        if has_match:
            user_warehouse = assigned_warehouse
        elif sol_id:
            # Fallback if settings warehouse doesn't match actual data
            user_warehouse = sol_id
    else:
        user_warehouse = sol_id

    # Apply My Stock / Other Stock filtering
    if filter_type == "My Stock" and user_warehouse:
        data = [row for row in data if row.get("warehouse") == user_warehouse]
    elif filter_type == "Other Stock" and user_warehouse:
        data = [row for row in data if row.get("warehouse") != user_warehouse]

    if search_text:
        terms = search_text.lower().split()
        # Fetch all branches for mapping
        branches = frappe.get_all("Sahayog Branch", fields=["name", "branch"])
        branch_map = {b.name: b.branch.lower() for b in branches if b.branch}

        filtered_data = []
        for row in data:
            match_all = True
            for term in terms:
                found_term = (
                    term in str(row.get("item_code", "")).lower() or 
                    term in str(row.get("item_name", "")).lower() or 
                    term in str(row.get("warehouse", "")).lower() or
                    (branch_map.get(row.get("warehouse"), "") and term in branch_map.get(row.get("warehouse", "")))
                )
                if not found_term:
                    match_all = False
                    break
            if match_all:
                filtered_data.append(row)
        data = filtered_data
        
    total_count = len(data)
    
    # Apply manual pagination since execute returns all
    start = int(start)
    limit = int(limit)
    paginated_data = data[start:start+limit]
    
    return {
        "data": paginated_data,
        "total": total_count
    }


@frappe.whitelist()
def get_user_branch_warehouse(user=None):
    """
    Get the warehouse linked to the branch of the specified user or current session user.
    Checks the Employee division (e.g. JLL) first, then Sahayog Settings,
    then falls back to sol_id from Employee
    """
    if not user:
        user = frappe.session.user

    # 1. Division warehouse (e.g. JLL -> "Gondia JLL") takes precedence
    division_warehouse = get_user_division_warehouse(user)
    if division_warehouse:
        return {
            "warehouse": division_warehouse,
            "branch": division_warehouse,
        }

    # 2. Check Sahayog Settings (Default Warehouse table)
    try:
        # Fetching directly from the child table for better performance
        assigned_warehouse = frappe.db.get_value(
            "Default Warehouse",
            {"parent": "Sahayog Settings", "parenttype": "Sahayog Settings", "user_id": user},
            "warehouse"
        )
        if assigned_warehouse:
            return {
                "warehouse": assigned_warehouse,
                "branch": assigned_warehouse
            }
    except Exception as e:
        frappe.log_error(f"Error in get_user_branch_warehouse (Sahayog Settings): {str(e)}")

    # 3. Fallback to sol_id from Employee (matches Branch Stock report logic)
    sol_id = frappe.db.get_value("Employee", {"user_id": user}, "sol_id")

    if not sol_id:
        return {"warehouse": None, "branch": None}

    return {
        "warehouse": sol_id,
        "branch": sol_id
    }


@frappe.whitelist()
def get_item_quantities_for_warehouse(warehouse=None):
    """
    Get actual quantity for all items in a specific warehouse (like Branch Stock report)
    Returns dict: {item_code: qty}
    """
    if not warehouse:
        return {}
    
    # Get quantities from Bin - same logic as Branch Stock report
    bins = frappe.db.sql("""
        SELECT item_code, SUM(actual_qty) as qty
        FROM `tabBin`
        WHERE warehouse = %s
        GROUP BY item_code
    """, (warehouse,), as_dict=True)
    
    return {bin.item_code: bin.qty for bin in bins}

@frappe.whitelist()
def create_material_issue(items, warehouse):
    """
    Create and submit a Stock Entry of type 'Material Issue'
    """
    if not items:
        frappe.throw(_("No items provided for Material Issue"))
    if not warehouse:
        frappe.throw(_("No warehouse specified for Material Issue"))

    items = frappe.parse_json(items)
    
    se = frappe.new_doc("Stock Entry")
    se.stock_entry_type = "Material Issue"
    
    # Strictly get company from the specific Warehouse
    company = frappe.db.get_value("Warehouse", warehouse, "company")
    
    if not company:
        # Fallback to user default if warehouse record doesn't specify company
        company = frappe.defaults.get_user_default("Company")
        
    if not company:
        frappe.throw(_("Could not determine Company for Warehouse {0}. Please ensure the Warehouse has a Company assigned.").format(warehouse))
    
    se.company = company
    se.from_warehouse = warehouse
    
    for item in items:
        se.append("items", {
            "item_code": item.get("item_code"),
            "qty": item.get("use_qty"),
            "s_warehouse": warehouse,
            "uom": item.get("stock_uom") or item.get("uom") or frappe.db.get_value("Item", item.get("item_code"), "stock_uom")
        })
    
    se.insert()
    se.submit()
    return se.name

@frappe.whitelist()
def get_user_inventory_type():
    """
    Fetch the inventory_type for the current user from Sahayog Settings (wh_dept_map table).
    This bypasses the need for full permission to the Sahayog Settings DocType.
    """
    user = frappe.session.user
    
    # Get the child table entries from Sahayog Settings
    # Using frappe.get_doc("Sahayog Settings") directly as it's a Single DocType
    try:
        settings = frappe.get_doc("Sahayog Settings")
        for row in settings.wh_dept_map:
            if row.user_id == user:
                return row.inventory_type
    except Exception as e:
        frappe.log_error(f"Error in get_user_inventory_type: {str(e)}")
    
    return None

@frappe.whitelist()
def get_invoice_numbers():
    return [r.custom_invoice_number for r in frappe.get_all('Purchase Receipt', filters={'docstatus': 1, 'custom_invoice_number': ['is', 'set']}, fields=['custom_invoice_number'], distinct=True)]

    """
    Fetch the inventory_type for the current user from Sahayog Settings (wh_dept_map table).
    This bypasses the need for full permission to the Sahayog Settings DocType.
    """
    user = frappe.session.user
    
    # Get the child table entries from Sahayog Settings
    # Using frappe.get_doc("Sahayog Settings") directly as it's a Single DocType
    try:
        settings = frappe.get_doc("Sahayog Settings")
        for row in settings.wh_dept_map:
            if row.user_id == user:
                return row.inventory_type
    except Exception as e:
        frappe.log_error(f"Error in get_user_inventory_type: {str(e)}")
    
    return None

@frappe.whitelist()
def get_wh_dept_map(limit=None, start=None, search_text=None):
    """
    Fetch the wh_dept_map child table from Sahayog Settings.
    """
    if "Administrator" not in frappe.get_roles():
        frappe.throw("Not permitted", frappe.PermissionError)
        
    try:
        # Fetching directly from the child table doctype bypassing Sahayog Settings permissions
        data = frappe.get_all(
            "Default Warehouse",
            filters={"parent": "Sahayog Settings", "parenttype": "Sahayog Settings"},
            fields=["user_id", "warehouse", "inventory_type", "dfault", "name"]
        )
        
        # Apply search_text filtering
        if search_text:
            terms = search_text.lower().split()
            filtered_data = []
            for row in data:
                match_all = True
                for term in terms:
                    found_term = (
                        term in str(row.get("user_id", "")).lower() or 
                        term in str(row.get("warehouse", "")).lower() or 
                        term in str(row.get("inventory_type", "")).lower()
                    )
                    if not found_term:
                        match_all = False
                        break
                if match_all:
                    filtered_data.append(row)
            data = filtered_data
            
        total_count = len(data)
        
        # Apply pagination if limit/start are provided
        if limit is not None and start is not None:
            start = int(start)
            limit = int(limit)
            data = data[start:start+limit]
            
        return {
            "data": data,
            "total": total_count
        }
    except Exception as e:
        frappe.log_error(f"Error in get_wh_dept_map: {str(e)}")
        return {"data": [], "total": 0}

@frappe.whitelist()
def add_wh_dept_entry(user_id, warehouse, inventory_type, dfault=0):
    """
    Add a new entry to the wh_dept_map child table in Sahayog Settings.
    """
    if "Administrator" not in frappe.get_roles():
        frappe.throw("Not permitted", frappe.PermissionError)
        
    try:
        settings = frappe.get_doc("Sahayog Settings")
        settings.append("wh_dept_map", {
            "user_id": user_id,
            "warehouse": warehouse,
            "inventory_type": inventory_type,
            "dfault": dfault
        })
        settings.save(ignore_permissions=True)
        return {"status": "success", "message": "Entry added successfully"}
    except Exception as e:
        frappe.log_error(f"Error in add_wh_dept_entry: {str(e)}")
        frappe.throw(str(e))

@frappe.whitelist()
def update_wh_dept_entry(name, user_id, warehouse, inventory_type, dfault=0):
    """
    Update an existing entry in the wh_dept_map child table.
    """
    if "Administrator" not in frappe.get_roles():
        frappe.throw("Not permitted", frappe.PermissionError)
        
    try:
        settings = frappe.get_doc("Sahayog Settings")
        found = False
        for row in settings.wh_dept_map:
            if row.name == name:
                row.user_id = user_id
                row.warehouse = warehouse
                row.inventory_type = inventory_type
                row.dfault = dfault
                found = True
                break
        
        if not found:
            frappe.throw(f"Entry {name} not found")
            
        settings.save(ignore_permissions=True)
        return {"status": "success", "message": "Entry updated successfully"}
    except Exception as e:
        frappe.log_error(f"Error in update_wh_dept_entry: {str(e)}")
        frappe.throw(str(e))

@frappe.whitelist()
def delete_wh_dept_entry(name):
    """
    Delete an entry from the wh_dept_map child table.
    """
    if "Administrator" not in frappe.get_roles():
        frappe.throw("Not permitted", frappe.PermissionError)
        
    try:
        settings = frappe.get_doc("Sahayog Settings")
        new_map = []
        found = False
        for row in settings.wh_dept_map:
            if row.name == name:
                found = True
                continue
            new_map.append(row)
        
        if not found:
            frappe.throw(f"Entry {name} not found")
            
        settings.wh_dept_map = new_map
        settings.save(ignore_permissions=True)
        return {"status": "success", "message": "Entry deleted successfully"}
    except Exception as e:
        frappe.log_error(f"Error in delete_wh_dept_entry: {str(e)}")
        frappe.throw(str(e))

@frappe.whitelist()
def get_available_stock_batches(item_code, warehouse):
    """
    Returns available (not yet consumed) inward stock rates for an item in a warehouse, oldest first (FIFO).
    Uses Stock Ledger Entry FIFO layers so consumed rates are excluded.
    """
    sles = frappe.db.sql("""
        SELECT actual_qty, valuation_rate, stock_value_difference, posting_datetime
        FROM `tabStock Ledger Entry`
        WHERE item_code = %(item_code)s
          AND warehouse = %(warehouse)s
          AND is_cancelled = 0
        ORDER BY posting_datetime ASC, creation ASC
    """, {"item_code": item_code, "warehouse": warehouse}, as_dict=True)

    fifo_layers = []  # [{rate, qty, posting_date}]
    for sle in sles:
        qty = float(sle.actual_qty or 0)
        if qty > 0:
            incoming_rate = float(sle.valuation_rate or 0)
            if sle.stock_value_difference and qty:
                incoming_rate = float(sle.stock_value_difference) / qty
            fifo_layers.append({
                "rate": incoming_rate,
                "qty": qty,
                "posting_date": sle.posting_datetime,
            })
        elif qty < 0:
            remaining = abs(qty)
            while remaining > 0 and fifo_layers:
                layer = fifo_layers[0]
                if layer["qty"] <= remaining:
                    remaining -= layer["qty"]
                    fifo_layers.pop(0)
                else:
                    layer["qty"] -= remaining
                    remaining = 0

    # Group by rate (preserve FIFO order)
    grouped = []
    for layer in fifo_layers:
        rate = layer["rate"]
        if not grouped or abs(grouped[-1]["rate"] - rate) > 0.0001:
            grouped.append({"rate": rate, "qty": layer["qty"], "posting_date": layer["posting_date"]})
        else:
            grouped[-1]["qty"] += layer["qty"]

    return [g for g in grouped if g["qty"] > 0]

@frappe.whitelist()
def get_warehouse_company(warehouse):
    """
    Returns the company linked to a specific warehouse.
    """
    if not warehouse:
        return None
    return frappe.db.get_value("Warehouse", warehouse, "company")

@frappe.whitelist()
def create_warehouse_if_not_exists(branch_id):
    """
    Check if a warehouse exists for the given branch ID.
    If not, create it with branch_id as name and category 'Branch'.
    """
    # Check if a warehouse already exists with this name (branch_id)
    existing = frappe.db.get_value("Warehouse", {"name": branch_id}, "name")
    if existing:
        return existing

    # Get branch details
    branch_doc = frappe.get_doc("Sahayog Branch", branch_id)
    
    # Create the warehouse
    new_wh = frappe.get_doc({
        "doctype": "Warehouse",
        "warehouse_name": branch_id,
        "custom_warehouse_category": "Branch", 
        "is_group": 0,
        "company": frappe.defaults.get_global_default("company") or frappe.get_all("Company")[0].name
    })
    new_wh.insert(ignore_permissions=True)
    return new_wh.name

@frappe.whitelist()
def get_invoice_by_serial_no(serial_no):
    if not serial_no:
        return ""
    
    # 1. Get the bundle that contains this serial no
    bundle = frappe.db.get_value("Serial and Batch Entry", {"serial_no": serial_no}, "parent")
    if not bundle:
        return ""
        
    # 2. Get the Purchase Receipt linked to this bundle
    pr_name = frappe.db.get_value("Purchase Receipt Item", {"serial_and_batch_bundle": bundle}, "parent")
    if not pr_name:
        return ""
        
    # 3. Get the invoice number from the PR
    invoice_number = frappe.db.get_value("Purchase Receipt", pr_name, "custom_invoice_number")
    
    return invoice_number or ""

@frappe.whitelist()
def get_item_rates_from_invoice(invoice_number):
    if not invoice_number:
        return {}
    
    # Get all PRs with this invoice
    prs = frappe.get_all("Purchase Receipt", filters={"custom_invoice_number": invoice_number, "docstatus": 1}, pluck="name")
    if not prs:
        return {}
        
    # Get rates from items
    items = frappe.get_all("Purchase Receipt Item", 
                           filters={"parent": ["in", prs]}, 
                           fields=["item_code", "net_rate"])
    
    # Map item_code to rate (taking the last found rate if multiple PRs)
    rates = {i.item_code: i.net_rate for i in items}
    return rates

@frappe.whitelist()
def get_serial_nos_by_invoice(invoice_number):
    if not invoice_number:
        return []
    
    # 1. Get all Purchase Receipts with this invoice number
    prs = frappe.get_all("Purchase Receipt", filters={"custom_invoice_number": invoice_number, "docstatus": 1}, pluck="name")
    if not prs:
        return []
        
    # 2. Get all Serial and Batch Bundles linked to these PRs
    bundles = frappe.get_all("Purchase Receipt Item", filters={"parent": ["in", prs], "serial_and_batch_bundle": ["is", "set"]}, pluck="serial_and_batch_bundle")
    if not bundles:
        return []
        
    # 3. Get all Serial Nos in these bundles
    serial_nos = frappe.get_all("Serial and Batch Entry", filters={"parent": ["in", bundles]}, pluck="serial_no")
    
    return list(set(serial_nos))

@frappe.whitelist()
def get_portal_master_data():
    """
    Unified API to fetch all master data for the portal in one request.
    This bypasses standard permissions for portal users while remaining secure.
    """
    # Handle potential missing DocType for HSN codes
    hsn_codes = []
    try:
        hsn_codes = frappe.get_all("GST HSN Code", fields=["name", "description"])
    except frappe.db.TableMissingError:
        try:
            hsn_codes = frappe.get_all("HSN Code", fields=["name", "description"])
        except Exception:
            pass
    except Exception:
        pass

    # Fetch available Serial Nos (not linked to any Asset)
    # Note: Using the logic from get_available_serial_nos
    used_serial_nos = frappe.get_all("Asset", fields=["serial_no"], pluck="serial_no")
    used_serial_nos = list(set([s for s in used_serial_nos if s]))
    
    serial_no_filters = {}
    if used_serial_nos:
        serial_no_filters = {"name": ["not in", used_serial_nos]}
    
    available_serial_nos = frappe.get_all("Serial No", filters=serial_no_filters, fields=["name", "item_code"])

    sahayog_branches = frappe.get_all("Sahayog Branch", fields=["name", "branch", "sol_id"])
    if not sahayog_branches:
        # Fallback to Location records so location dropdowns work
        location_names = [l.name for l in frappe.get_all("Location")]
        sahayog_branches = [
            {"name": name, "branch": name, "sol_id": name} for name in location_names
        ]

    return {
        "employees": frappe.get_all("Employee", fields=["name", "employee_name", "user_id", "employee_number", "designation", "department", "branch", "cell_number", "company_email", "custom_division"]),
        "warehouses": [w.name for w in frappe.get_all("Warehouse", filters={"disabled": 0})],
        "sahayog_branches": sahayog_branches,
        "wh_dept_map": frappe.get_all("Default Warehouse", filters={"parent": "Sahayog Settings", "parenttype": "Sahayog Settings"}, fields=["inventory_type", "warehouse", "dfault", "user_id"]),
        "emr_names": [r.name for r in frappe.get_all("Employee Material Request", order_by="creation desc", limit=500)],
        "purchase_receipt_names": [r.name for r in frappe.get_all("Purchase Receipt", order_by="creation desc", limit=500)],
        "suppliers": frappe.get_all("Supplier", fields=["name", "supplier_name"], filters={"disabled": 0}),
        "items": frappe.get_all("Item", fields=["name", "item_name", "stock_uom", "is_fixed_asset", "is_stock_item", "custom_item_department", "description"], filters={"disabled": 0}),
        "assets_list": frappe.get_all("Asset", fields=["name", "asset_name", "item_code", "item_name", "location", "custodian", "brand", "serial_no"], filters={"docstatus": 1}),
        "item_groups": [g.name for g in frappe.get_all("Item Group")],
        "item_departments": [d.name for d in frappe.get_all("Item Department")],
        "uoms": [u.name for u in frappe.get_all("UOM")],
        "asset_categories": [c.name for c in frappe.get_all("Asset Category")],
        "locations": [l.name for l in frappe.get_all("Location")],
        "zones": [z.name for z in frappe.get_all("Zone")],
        "divisions": [d.name for d in frappe.get_all("Division")],
        "brands": [b.name for b in frappe.get_all("Brand")],
        "states": [s for s in frappe.get_meta("Asset").get_field("state").options.split("\n") if s],
        "hsn_codes": hsn_codes,
        "serial_nos": available_serial_nos,
    }

@frappe.whitelist()
def skip_approval_stage(docname, stage):
    """
    Skip a specific approval stage (Reporting or HO Officer) by bypassing workflow.
    Allowed for Administrators and the Record Owner.
    """
    doc = frappe.get_doc("Employee Material Request", docname)
    
    # Check if user is in wh_dept_map
    is_warehouse_user = frappe.db.exists("Default Warehouse", {"parent": "Sahayog Settings", "parenttype": "Sahayog Settings", "user_id": frappe.session.user})
    
    if "Administrator" not in frappe.get_roles() and doc.owner != frappe.session.user and not is_warehouse_user:
        frappe.throw(_("Not permitted"), frappe.PermissionError)
    
    update_fields = {}
    
    if stage == "Reporting":
        update_fields["reporting_person_status"] = "Skip"
        update_fields["status"] = "Pending HO Approval"
    elif stage == "HO Approval":
        update_fields["ho_officer_status"] = "Skip"
        update_fields["status"] = "Approved"
        update_fields["docstatus"] = 1
    elif stage == "Both":
        update_fields["reporting_person_status"] = "Skip"
        update_fields["ho_officer_status"] = "Skip"
        update_fields["status"] = "Approved"
        update_fields["docstatus"] = 1
        
        # Update child table items
        for item in doc.items:
            item.approved_quantity = item.quantity
            item.status = "Approved"
        doc.save(ignore_permissions=True)
    
    # Use db.set_value to bypass workflow and validation rules
    frappe.db.set_value("Employee Material Request", docname, update_fields)
    
    # Get the name of the person performing the action
    user_name = frappe.db.get_value("Employee", {"user_id": frappe.session.user}, "employee_name") or frappe.session.user
    
    # Record the action in comments
    doc.add_comment("Comment", f"Approval process skipped at {stage} stage by {user_name}.")
    
    frappe.db.commit()
    
    return {"status": "success"}

@frappe.whitelist()
def get_stock_history(item_code, warehouse):
    """
    Fetch stock entries for an item in a specific warehouse for the last 3 months.
    """
    from datetime import datetime, timedelta

    three_months_ago = (datetime.now() - timedelta(days=90)).strftime('%Y-%m-%d %H:%M:%S')
    
    stock_entries = frappe.db.sql("""
        SELECT 
            se.name, 
            se.posting_date, 
            se.posting_time,
            sed.actual_qty,
            sed.qty,
            sed.t_warehouse,
            se.stock_entry_type
        FROM `tabStock Entry` se
        JOIN `tabStock Entry Detail` sed ON se.name = sed.parent
        WHERE sed.item_code = %(item_code)s 
          AND sed.s_warehouse = %(warehouse)s
          AND sed.t_warehouse IS NULL
          AND se.posting_date >= %(three_months_ago)s
          AND se.docstatus = 1
        ORDER BY se.posting_date DESC, se.posting_time DESC
    """, {
        "item_code": item_code,
        "warehouse": warehouse,
        "three_months_ago": three_months_ago
    }, as_dict=True)
    
    return stock_entries


@frappe.whitelist()
def get_inward_list(limit=20, start=0, search_text=None, receipt=None, supplier=None, status=None, start_date=None, end_date=None):
    """
    Fetch Purchase Receipts (Inward) with search and filter capabilities.
    """
    conditions = []
    values = {}

    if search_text:
        search_text = search_text.strip()
        conditions.append("""(
            pr.name LIKE %(search)s 
            OR pr.supplier LIKE %(search)s 
            OR pr.supplier_name LIKE %(search)s 
            OR pr.status LIKE %(search)s
            OR pr.custom_invoice_number LIKE %(search)s
            OR EXISTS (
                SELECT 1 FROM `tabPurchase Receipt Item` pri 
                WHERE pri.parent = pr.name 
                AND (pri.item_code LIKE %(search)s OR pri.item_name LIKE %(search)s)
            )
        )""")
        values["search"] = f"%{search_text}%"

    if receipt:
        receipt = receipt.strip()
        conditions.append("pr.name LIKE %(receipt)s")
        values["receipt"] = f"%{receipt}%"

    if supplier:
        supplier = supplier.strip()
        conditions.append("(pr.supplier = %(supplier)s OR pr.supplier_name = %(supplier)s)")
        values["supplier"] = supplier

    if status:
        status_val = status.strip().lower()
        if status_val == "draft":
            conditions.append("(pr.docstatus = 0 OR pr.status = 'Draft')")
        elif status_val == "submitted":
            conditions.append("pr.docstatus = 1")
        elif status_val == "cancelled":
            conditions.append("(pr.docstatus = 2 OR pr.status = 'Cancelled')")
        elif status_val == "completed":
            conditions.append("pr.status = 'Completed'")
        elif status_val in ["to bill", "tobill"]:
            conditions.append("pr.status = 'To Bill'")
        else:
            conditions.append("pr.status = %(status)s")
            values["status"] = status.strip()

    if start_date:
        conditions.append("pr.posting_date >= %(start_date)s")
        values["start_date"] = start_date

    if end_date:
        conditions.append("pr.posting_date <= %(end_date)s")
        values["end_date"] = end_date

    # Record visibility by Sahayog Settings inventory_type:
    # - Administrator: all
    # - Stationery users: all except records created by 'other' users
    # - 'other' users: only records created by 'other' users
    # - everyone else (no settings row, IT, ...): own records only
    user = frappe.session.user
    if user != "Administrator":
        user_types = {
            (r.inventory_type or "").strip().lower()
            for r in frappe.db.get_all(
                "Default Warehouse",
                filters={
                    "parent": "Sahayog Settings",
                    "parenttype": "Sahayog Settings",
                    "user_id": user,
                },
                fields=["inventory_type"],
            )
        }
        if "stationery" in user_types:
            conditions.append("""NOT EXISTS (
                SELECT 1 FROM `tabDefault Warehouse` dwx
                WHERE dwx.parenttype = 'Sahayog Settings'
                AND dwx.user_id = pr.owner
                AND LOWER(dwx.inventory_type) = 'other'
            )""")
        elif "other" in user_types:
            conditions.append("""EXISTS (
                SELECT 1 FROM `tabDefault Warehouse` dwx
                WHERE dwx.parenttype = 'Sahayog Settings'
                AND dwx.user_id = pr.owner
                AND LOWER(dwx.inventory_type) = 'other'
            )""")
        else:
            conditions.append("pr.owner = %(me)s")
            values["me"] = user

    where_clause = "WHERE " + " AND ".join(conditions) if conditions else ""

    # Total count
    total_count = frappe.db.sql(f"""
        SELECT COUNT(*) 
        FROM `tabPurchase Receipt` pr
        {where_clause}
    """, values)[0][0]

    # Data
    data = frappe.db.sql(f"""
        SELECT pr.*
        FROM `tabPurchase Receipt` pr
        {where_clause}
        ORDER BY pr.creation DESC
        LIMIT %(limit)s OFFSET %(offset)s
    """, {**values, "limit": int(limit), "offset": int(start)}, as_dict=True)

    return {
        "data": data,
        "total": total_count
    }



def _branch_expense_rates():
    """Return (last_purchase_rate_map, item_valuation_rate_map) used to value issued material."""
    pr_rate = {}
    for item_code, rate in frappe.db.sql("""
        SELECT pri.item_code, pri.rate
        FROM `tabPurchase Receipt Item` pri
        JOIN `tabPurchase Receipt` pr ON pr.name = pri.parent
        WHERE pr.docstatus = 1 AND pri.rate > 0
        ORDER BY pr.posting_date DESC
    """):
        if item_code and item_code not in pr_rate:
            pr_rate[item_code] = float(rate)

    val_rate = {}
    for item_code, rate in frappe.db.sql(
        "SELECT name, valuation_rate FROM `tabItem` WHERE valuation_rate > 0"
    ):
        val_rate[item_code] = float(rate)

    return pr_rate, val_rate


def _resolve_item_rate(item_code, rate, pr_rate, val_rate):
    """Stock entry rate -> last purchase rate -> item valuation rate -> 0."""
    if rate and float(rate) > 0:
        return float(rate)
    if item_code and item_code in pr_rate:
        return pr_rate[item_code]
    if item_code and item_code in val_rate:
        return val_rate[item_code]
    return 0.0


def _month_key(value):
    if not value:
        return None
    if isinstance(value, str):
        return value[:7]
    return value.strftime("%Y-%m")


@frappe.whitelist()
def get_branch_expense_report(months=6):
    """Branch-wise monthly expense.

    monthly_expense      -> Expense (Used): Material Issue out + Material Transfer received into branch
    monthly_purchased    -> value of material RECEIVED at the branch (Purchase Receipt)
    monthly_transfers_in -> Material Transfer received into branch
    monthly_transfers_out-> Material Transfer sent out from branch
    unused_requested     -> EMMR items requested by branch users that are not yet received
    """
    from datetime import date
    from collections import defaultdict
    import calendar

    months = int(months) if months else 6
    today = date.today()
    month_list = []
    y, m = today.year, today.month
    for i in range(months):
        month_list.append(f"{y:04d}-{m:02d}")
        m -= 1
        if m == 0:
            m = 12
            y -= 1
    month_list.reverse()

    branches = frappe.get_all("Sahayog Branch", fields=["name", "branch", "sol_id", "branch_type"], limit_page_length=0)
    sol_to_branch = {}
    for b in branches:
        if b.sol_id:
            sol_to_branch[str(b.sol_id)] = b

    start_date = f"{month_list[0]}-01"
    last_y, last_m = today.year, today.month
    last_day = calendar.monthrange(last_y, last_m)[1]
    end_date = f"{last_y:04d}-{last_m:02d}-{last_day:02d}"

    pr_rate, val_rate = _branch_expense_rates()

    # ---------- Purchases (Purchase Receipt -> branch warehouse) ----------
    purchased_map = defaultdict(lambda: defaultdict(float))
    purchased_qty_map = defaultdict(lambda: defaultdict(float))
    pr_items = frappe.db.sql("""
        SELECT pr.set_warehouse AS warehouse, pr.posting_date, pri.qty, pri.rate
        FROM `tabPurchase Receipt` pr
        JOIN `tabPurchase Receipt Item` pri ON pri.parent = pr.name
        WHERE pr.docstatus = 1
          AND pr.posting_date BETWEEN %s AND %s
    """, (start_date, end_date), as_dict=True)
    for row in pr_items:
        wh = str(row.get("warehouse") or "")
        if not wh or wh not in sol_to_branch:
            continue
        mo = _month_key(row.get("posting_date"))
        if not mo:
            continue
        qty = row.get("qty") or 0
        rate = row.get("rate") or 0
        purchased_map[wh][mo] += qty * rate
        purchased_qty_map[wh][mo] += qty

    # ---------- Stock Entry outflows (Material Issue / Material Transfer out of branch) ----------
    issue_map = defaultdict(lambda: defaultdict(float))
    issue_qty_map = defaultdict(lambda: defaultdict(float))
    transfers_out_map = defaultdict(lambda: defaultdict(float))
    transfers_out_qty_map = defaultdict(lambda: defaultdict(float))
    se_rows = frappe.db.sql("""
        SELECT se.posting_date AS posting_date,
               se.stock_entry_type AS stock_entry_type,
               sei.s_warehouse AS s_warehouse,
               se.from_warehouse AS from_warehouse,
               sei.item_code AS item_code,
               sei.qty AS qty,
               sei.basic_rate AS basic_rate
        FROM `tabStock Entry` se
        JOIN `tabStock Entry Detail` sei ON sei.parent = se.name
        WHERE se.docstatus = 1
          AND se.stock_entry_type IN ('Material Issue', 'Material Transfer')
          AND se.posting_date BETWEEN %s AND %s
    """, (start_date, end_date), as_dict=True)
    for row in se_rows:
        wh = str(row.get("s_warehouse") or row.get("from_warehouse") or "")
        if not wh or wh not in sol_to_branch:
            continue
        mo = _month_key(row.get("posting_date"))
        if not mo:
            continue
        qty = row.get("qty") or 0
        rate = _resolve_item_rate(row.get("item_code"), row.get("basic_rate"), pr_rate, val_rate)
        amount = qty * rate
        if row.get("stock_entry_type") == "Material Transfer":
            transfers_out_map[wh][mo] += amount
            transfers_out_qty_map[wh][mo] += qty
        else:
            issue_map[wh][mo] += amount
            issue_qty_map[wh][mo] += qty

    # ---------- Transfer In (Stock Entry: Material Transfer -> branch warehouse) ----------
    transfers_in_map = defaultdict(lambda: defaultdict(float))
    transfers_in_qty_map = defaultdict(lambda: defaultdict(float))
    se_in_rows = frappe.db.sql("""
        SELECT se.posting_date AS posting_date,
               sei.t_warehouse AS t_warehouse,
               se.to_warehouse AS to_warehouse,
               sei.item_code AS item_code,
               sei.qty AS qty,
               sei.basic_rate AS basic_rate
        FROM `tabStock Entry` se
        JOIN `tabStock Entry Detail` sei ON sei.parent = se.name
        WHERE se.docstatus = 1
          AND se.stock_entry_type = 'Material Transfer'
          AND se.posting_date BETWEEN %s AND %s
    """, (start_date, end_date), as_dict=True)
    for row in se_in_rows:
        wh = str(row.get("t_warehouse") or row.get("to_warehouse") or "")
        if not wh or wh not in sol_to_branch:
            continue
        mo = _month_key(row.get("posting_date"))
        if not mo:
            continue
        qty = row.get("qty") or 0
        rate = _resolve_item_rate(row.get("item_code"), row.get("basic_rate"), pr_rate, val_rate)
        transfers_in_map[wh][mo] += qty * rate
        transfers_in_qty_map[wh][mo] += qty

    # ---------- Opening / Closing stock (monthly, branchwise) ----------
    def _stock_at_date(as_of_date):
        """Return {warehouse: {qty, value}} stock snapshot at end of as_of_date."""
        rows = frappe.db.sql("""
            SELECT sle.warehouse, SUM(sle.qty_after_transaction) AS qty, SUM(sle.stock_value) AS value
            FROM `tabStock Ledger Entry` sle
            INNER JOIN (
                SELECT warehouse, item_code, MAX(CONCAT(posting_date, ' ', posting_time, ' ', name)) AS max_key
                FROM `tabStock Ledger Entry`
                WHERE posting_date <= %s AND is_cancelled = 0
                GROUP BY warehouse, item_code
            ) last
              ON last.warehouse = sle.warehouse
             AND last.item_code = sle.item_code
             AND CONCAT(sle.posting_date, ' ', sle.posting_time, ' ', sle.name) = last.max_key
            WHERE sle.is_cancelled = 0
            GROUP BY sle.warehouse
        """, (as_of_date,), as_dict=True)
        out = {}
        for r in rows:
            wh = str(r.get("warehouse") or "")
            if not wh:
                continue
            out[wh] = {"qty": float(r.get("qty") or 0), "value": float(r.get("value") or 0)}
        return out

    # map warehouse -> sol_id for all warehouses
    wh_to_sol = {}
    for w in frappe.get_all("Warehouse", fields=["name"], limit_page_length=0):
        name = str(w.name or "")
        m = __import__("re").search(r"\b(\d{4})\b", name)
        if m and m.group(1) in sol_to_branch:
            wh_to_sol[name] = m.group(1)

    def _aggregate_by_sol(stock_map):
        by_sol = defaultdict(lambda: {"qty": 0.0, "value": 0.0})
        for wh, v in stock_map.items():
            sol = wh_to_sol.get(wh)
            if not sol:
                # also allow direct sol match
                if wh in sol_to_branch:
                    sol = wh
                else:
                    continue
            by_sol[sol]["qty"] += float(v.get("qty") or 0)
            by_sol[sol]["value"] += float(v.get("value") or 0)
        return by_sol

    # month end dates
    month_end_dates = {}
    for mk in month_list:
        y2, m2 = [int(x) for x in mk.split("-")]
        last_day_m = calendar.monthrange(y2, m2)[1]
        month_end_dates[mk] = f"{y2:04d}-{m2:02d}-{last_day_m:02d}"

    # opening = stock at day before first month; closing per month = stock at month end
    first_y, first_m = [int(x) for x in month_list[0].split("-")]
    # previous month end for opening
    py, pm = (first_y - 1, 12) if first_m == 1 else (first_y, first_m - 1)
    prev_last_day = calendar.monthrange(py, pm)[1]
    opening_date = f"{py:04d}-{pm:02d}-{prev_last_day:02d}"

    opening_by_sol = _aggregate_by_sol(_stock_at_date(opening_date))
    closing_by_month_sol = {mk: _aggregate_by_sol(_stock_at_date(month_end_dates[mk])) for mk in month_list}

    # ---------- Unused requested items (EMMR) ----------
    unused_map = defaultdict(int)
    emrs = frappe.get_all("Employee Material Request",
        filters={"status": ["in", ["Approved", "Partially Dispatched"]]},
        fields=["name", "employee"], limit_page_length=0)
    for emr in emrs:
        emp = frappe.get_value("Employee", emr.employee, ["sol_id"], as_dict=True) if emr.employee else None
        sol = str(emp.sol_id) if emp and emp.sol_id else None
        if not sol or sol not in sol_to_branch:
            continue
        items = frappe.get_all("Material Request Items", filters={"parent": emr.name}, fields=["item_code", "quantity", "approved_quantity", "available_qty", "status"])
        for it in items:
            # Unused = requested/approved but not yet Received
            st = (it.status or "").strip()
            if st in ("Received", "Rejected"):
                continue
            unused_map[sol] += 1

    result = []
    for b in branches:
        sol = str(b.sol_id) if b.sol_id else None
        if not sol:
            continue
        monthly_purchased = {m: round(purchased_map.get(sol, {}).get(m, 0), 2) for m in month_list}
        monthly_purchased_qty = {m: round(purchased_qty_map.get(sol, {}).get(m, 0), 2) for m in month_list}
        monthly_transfers_in = {m: round(transfers_in_map.get(sol, {}).get(m, 0), 2) for m in month_list}
        monthly_transfers_in_qty = {m: round(transfers_in_qty_map.get(sol, {}).get(m, 0), 2) for m in month_list}
        monthly_transfers_out = {m: round(transfers_out_map.get(sol, {}).get(m, 0), 2) for m in month_list}
        monthly_transfers_out_qty = {m: round(transfers_out_qty_map.get(sol, {}).get(m, 0), 2) for m in month_list}
        monthly_issue = {m: round(issue_map.get(sol, {}).get(m, 0), 2) for m in month_list}
        monthly_issue_qty = {m: round(issue_qty_map.get(sol, {}).get(m, 0), 2) for m in month_list}
        # Expense (Used) = Material Issue + Transfer In (received by branch)
        monthly_expense = {m: round(monthly_issue.get(m, 0) + monthly_transfers_in.get(m, 0), 2) for m in month_list}
        monthly_expense_qty = {m: round(monthly_issue_qty.get(m, 0) + monthly_transfers_in_qty.get(m, 0), 2) for m in month_list}
        monthly_opening = {m: round((opening_by_sol.get(sol, {}).get("value", 0) if m == month_list[0] else closing_by_month_sol.get(month_list[month_list.index(m)-1], {}).get(sol, {}).get("value", 0)) or 0, 2) for m in month_list}
        monthly_opening_qty = {m: round((opening_by_sol.get(sol, {}).get("qty", 0) if m == month_list[0] else closing_by_month_sol.get(month_list[month_list.index(m)-1], {}).get(sol, {}).get("qty", 0)) or 0, 2) for m in month_list}
        monthly_closing = {m: round(closing_by_month_sol.get(m, {}).get(sol, {}).get("value", 0), 2) for m in month_list}
        monthly_closing_qty = {m: round(closing_by_month_sol.get(m, {}).get(sol, {}).get("qty", 0), 2) for m in month_list}
        result.append({
            "branch": b.branch,
            "sol_id": sol,
            "branch_type": b.branch_type,
            "monthly_expense": monthly_expense,
            "monthly_expense_qty": monthly_expense_qty,
            "monthly_purchased": monthly_purchased,
            "monthly_purchased_qty": monthly_purchased_qty,
            "monthly_transfers_in": monthly_transfers_in,
            "monthly_transfers_in_qty": monthly_transfers_in_qty,
            "monthly_transfers_out": monthly_transfers_out,
            "monthly_transfers_out_qty": monthly_transfers_out_qty,
            "monthly_opening": monthly_opening,
            "monthly_opening_qty": monthly_opening_qty,
            "monthly_closing": monthly_closing,
            "monthly_closing_qty": monthly_closing_qty,
            "used_total": round(sum(monthly_expense.values()), 2),
            "used_total_qty": round(sum(monthly_expense_qty.values()), 2),
            "purchased_total": round(sum(monthly_purchased.values()), 2),
            "purchased_total_qty": round(sum(monthly_purchased_qty.values()), 2),
            "transfers_in_total": round(sum(monthly_transfers_in.values()), 2),
            "transfers_in_total_qty": round(sum(monthly_transfers_in_qty.values()), 2),
            "transfers_out_total": round(sum(monthly_transfers_out.values()), 2),
            "transfers_out_total_qty": round(sum(monthly_transfers_out_qty.values()), 2),
            "opening_total": round(monthly_opening.get(month_list[0], 0), 2) if month_list else 0,
            "opening_total_qty": round(monthly_opening_qty.get(month_list[0], 0), 2) if month_list else 0,
            "closing_total": round(monthly_closing.get(month_list[-1], 0), 2) if month_list else 0,
            "closing_total_qty": round(monthly_closing_qty.get(month_list[-1], 0), 2) if month_list else 0,
            "unused_requested": unused_map.get(sol, 0),
        })

    return {"months": month_list, "branches": result}


@frappe.whitelist()
def get_branch_detail(sol_id):
    """Breakdown for one branch: purchases, material issued (usage), requests and in-stock items."""
    if not sol_id:
        return {"branch": None, "monthly_records": [], "usage": [], "transfers_out": [], "transfers_in": [], "requested": [], "in_stock": []}

    sol_id = str(sol_id)
    branch = frappe.get_value("Sahayog Branch", {"sol_id": sol_id}, ["name", "branch", "sol_id", "branch_type"], as_dict=True)
    if not branch:
        branch = {"name": sol_id, "branch": sol_id, "sol_id": sol_id, "branch_type": ""}

    pr_rate, val_rate = _branch_expense_rates()

    # ---------- Purchase Receipts (inward) ----------
    monthly_records = frappe.db.sql("""
        SELECT pr.name AS pr_name, pr.posting_date, pr.supplier, pri.item_code, pri.qty, pri.rate
        FROM `tabPurchase Receipt` pr
        JOIN `tabPurchase Receipt Item` pri ON pri.parent = pr.name
        WHERE pr.docstatus = 1 AND pr.set_warehouse = %s
        ORDER BY pr.posting_date DESC
    """, (sol_id,), as_dict=True)
    for r in monthly_records:
        r["amount"] = (r.get("qty") or 0) * (r.get("rate") or 0)
        r["month"] = _month_key(r.get("posting_date"))

    # ---------- Stock Entry: Material Issue (usage / expense) ----------
    usage = frappe.db.sql("""
        SELECT se.name AS se_name, se.posting_date, se.stock_entry_type,
               sei.item_code, sei.qty, sei.basic_rate, sei.s_warehouse, se.to_warehouse
        FROM `tabStock Entry` se
        JOIN `tabStock Entry Detail` sei ON sei.parent = se.name
        WHERE se.docstatus = 1
          AND se.stock_entry_type = 'Material Issue'
          AND (sei.s_warehouse = %s OR se.from_warehouse = %s)
        ORDER BY se.posting_date DESC
    """, (sol_id, sol_id), as_dict=True)
    for r in usage:
        rate = _resolve_item_rate(r.get("item_code"), r.get("basic_rate"), pr_rate, val_rate)
        r["rate"] = rate
        r["amount"] = (r.get("qty") or 0) * rate
        r["month"] = _month_key(r.get("posting_date"))

    # ---------- Stock Entry: Material Transfer (moved out of this branch) ----------
    transfers_out = frappe.db.sql("""
        SELECT se.name AS se_name, se.posting_date, se.to_warehouse,
               sei.item_code, sei.qty, sei.basic_rate
        FROM `tabStock Entry` se
        JOIN `tabStock Entry Detail` sei ON sei.parent = se.name
        WHERE se.docstatus = 1
          AND se.stock_entry_type = 'Material Transfer'
          AND (sei.s_warehouse = %s OR se.from_warehouse = %s)
        ORDER BY se.posting_date DESC
    """, (sol_id, sol_id), as_dict=True)
    for r in transfers_out:
        rate = _resolve_item_rate(r.get("item_code"), r.get("basic_rate"), pr_rate, val_rate)
        r["rate"] = rate
        r["amount"] = (r.get("qty") or 0) * rate
        r["month"] = _month_key(r.get("posting_date"))

    # ---------- Stock Entry: Material Transfer (received into this branch) ----------
    transfers_in = frappe.db.sql("""
        SELECT se.name AS se_name, se.posting_date, se.from_warehouse,
               sei.item_code, sei.qty, sei.basic_rate
        FROM `tabStock Entry` se
        JOIN `tabStock Entry Detail` sei ON sei.parent = se.name
        WHERE se.docstatus = 1
          AND se.stock_entry_type = 'Material Transfer'
          AND (sei.t_warehouse = %s OR se.to_warehouse = %s)
        ORDER BY se.posting_date DESC
    """, (sol_id, sol_id), as_dict=True)
    for r in transfers_in:
        rate = _resolve_item_rate(r.get("item_code"), r.get("basic_rate"), pr_rate, val_rate)
        r["rate"] = rate
        r["amount"] = (r.get("qty") or 0) * rate
        r["month"] = _month_key(r.get("posting_date"))

    # Expense (Used) includes Material Issue + Transfer In (received)
    usage.extend(transfers_in)

    # ---------- Requested items (EMMR) ----------
    requested = []
    emrs = frappe.get_all("Employee Material Request",
        filters={"status": ["in", ["Approved", "Partially Dispatched", "Pending Reporting Person", "Pending HO Officer Approval"]]},
        fields=["name", "employee", "status"], limit_page_length=0)
    for emr in emrs:
        emp = frappe.get_value("Employee", emr.employee, ["sol_id"], as_dict=True) if emr.employee else None
        if not emp or str(emp.sol_id) != sol_id:
            continue
        items = frappe.get_all("Material Request Items", filters={"parent": emr.name},
            fields=["item_code", "item_name", "quantity", "approved_quantity", "status"])
        for it in items:
            requested.append({
                "emr": emr.name,
                "employee": emr.employee,
                "emr_status": emr.status,
                "item_code": it.item_code,
                "item_name": it.item_name,
                "quantity": it.quantity,
                "approved_quantity": it.approved_quantity,
                "status": it.status,
            })

    # ---------- In-stock items ----------
    in_stock = []
    try:
        from sahayog.procurement.report.branch_stock.branch_stock import execute
        _, data = execute({"warehouse": sol_id})
        for row in (data or []):
            in_stock.append({
                "item_code": row.get("item_code"),
                "item_name": row.get("item_name"),
                "closing_balance": row.get("closing_balance"),
            })
    except Exception:
        pass

    return {
        "branch": branch,
        "monthly_records": monthly_records,
        "usage": usage,
        "transfers_out": transfers_out,
        "transfers_in": transfers_in,
        "requested": requested,
        "in_stock": in_stock,
    }
