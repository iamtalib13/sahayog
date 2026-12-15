# Copyright (c) 2026, Sahayog and contributors
# For license information, please see license.txt
#
# Branch Visit Report — form definition (RBB + JLL).
# The whole paper form lives here as data so that the DocType only needs
# ONE generic child table (BVR Checklist Row). Adding/renaming a row is a
# one-line change here, not a schema change.

DIVISIONS = ("Retail Branch Banking", "JLL")

PURPOSES = (
    "Branch Visit",
    "Field Observation",
    "Process Observation",
    "Training Need Identification",
    "Follow-up",
)

RATINGS = ("Excellent", "Good", "Satisfactory", "Needs Improvement")
BRANCH_RATINGS = ("Green", "Amber", "Red")
FOLLOW_UPS = ("Open", "In Progress", "Closed")
PRIORITIES = ("High", "Medium", "Low")

YES_NO = ("Yes", "No", "Not Applicable")
ENV_STATUS = ("Excellent", "Good", "Satisfactory", "Needs Improvement", "Yes", "Mostly", "No", "Not Applicable")
POLICY_STATUS = ("Yes", "Partial", "No", "Good", "Poor", "Not Applicable")
LMS_STATUS = ("Good", "Partial", "Poor", "Completed", "Pending", "Yes", "No", "Not Applicable")
CAPABILITY = ("Excellence", "Good", "Needs Improvement", "Critical Gap")
INTERVENTIONS = (
    "Classroom Training",
    "Branch Coaching",
    "Field Coaching",
    "On-the-Job Training",
    "Refresher Training",
    "LMS Learning",
    "Demonstration / Teach-Back",
    "Job Aid / Process Guide",
    "BM Coaching",
    "Follow-up Branch Visit",
)
METHODS = ("Explanation", "Demonstration", "Practice", "Teach-Back", "Coaching")


def canon_geo(value):
    """'Zone -1' / 'ZONE-1' / 'zone-1' -> 'ZONE-1' (canonical zone/region form)."""
    if not value:
        return ""
    return "".join(str(value).split()).upper()


def _rows(items):
    """[(label, value_options, status_options), ...] -> row dicts."""
    out = []
    for item in items:
        if isinstance(item, str):
            out.append({"label": item})
        else:
            label, value_options, status_options = (list(item) + [None, None])[:3]
            row = {"label": label}
            if value_options:
                row["value_options"] = list(value_options)
            if status_options:
                row["status_options"] = list(status_options)
            out.append(row)
    return out


# ---------------------------------------------------------------------------
# Retail Branch Banking
# ---------------------------------------------------------------------------
RBB_SECTIONS = [
    {
        "title": "Team Vintage",
        "fields": ["value"],
        "rows": _rows([
            "BM",
            "BOM",
            "BCM",
            "Overall Vintage of Other Resources",
        ]),
    },
    {
        "title": "1. BM / BOM Managerial Capability",
        "fields": ["remarks"],
        "rows": _rows([
            "Was the Morning huddle conducted?",
            "What aspects are discussed in the huddles?",
            "Does the sales team join in the branch Huddle?",
            "Is the BM/BOM/BCM aware of the performance gap between the best performers, moderate & weak performers within team?",
            "What efforts are made to elevate the team performance by BM/BCM & BOM?",
            "Any challenges being faced by BM/BCM/BOM on people performance?",
            "Does the BM/BSM/BCM display clear understanding of Target & Incentive?",
            "Does the BM/BOM/BCM display clear understanding of role based KRA & KPI?",
            "Is the BM/BOM/BCM aware of the incentive / target achievement of their team member?",
        ]),
    },
    {
        "title": "2. Knowledge & Skills",
        "fields": ["remarks"],
        "rows": _rows([
            "Understanding on Target & Incentive",
            "How do you ensure impeccable service to customer / how do you engage with the customer?",
            "Preparation Done for the Day for sales Call?",
            "Is the feedback shared by BOM/BCM/BM post sales call for team member development?",
            "How frequently do you contact customers / SS / VS in a month?",
        ]),
    },
    {
        "title": "3. Networking the Branch",
        "fields": ["remarks"],
        "rows": _rows([
            "SMBG monthly meeting have been conducted in the branch on monthly basis?",
            "How often you observe other teams networking with each other?",
            "List of Best practice followed in the branches?",
        ]),
    },
    {
        "title": "4. Learning & Development",
        "fields": ["remarks"],
        "rows": _rows([
            "BBMC / LTO / S-ONE or any other trainings attended by branch team member?",
            "Were they aware of Sahayog Values?",
            "Were they aware about different avenues for self-development such as SLU-LMS modules, different circulars and official links?",
            "Any branch level initiative in place to support development of the team member? E.g. BRM reading, Process Reading, FAQs, Impulsive hurdles, LMS module completion",
        ]),
    },
    {
        "title": "5. Challenges",
        "fields": ["remarks"],
        "rows": _rows([
            "Any specific challenges faced on the knowledge or skill gap in the team and how you plan to fulfill it?",
        ]),
    },
    {
        "title": "6. Sales Productivity Insights",
        "fields": ["remarks"],
        "rows": _rows([
            "Business (Branch Monthly Target vs Actual MTD, SMBG SS Target vs Actual, Sanction Ratio, Average Productivity of RO/BDE/BDO)",
            "Sourcing (No. of SS / VS per BDO/BDE in month, Active no. of SS / VS in a branch)",
        ]),
    },
]

# ---------------------------------------------------------------------------
# JLL
# ---------------------------------------------------------------------------
JLL_SECTIONS = [
    {
        "title": "2. Branch Business & Portfolio Snapshot",
        "fields": ["value", "remarks"],
        "rows": _rows([
            "Active Client Base",
            "Maturity Client Base",
            "Total Client Base",
            "Active POS",
            "Maturity OD POS",
            "Total POS",
            "Zero Client Center",
            "Number of Center in OD",
            "Number of Center Regular",
            "Partial OD Center",
            "Total Center",
        ]),
    },
    {
        "title": "3. Employee / Manpower Status",
        "fields": ["value", "remarks"],
        "rows": _rows([
            "Actual Head Count (EMP)",
            "Employees Present",
            "Employees Absent",
            "New Joiners",
        ]),
    },
    {
        "title": "5. Critical Observation & Compliance Check",
        "fields": ["remarks"],
        "rows": _rows([
            "Critical Process Gap",
            "Compliance / Audit Risk",
            "Customer / Client Risk",
            "Documentation Gap",
            "Behavioral / Communication Gap",
            "Best Practice Observed",
        ]),
    },
    {
        "title": "6. Branch Environment",
        "fields": ["status", "remarks"],
        "rows": _rows([
            ("Employee Relations in Branch", None, ENV_STATUS),
            ("Relationship between Staff & BM", None, ENV_STATUS),
            ("Treatment of Women Employees", None, ENV_STATUS),
            ("Branch Discipline", None, ENV_STATUS),
            ("Customer / Client Orientation", None, ENV_STATUS),
            ("Teamwork & Coordination", None, ENV_STATUS),
            ("Work Planning & Time Management", None, ENV_STATUS),
            ("Employees able to complete work by 6:30 PM", None, YES_NO),
        ]),
    },
    {
        "title": "7. Policy & Communication Awareness",
        "fields": ["status", "remarks"],
        "rows": _rows([
            ("Process Changes Communicated to Staff", None, POLICY_STATUS),
            ("Staff Aware of Latest Process, Policy / Circular Updates", None, POLICY_STATUS),
            ("HR Policy Awareness", None, POLICY_STATUS),
            ("Any HR Policy Clarification Required", None, POLICY_STATUS),
        ]),
    },
    {
        "title": "8. LMS & Digital Learning Usage",
        "fields": ["status", "remarks"],
        "rows": _rows([
            ("Staff Login / LMS Access", None, LMS_STATUS),
            ("Assigned Courses Completed", None, LMS_STATUS),
            ("JLL Audit & Observation", None, LMS_STATUS),
            ("Vigilance & Surveillance", None, LMS_STATUS),
            ("Village Survey", None, LMS_STATUS),
            ("House Visit", None, LMS_STATUS),
            ("Center Creation & Client Addition", None, LMS_STATUS),
            ("CGT", None, LMS_STATUS),
            ("GRT", None, LMS_STATUS),
            ("Loan Disbursement", None, LMS_STATUS),
            ("Center Meeting", None, LMS_STATUS),
            ("LUC", None, LMS_STATUS),
            ("Glow Application", None, LMS_STATUS),
            ("Trucell Application", None, LMS_STATUS),
            ("Other Mandatory Video", None, LMS_STATUS),
            "LMS Gap Identified",
            "LMS Support Required",
        ]),
    },
    {
        "title": "9. JLL Register Verification",
        "fields": ["value", "status", "remarks"],
        "rows": _rows([
            (label, YES_NO, YES_NO) for label in (
                "Bank / Cash Movement Register",
                "Receipt Register",
                "Loan Disbursement Register",
                "Staff Field Movement Register",
                "Staff Meeting Register",
                "Center Meeting Visit Register",
                "Inward / Outward Register",
                "Branch Key Register",
                "Staff Information Register",
                "RD / SA Form Register",
                "Insurance Death Claim Register",
                "Fix Asset Register",
                "Visitor Register",
                "Customer Complaint Register",
                "Branch Monitoring Register",
                "Specimen Register",
                "Digital Collection Register",
                "Revenue Stamp Register",
                "Any Other Register",
            )
        ]),
    },
    {
        "title": "10. Loan Disbursement File (Per FO One Center Check)",
        "fields": ["label", "value", "row_date", "remarks"],
        "repeat": True,
        "placeholders": {
            "label": "Field Officer Name",
            "value": "Center Name",
            "row_date": "DB Date",
            "remarks": "Observation",
        },
    },
    {
        "title": "11. Office Chart",
        "fields": ["value", "status", "remarks"],
        "rows": _rows([
            (label, YES_NO, YES_NO) for label in (
                "Collection Chart",
                "Route Map Chart",
                "Tahsil Map",
                "Problematic Block Village List",
            )
        ]),
    },
    {
        "title": "12. JLL Field Manual Check",
        "fields": ["label", "value", "status", "remarks"],
        "repeat": True,
        "placeholders": {
            "label": "FO / RO Name",
            "value": "Available",
            "status": "Checked by Supervisor",
            "remarks": "Observation",
        },
    },
    {
        "title": "13. Training Topics Delivered",
        "fields": ["status"],
        "rows": _rows([
            (label, None, ("Yes", "No")) for label in (
                "Orientation on Sahayog Journey & Top Leaders",
                "Proper arrangement and maintenance of Center Meeting files",
                "Conducting Center Meetings as per company guidelines",
                "CGT process and the correct method of conducting CGT",
                "House Visit process",
                "Glow Form filling process (Income & Expenses)",
                "Audit Observation discussion",
                "Field Officer (FO) Incentive calculation",
                "ESIC Insurance process and benefits",
                "ICICI Insurance process and benefits",
                "Other income source discussion",
                "Required KYC documents for Loan processing",
                "Highest Education Policy",
                "Branch Register maintenance",
                "Collection Chart, Route Map Chart and Business Chart maintenance",
                "LMS Videos: Audit Observation, POS, Vigilance & Surveillance",
                "General discussion on branch challenges and practical solutions",
                "Other",
            )
        ]),
    },
    {
        "title": "14. Employee Capability Assessment",
        "fields": ["status", "remarks"],
        "rows": _rows([
            (label, None, CAPABILITY) for label in (
                "Product / Process Knowledge",
                "JLL Process Knowledge",
                "Field Process Execution",
                "Documentation Accuracy",
                "Customer Handling",
                "Compliance Awareness",
                "Problem Solving",
                "Professional Behaviour",
            )
        ]),
    },
    {
        "title": "15. Training Need Identification (TNI)",
        "fields": ["label", "value", "responsible", "status", "remarks"],
        "repeat": True,
        "value_options": INTERVENTIONS,
        "status_options": PRIORITIES,
        "placeholders": {
            "label": "Training Need Identified",
            "value": "Proposed Intervention",
            "responsible": "Target Employee / Role",
            "status": "Priority",
            "remarks": "Remarks",
        },
    },
    {
        "title": "16. Immediate Training Provided During Visit",
        "fields": ["label", "value", "responsible", "remarks"],
        "repeat": True,
        "value_options": METHODS,
        "placeholders": {
            "label": "Topic / Process",
            "value": "Method Used",
            "responsible": "Employee / Team",
            "remarks": "Outcome / Trainer Remarks",
        },
    },
    {
        "title": "17. Action Plan & Follow-up",
        "fields": ["label", "value", "responsible", "row_date", "status", "remarks"],
        "repeat": True,
        "status_options": FOLLOW_UPS,
        "placeholders": {
            "label": "Observation / Gap",
            "value": "Corrective Action",
            "responsible": "Responsibility",
            "row_date": "Target Date",
            "status": "Follow-up Status",
            "remarks": "Remarks",
        },
    },
    {
        "title": "18. Overall Trainer Assessment",
        "fields": ["status", "remarks"],
        "rows": _rows([
            ("Overall Branch Process Compliance", None, RATINGS),
            ("Overall Employee Capability", None, RATINGS),
            ("Field Execution Quality", None, RATINGS),
            ("Learning & Development Requirement", None, ("Low", "Moderate", "High", "Critical")),
            ("Need for Repeat / Follow-up Visit", None, YES_NO),
            "Trainer's Overall Remarks",
        ]),
    },
]

SPECS = {
    "Retail Branch Banking": {
        "division": "Retail Branch Banking",
        "label": "Retail Branch Banking",
        "sections": RBB_SECTIONS,
        "staff": False,
        "center_visits": False,
    },
    "JLL": {
        "division": "JLL",
        "label": "JLL",
        "sections": JLL_SECTIONS,
        "staff": True,
        "center_visits": True,
    },
}


def get_spec(division):
    """Form definition for a division (safe copy, JSON friendly)."""
    spec = SPECS.get(division)
    if not spec:
        return {"division": division, "sections": [], "staff": False, "center_visits": False}
    return spec


def division_choices():
    return [{"value": d, "label": SPECS[d]["label"]} for d in DIVISIONS]


def seed_details(division):
    """Fixed rows of a division, ready to be inserted as BVR Checklist Row."""
    rows = []
    idx = 0
    for section in get_spec(division)["sections"]:
        if section.get("repeat"):
            continue
        for row in section.get("rows") or []:
            idx += 1
            rows.append(
                {
                    "doctype": "BVR Checklist Row",
                    "idx": idx,
                    "section": section["title"],
                    "label": row["label"],
                }
            )
    return rows


def build_sections(doc):
    """Merge saved rows with the spec so a print/export shows the full form.

    Returns [{title, fields, rows:[{label, value, status, responsible, date, remarks}]}]
    """
    spec = get_spec(doc.get("division"))
    saved = []
    for row in doc.get("details") or []:
        data = row.as_dict() if hasattr(row, "as_dict") else dict(row)
        saved.append(data)

    by_section = {}
    for row in saved:
        by_section.setdefault((row.get("section") or "").strip(), []).append(row)

    out = []
    for section in spec.get("sections") or []:
        title = section["title"]
        fields = section["fields"]
        rows_raw = by_section.get(title, [])
        if section.get("repeat"):
            rows = []
            for row in rows_raw:
                item = {"label": row.get("label") or ""}
                for field in fields:
                    if field != "label":
                        item[field] = row.get(field) or ""
                if any((item.get(f) or "").strip() for f in fields):
                    rows.append(item)
        else:
            saved_by_label = {(r.get("label") or "").strip(): r for r in rows_raw}
            rows = []
            for spec_row in section.get("rows") or []:
                row = saved_by_label.get(spec_row["label"].strip(), {})
                item = {"label": spec_row["label"]}
                for field in fields:
                    if field != "label":
                        item[field] = row.get(field) or ""
                rows.append(item)
        out.append({"title": title, "fields": fields, "rows": rows})
    return out
