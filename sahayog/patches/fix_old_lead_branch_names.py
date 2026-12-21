import re
import frappe


def execute():
    """Fix old Lead records whose custom_branch has an outdated ' branch' suffix or invalid branch name."""
    branch_doctype = "Sahayog Branch" if frappe.db.exists("DocType", "Sahayog Branch") else "Branch"
    valid_branches = set(frappe.get_all(branch_doctype, pluck="name"))

    leads = frappe.get_all(
        "Lead",
        filters={
            "custom_branch": ["not in", list(valid_branches) + [""]],
        },
        fields=["name", "custom_branch", "lead_owner", "owner"],
        order_by=None,
    )

    updated = 0
    for lead in leads:
        if lead.custom_branch in valid_branches:
            continue

        user_id = lead.lead_owner or lead.owner
        emp = frappe.db.get_value(
            "Employee",
            {"user_id": user_id},
            ["branch", "custom_region", "custom_zone", "sol_id"],
            as_dict=True,
        )

        if emp and emp.branch and emp.branch in valid_branches:
            frappe.db.set_value(
                "Lead",
                lead.name,
                {
                    "custom_branch": emp.branch,
                    "custom_region": emp.custom_region,
                    "custom_zone": emp.custom_zone,
                    "sol_id": emp.sol_id,
                },
                update_modified=False,
            )
            updated += 1
            continue

        cleaned = re.sub(r"\s+branch$", "", lead.custom_branch.strip(), flags=re.IGNORECASE)
        if cleaned in valid_branches:
            frappe.db.set_value("Lead", lead.name, "custom_branch", cleaned, update_modified=False)
            updated += 1

    frappe.db.commit()
    print(f"Updated {updated} old Lead(s) with valid branch names.")
