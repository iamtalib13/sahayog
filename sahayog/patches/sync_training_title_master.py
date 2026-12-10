import frappe

# Confirmed master corrections from the L&D team. Only Training Title master
# rows are touched; historical Training names are never renamed.
NEW_TITLES = {
    "Audit Excellence Program": ("Functional Training", "Retail Branch Banking"),
    "Branch Visit": ("Functional Training", "Retail Branch Banking"),
    "Enablement Program": ("Functional Training", "Retail Branch Banking"),
    "UTKARSH - JLL": ("Retail Asset Training", "JLL"),
}

CATEGORY_FIXES = {
    "Aarambha Workshop": "SS Training",
    "Branch Operation Excellence Program": "Functional Training",
    "Pragati work shop": "SS Training",
    "Retail Asset Master Class/ License to Operate": "Retail Asset Training",
    "S-ONE Program": "Functional Training",
}

DIVISION_FIXES = {
    "Utkarsh Training": "Retail Branch Banking",
}

ALIASES = {
    "Audit Training Program": ["AUDIT TRAINING"],
    "Branch Business Master Class/ License to Operate": [
        "Branch Buisness Master Class",
    ],
    "Branch Operation Excellence Program": [
        "Branch Operations Excellence Program",
    ],
    "Branch Manager Business Accumen Program": [
        "Branch Manager Business Acumen Program",
    ],
    "Insurance Excellence Program": [
        "Insurance Excellance Program",
    ],
    "FOT Star Induction Program": [
        "FOT Induction Program",
    ],
    "Retail Asset Master Class/ License to Operate": [
        "Retail Asset Master Class",
        "Liecence to Operate JLL",
        "License to Operate JLL",
        "Licence to Operate JLL",
        "RAMC/LTO",
        "LTO",
    ],
    "Aarambha Workshop": ["Aarambh Workshop"],
    "Pragati work shop": ["PRAGATI PATH WORKSHOP"],
    "Utkarsh Training": ["Utkarsh - Elevation Journey"],
    "CASA Product Training": ["CASA"],
}


def _ensure_division(name):
    if frappe.db.exists("Division", name):
        return name
    for row in frappe.db.get_all("Division", fields=["name"], limit_page_length=0):
        if str(row.name or "").strip().lower() == name.lower():
            return row.name
    doc = frappe.get_doc({"doctype": "Division", "division": name})
    doc.insert(ignore_permissions=True)
    return doc.name


def _find_title(title):
    exact = frappe.db.get_value("Training Title", {"training_title": title}, "name")
    if exact:
        return exact
    rows = frappe.db.sql(
        "SELECT name FROM `tabTraining Title` WHERE LOWER(training_title) = LOWER(%s) LIMIT 1",
        (title,),
    )
    return rows[0][0] if rows else None


def _clean_aliases(raw_aliases):
    current = []
    seen = set()
    for line in str(raw_aliases or "").splitlines():
        alias = line.strip()
        key = alias.lower()
        if not alias or key in seen:
            continue
        seen.add(key)
        current.append(alias)
    return current


def execute():
    if not frappe.db.exists("DocType", "Training Title"):
        return

    # Create the newly confirmed titles first.
    for title, (category, division) in NEW_TITLES.items():
        division = _ensure_division(division)
        name = _find_title(title)
        if name:
            frappe.db.set_value(
                "Training Title",
                name,
                {"category": category, "division": division},
                update_modified=False,
            )
            continue
        doc = frappe.get_doc(
            {
                "doctype": "Training Title",
                "training_title": title,
                "category": category,
                "division": division,
                "enabled": 1,
                "aliases": "",
            }
        )
        doc.insert(ignore_permissions=True)

    # Fix categories before aliases: an alias pointing to a title with
    # Category=Other would otherwise override the legacy category.
    for title, category in CATEGORY_FIXES.items():
        name = _find_title(title)
        if name:
            frappe.db.set_value(
                "Training Title", name, "category", category, update_modified=False
            )

    for title, division in DIVISION_FIXES.items():
        name = _find_title(title)
        if name:
            frappe.db.set_value(
                "Training Title",
                name,
                "division",
                _ensure_division(division),
                update_modified=False,
            )

    # Append explicit aliases without removing existing aliases.
    for title, extra_aliases in ALIASES.items():
        name = _find_title(title)
        if not name:
            continue
        current = frappe.db.get_value("Training Title", name, "aliases")
        aliases = _clean_aliases(current)
        seen = {alias.lower() for alias in aliases}
        for alias in extra_aliases:
            alias = str(alias or "").strip()
            if alias and alias.lower() not in seen:
                seen.add(alias.lower())
                aliases.append(alias)
        frappe.db.set_value(
            "Training Title",
            name,
            "aliases",
            "\n".join(aliases),
            update_modified=False,
        )

    frappe.db.commit()
