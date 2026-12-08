import frappe

# Mirrors the built-in fallback list in sahayog/www/training.html.
# Values are kept verbatim (including casing/spelling) so existing Training
# records with these titles are matched exactly and are not duplicated.
TRAINING_TITLES = (
    ("Audit Training Program", "Retail Branch Banking"),
    ("Branch Business Master Class/ License to Operate", "Retail Branch Banking"),
    ("Branch Manager Business Accumen Program", "Retail Branch Banking"),
    ("CASA Product Training", "Retail Branch Banking"),
    ("CRM Training", "Retail Branch Banking"),
    ("DDS Product Training", "Retail Branch Banking"),
    ("Drishti Training", "Retail Branch Banking"),
    ("Branch Operation Excellence Program", "Retail Branch Banking"),
    ("Insurance Excellence Program", "Retail Branch Banking"),
    ("RO Bootcamp", "Retail Branch Banking"),
    ("S-ONE Program - Orientation for New Employees", "Retail Branch Banking"),
    ("Aarambha Workshop", "Retail Branch Banking"),
    ("Nirman workshop", "Retail Branch Banking"),
    ("Pragati work shop", "Retail Branch Banking"),
    ("FOT Star Induction Program", "JLL"),
    ("JLL Process Training", "JLL"),
    ("JLL Refresher Training", "JLL"),
    ("Retail Asset Master Class/ License to Operate", "JLL"),
)


def _ensure_division(name):
    if frappe.db.exists("Division", name):
        return name
    doc = frappe.get_doc({"doctype": "Division", "division": name})
    doc.insert(ignore_permissions=True)
    return doc.name


def execute():
    """Seed the existing training programme titles into the master."""
    for title, division in TRAINING_TITLES:
        if frappe.db.exists("Training Title", {"training_title": title}):
            continue
        frappe.get_doc(
            {
                "doctype": "Training Title",
                "training_title": title,
                "division": _ensure_division(division),
                "category": "Other",
                "aliases": "",
                "enabled": 1,
            }
        ).insert(ignore_permissions=True)
