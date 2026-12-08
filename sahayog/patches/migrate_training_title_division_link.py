import frappe


TRAINING_CATEGORIES = {"Functional Training", "Retail Asset Training", "SS Training", "Other"}

DIVISION_VALUE_MAP = {
    "retail branch banking": "Retail Branch Banking",
    "jll": "JLL",
    "other": "Other",
}


def _ensure_division(name):
    if frappe.db.exists("Division", name):
        return name
    # Also accept an existing case-insensitive match before creating anything.
    rows = frappe.db.get_all("Division", fields=["name", "division"], limit_page_length=0)
    for row in rows:
        if str(row.get("name") or "").strip().lower() == name.lower():
            return row.name
    doc = frappe.get_doc({"doctype": "Division", "division": name})
    doc.insert(ignore_permissions=True)
    return doc.name


def _legacy_category(training_title):
    try:
        from sahayog.agent_and_bdo.ld_training_api import _PROGRAM_CATEGORY_LOOKUP, _norm_program_name

        found = _PROGRAM_CATEGORY_LOOKUP.get(_norm_program_name(training_title))
        if found:
            return found[0]
    except Exception:
        pass
    return "Other"


def execute():
    if not frappe.db.exists("DocType", "Training Title"):
        return
    if not frappe.db.exists("DocType", "Division"):
        return

    has_category = frappe.db.has_column("Training Title", "category")
    has_aliases = frappe.db.has_column("Training Title", "aliases")
    fields = ["name", "training_title", "division"]
    if has_category:
        fields.append("category")
    if has_aliases:
        fields.append("aliases")

    rows = frappe.db.get_all(
        "Training Title",
        fields=fields,
        limit_page_length=0,
    )

    for row in rows:
        name = row.name
        training_title = str(row.get("training_title") or "").strip()
        updates = {}

        if has_category:
            current_category = str(row.get("category") or "").strip()
            if current_category in ("", "Other"):
                current_category = _legacy_category(training_title)
            updates["category"] = current_category if current_category in TRAINING_CATEGORIES else _legacy_category(training_title)
            if not updates["category"]:
                updates["category"] = "Other"

        if has_aliases and row.get("aliases") is None:
            updates["aliases"] = ""

        old_division = str(row.get("division") or "").strip()
        if old_division:
            target_division = DIVISION_VALUE_MAP.get(old_division.lower(), old_division)
            if frappe.db.exists("Division", target_division):
                updates["division"] = target_division
            elif old_division.lower() == "other":
                updates["division"] = _ensure_division("Other")
            else:
                # Never invent an organizational Division for an unknown legacy value.
                updates["division"] = None
        else:
            updates["division"] = None

        if updates:
            frappe.db.set_value("Training Title", name, updates, update_modified=False)
