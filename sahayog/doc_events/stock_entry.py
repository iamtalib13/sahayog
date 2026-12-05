import frappe


def _get_linked_emr(doc):
    emr = getattr(doc, "custom_material_request", None)
    if not emr:
        return None
    if not frappe.db.exists("Employee Material Request", emr):
        return None
    return emr


def update_emr_status_on_stock_entry(doc, method=None):
    """When a Stock Entry (draft) is created against an EMR, mark EMR as Dispatch."""
    if doc.docstatus != 0:
        return

    emr = _get_linked_emr(doc)
    if not emr:
        return

    current_status = frappe.db.get_value("Employee Material Request", emr, "status")
    if current_status in ("Approved", "Partially Dispatched"):
        frappe.db.set_value("Employee Material Request", emr, "status", "Dispatch", update_modified=True)


def update_emr_status_on_stock_entry_submit(doc, method=None):
    """When a Stock Entry linked to an EMR is submitted, mark EMR as Received."""
    if doc.docstatus != 1:
        return

    emr = _get_linked_emr(doc)
    if not emr:
        return

    current_status = frappe.db.get_value("Employee Material Request", emr, "status")
    if current_status not in ("Received", "Cancelled"):
        frappe.db.set_value("Employee Material Request", emr, "status", "Received", update_modified=True)


def set_emr_item_rates(doc, method=None):
    """Apply rate + GST for EMR-linked Stock Entry items."""
    emr = _get_linked_emr(doc)
    if not emr:
        return

    for item in doc.get("items", []):
        if (item.get("additional_cost") or 0) > 0:
            if not item.get("custom_gst"):
                item.custom_gst = 9
            continue

        base_rate = float(item.get("basic_rate") or item.get("valuation_rate") or 0)
        if not base_rate:
            continue

        gst = float(item.get("custom_gst") or 9)
        half_gst_per_unit = base_rate * (gst / 100)
        qty = float(item.get("qty") or 0)

        item.basic_rate = base_rate + half_gst_per_unit
        item.custom_gst = gst
        item.additional_cost = half_gst_per_unit * qty
        item.amount = item.basic_rate * qty
        if hasattr(item, "basic_amount"):
            item.basic_amount = item.basic_rate * qty
        if hasattr(item, "valuation_rate"):
            item.valuation_rate = item.basic_rate

    # Set GL amount fields
    half_gst_total = 0
    base_plus_half_gst_total = 0
    for item in doc.get("items", []):
        qty = float(item.get("qty") or 0)
        base_rate = float(item.get("basic_rate") or 0)
        # basic_rate already includes GST here; recover GST from additional_cost
        half_gst = float(item.get("additional_cost") or 0)
        base_plus_half_gst_total += base_rate * qty
        half_gst_total += half_gst

    # Prefer explicit GST amount fields when present; fallback to calculated GST
    explicit_gst_total = 0
    if doc.get("custom_input_gst_state_amount") or doc.get("custom_input_gst_mh_amount"):
        explicit_gst_total = max(float(doc.get("custom_input_gst_state_amount") or 0), float(doc.get("custom_input_gst_mh_amount") or 0))
    gst_total = explicit_gst_total or half_gst_total

    if doc.get("custom_target_warehouse_expense_gl") or doc.get("custom_source_warehouse_expense_gl"):
        if not (doc.get("custom_target_warehouse_expense_amount") or 0):
            doc.custom_target_warehouse_expense_amount = base_plus_half_gst_total
        if not (doc.get("custom_source_warehouse_expense_amount") or 0):
            doc.custom_source_warehouse_expense_amount = base_plus_half_gst_total

    has_inter_state_gl = (doc.get("custom_input_gst_mh_gl") or doc.get("custom_input_gst_state_gl"))
    if has_inter_state_gl:
        doc.custom_input_gst_mh_amount = gst_total
        doc.custom_input_gst_state_amount = gst_total

    # Keep parent totals in sync with adjusted item amounts
    total_amount = 0
    total_additional_costs = 0
    total_outgoing = 0
    total_incoming = 0
    for item in doc.get("items", []):
        amount = float(item.get("amount") or 0)
        total_amount += amount
        total_additional_costs += float(item.get("additional_cost") or 0)
        if item.get("s_warehouse"):
            total_outgoing += amount
        if item.get("t_warehouse"):
            total_incoming += amount
    doc.total_amount = total_amount
    doc.total_outgoing_value = total_outgoing
    doc.total_incoming_value = total_incoming
    doc.value_difference = total_incoming - total_outgoing
    doc.total_additional_costs = total_additional_costs
