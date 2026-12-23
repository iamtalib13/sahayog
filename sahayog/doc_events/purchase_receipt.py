import frappe
from frappe.model.naming import make_autoname
from frappe.utils import now_datetime

def get_short_fiscal_year():
    """Return the current Indian fiscal year in short format (YY-YY)."""
    today = now_datetime()
    start_year = today.year if today.month >= 4 else today.year - 1
    short_start = str(start_year)[-2:]  # Get last two digits of the start year
    short_end = str(start_year + 1)[-2:]  # Get last two digits of the next year
    return f"{short_start}-{short_end}"

def purchase_receipt_autoname(doc, method):
    """Set custom naming series for Purchase Receipt based on GRN or SRN."""
    fiscal_year = get_short_fiscal_year()  # Get dynamically calculated short fiscal year

    if doc.custom_po_wo == "Purchase Order":
        doc.name = make_autoname(f"SB/GRN/{fiscal_year}/.#####")
    elif doc.custom_po_wo == "Work Order":
        doc.name = make_autoname(f"SB/SRN/{fiscal_year}/.#####")


def validate_store_incharge(doc, method):
    """Validate Store Incharge based on the selected Branch."""
    if doc.custom_sahayog_status == "Received" and not doc.custom_received_remarks:
        frappe.throw("Received Remarks is mandatory.") 

    if doc.custom_sahayog_status == "Received" and not doc.custom_store_incharge:
        frappe.throw("Store Incharge is mandatory.")


def _resolve_account(account_number, fallback_name=None, company=None):
    """Account by number, falling back to its (old) name."""
    filters = {"account_number": account_number}
    if company:
        filters["company"] = company
    name = frappe.db.get_value("Account", filters, "name")
    if not name and fallback_name:
        filters = {"account_name": fallback_name}
        if company:
            filters["company"] = company
        name = frappe.db.get_value("Account", filters, "name")
    return name


def set_stationery_gls(doc, method=None):
    """Resolve stationery GL fields on Purchase Receipt from any creation path
    (StockIO or the desk form)."""
    # Only stationery receipts (items carry a GST %)
    if not any(
        item.get("custom_gst") is not None for item in (doc.get("items") or [])
    ):
        return

    company = doc.get("company")

    # Stationery Stock GL from the Sahayog Branch mapped GL of the set warehouse
    if not doc.get("custom_stationery_stock_gl"):
        wh = doc.get("set_warehouse") or ""
        wh_name = str(wh).split(" - ")[0].strip()
        if wh_name:
            gl = frappe.db.get_value("Sahayog Branch", wh_name, "input_gst_gl")
            if not gl:
                filters = {"name": ["like", f"{wh_name}0139003%"]}
                if company:
                    filters["company"] = company
                gl = frappe.db.get_value("Account", filters, "name")
            if gl:
                doc.custom_stationery_stock_gl = gl

    if not doc.get("custom_input_gst_mh_gl"):
        gl = _resolve_account(
            "100001390030001", "Stationary-GL-1000-MAIN BRANCH", company
        )
        if gl:
            doc.custom_input_gst_mh_gl = gl

    if not doc.get("custom_vendor_control_gl"):
        gl = _resolve_account("100001390180383", "Vendor Control GL", company)
        if gl:
            doc.custom_vendor_control_gl = gl


def set_gst_amounts(doc, method=None):
    """Set GST-calculated amount on Purchase Receipt items and totals."""
    has_gst = False
    input_gst_total = 0
    vendor_control_total = 0
    for item in doc.get("items", []):
        gst = item.get("custom_gst")
        if gst is None:
            continue
        has_gst = True
        rate = float(item.get("rate") or 0)
        qty = float(item.get("qty") or 0)
        gst = float(gst)
        half_gst_amount = rate * qty * ((gst * 0.5) / 100)
        full_gst_amount = rate * qty * (gst / 100)
        base_amount = rate * qty
        calc = base_amount + half_gst_amount
        full_amount = base_amount + full_gst_amount
        item.custom_calculated_amount = full_amount
        item.amount = full_amount
        item.net_amount = calc
        item.base_amount = full_amount * (doc.conversion_rate or 1)
        item.base_net_amount = calc * (doc.conversion_rate or 1)
        input_gst_total += half_gst_amount
        vendor_control_total += (rate * qty) + full_gst_amount

    if has_gst:
        stock_total = sum((item.get("net_amount") or 0) for item in doc.get("items", []))  # amount + 1/2 GST
        grand_with_gst = vendor_control_total  # complete amount + full GST
        doc.total = grand_with_gst
        doc.net_total = grand_with_gst
        doc.grand_total = grand_with_gst
        doc.rounded_total = round(grand_with_gst)
        doc.base_total = grand_with_gst * (doc.conversion_rate or 1)
        doc.base_net_total = grand_with_gst * (doc.conversion_rate or 1)
        doc.base_grand_total = grand_with_gst * (doc.conversion_rate or 1)
        doc.base_rounded_total = round(grand_with_gst * (doc.conversion_rate or 1))

        # Stationery accounting fields
        if hasattr(doc, "custom_stationery_stock_amount") or doc.meta.get_field("custom_stationery_stock_amount"):
            doc.custom_stationery_stock_amount = stock_total
        if hasattr(doc, "custom_input_gst_amount") or doc.meta.get_field("custom_input_gst_amount"):
            doc.custom_input_gst_amount = input_gst_total
        if hasattr(doc, "custom_vendor_control_amount") or doc.meta.get_field("custom_vendor_control_amount"):
            doc.custom_vendor_control_amount = vendor_control_total
