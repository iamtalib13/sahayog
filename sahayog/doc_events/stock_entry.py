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
    if current_status in ("Dispatch", "Dispatched", "Partially Dispatched", "Approved"):
        frappe.db.set_value("Employee Material Request", emr, "status", "Received", update_modified=True)


def set_emr_item_rates(doc, method=None):
    """Apply rate + 1/2 GST for EMR-linked Stock Entry items."""
    emr = _get_linked_emr(doc)
    if not emr:
        return

    for item in doc.get("items", []):
        if (item.get("additional_cost") or 0) > 0:
            continue

        base_rate = float(item.get("basic_rate") or item.get("valuation_rate") or 0)
        if not base_rate:
            continue

        gst = float(item.get("custom_gst") or 18)
        half_gst_per_unit = base_rate * ((gst * 0.5) / 100)
        qty = float(item.get("qty") or 0)

        item.basic_rate = base_rate + half_gst_per_unit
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
        # basic_rate already includes half GST here; recover half GST from additional_cost
        half_gst = float(item.get("additional_cost") or 0)
        base_plus_half_gst_total += base_rate * qty
        half_gst_total += half_gst

    if doc.get("custom_target_warehouse_expense_gl") or doc.get("custom_source_warehouse_expense_gl"):
        doc.custom_target_warehouse_expense_amount = base_plus_half_gst_total
        doc.custom_source_warehouse_expense_amount = base_plus_half_gst_total

    has_inter_state_gl = (doc.get("custom_input_gst_mh_gl") or doc.get("custom_input_gst_state_gl"))
    if has_inter_state_gl:
        doc.custom_input_gst_mh_amount = half_gst_total
        doc.custom_input_gst_state_amount = half_gst_total
