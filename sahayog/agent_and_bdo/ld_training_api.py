# Copyright (c) 2026, Developer Team and contributors
# For license information, please see license.txt
#
# L&D Training Calendar — Backend API (Frontend: sahayog/www/training.html)
# Operates on the dedicated `Training` doctype (Meeting is NOT used here).

import calendar
import re

import frappe
from frappe import _

from sahayog.agent_and_bdo.doctype.training.training import (
    COMPLETION_FIELDS,
    get_training_status,
)
from sahayog.agent_and_bdo.ld_holidays import (
    compute_scheduled_dates,
    count_training_days,
    evaluate_training_holidays,
    parse_scheduled_dates,
    warnings_for_training,
)

ADMIN_ROLES = {"L&D Admin", "System Manager", "Administrator"}
TRAINER_ROLES = {"Trainer", "Trainer Head"}
MANAGER_ROLES = {"L&D Manager"}

# Event payload fields expected by the calendar frontend
CALENDAR_FIELDS = [
    "name", "training_program", "from_date", "to_date", "start_time", "end_time",
    "trainer", "training_location", "training_type", "zone", "region", "district", "branch",
    "is_adhoc", "docstatus", "status", "trainer_remarks", "number_of_participants",
    "number_of_participants_attended",
    "program_duration_hours",
    "training_delivered", "attendance_marked",
    "pre_assessment_taken", "post_assessment_taken", "feedback_taken",
    "status_override", "postponed_on", "postponement_reason",
    "cancelled_on", "cancellation_reason",
    "original_from_date", "original_to_date", "original_start_time", "original_end_time",
    "scheduled_dates",
]
# Budget fields are read from the DB but only exposed to L&D Admin / System Manager
BUDGET_FIELDS = ["budget_amount", "actual_expense"]


def _get_geographies_map(training_names):
    """Return {training_name: [ {branch, zone, region, district}, ... ] }."""
    if not training_names:
        return {}
    placeholders = ", ".join(["%s"] * len(training_names))
    rows = frappe.db.sql(
        f"SELECT parent, branch, zone, region, district "
        f"FROM `tabTraining Geography` WHERE parent IN ({placeholders}) ORDER BY idx ASC",
        training_names,
        as_dict=True,
    )
    out = {name: [] for name in training_names}
    for r in rows:
        out[r.parent].append({
            "branch": r.branch or "",
            "zone": r.zone or "",
            "region": r.region or "",
            "district": r.district or "",
        })
    return out


def _geography_matches(geos, zone=None, region=None, district=None, branch=None):
    if not zone and not region and not district and not branch:
        return True
    if geos:
        for g in geos:
            if zone and (g.get("zone") or "").strip().lower() != zone.strip().lower():
                continue
            if region and (g.get("region") or "").strip().lower() != region.strip().lower():
                continue
            if district and (g.get("district") or "").strip().lower() != district.strip().lower():
                continue
            if branch and (g.get("branch") or "").strip().lower() != branch.strip().lower():
                continue
            return True
        return False
    return True


def _region_match(stored, wanted):
    """Region-filter match for the legacy `region` field, which may hold one
    region, a comma-separated list ("REGION-2, REGION-3"), or "All"
    (bulk-upload multi-region). Blank stays blank = no specific match."""
    if not wanted:
        return True
    toks = [t.strip() for t in str(stored or "").split(",") if t.strip()]
    if not toks:
        return False
    lw = str(wanted).strip().lower()
    for t in toks:
        tl = t.lower()
        if tl == "all":
            return True
        if tl == lw:
            return True
    return False


def _geo_sql(col, val, param_key, params):
    if col == "region":
        # Legacy `region` may be "All" or a comma list — match the exact value,
        # the All wildcard, or any list position (plus multi-branch rows).
        params[param_key] = val
        params[param_key + "_all"] = "All"
        params[param_key + "_start"] = f"{val}, %"
        params[param_key + "_mid"] = f"%, {val}, %"
        params[param_key + "_end"] = f"%, {val}"
        return (
            f"(t.{col} = %({param_key})s OR t.{col} = %({param_key}_all)s "
            f"OR t.{col} LIKE %({param_key}_start)s "
            f"OR t.{col} LIKE %({param_key}_mid)s "
            f"OR t.{col} LIKE %({param_key}_end)s OR EXISTS "
            f"(SELECT 1 FROM `tabTraining Geography` tg "
            f"WHERE tg.parent = t.name AND tg.{col} = %({param_key})s))"
        )
    params[param_key] = val
    return (
        f"(t.{col} = %({param_key})s OR EXISTS "
        f"(SELECT 1 FROM `tabTraining Geography` tg "
        f"WHERE tg.parent = t.name AND tg.{col} = %({param_key})s))"
    )


def _is_admin():
    return bool(ADMIN_ROLES & set(frappe.get_roles(frappe.session.user)))


def _is_trainer():
    return bool(TRAINER_ROLES & set(frappe.get_roles(frappe.session.user)))


def _is_manager():
    # Frappe's Administrator/admin roles inherit all roles; never let manager
    # scoping override admin behavior.
    return not _is_admin() and bool(
        MANAGER_ROLES & set(frappe.get_roles(frappe.session.user))
    )


def _reportee_tree_ids(root_employee_id):
    """All reportees under root (all levels, any status), cycle-safe.

    The root employee itself is excluded from the result.
    """
    if not root_employee_id:
        return []
    rows = frappe.db.get_all(
        "Employee",
        fields=["name", "reports_to"],
        limit_page_length=0,
    )
    children = {}
    for r in rows:
        if r.reports_to:
            children.setdefault(r.reports_to, []).append(r.name)
    seen = {root_employee_id}
    out = []
    stack = list(children.get(root_employee_id, []))
    while stack:
        emp_id = stack.pop()
        if emp_id in seen:
            continue
        seen.add(emp_id)
        out.append(emp_id)
        stack.extend(children.get(emp_id, []))
    return out


def _my_manager_team_ids():
    """Recursive reportees (Employee ids) for L&D Manager (cached per request)."""
    cache_key = "_ld_manager_team_ids_" + str(frappe.session.user)
    if hasattr(frappe.local, cache_key):
        return getattr(frappe.local, cache_key)
    me = _my_employee_id()
    ids = _reportee_tree_ids(me) if me else []
    setattr(frappe.local, cache_key, ids)
    return ids


def _my_manager_team_scope():
    """Ids / names / user_ids of all reportees for L&D Manager scoping."""
    cache_key = "_ld_manager_team_scope_" + str(frappe.session.user)
    if hasattr(frappe.local, cache_key):
        return getattr(frappe.local, cache_key)
    ids = _my_manager_team_ids()
    names = []
    user_ids = []
    if ids:
        rows = frappe.db.get_all(
            "Employee",
            filters={"name": ["in", ids]},
            fields=["name", "employee_name", "user_id"],
            limit_page_length=0,
        )
        for r in rows:
            if r.employee_name and r.employee_name not in names:
                names.append(r.employee_name)
            if r.user_id and r.user_id not in user_ids:
                user_ids.append(r.user_id)
    keys = list(dict.fromkeys(list(ids) + names))
    scope = {
        "ids": list(ids),
        "names": names,
        "user_ids": user_ids,
        "keys": keys,
    }
    setattr(frappe.local, cache_key, scope)
    return scope


def _manager_can_access_training(info):
    """True when the training belongs to an L&D Manager's reportees.

    Matches the trainer (employee id or name) or the creator (reportee user).
    Fails closed when the manager has no reportees.
    """
    scope = _my_manager_team_scope()
    keys = set(scope.get("keys") or [])
    user_ids = set(scope.get("user_ids") or [])
    if not keys and not user_ids:
        return False
    trainer = info.get("trainer") if hasattr(info, "get") else getattr(info, "trainer", None)
    owner = info.get("owner") if hasattr(info, "get") else getattr(info, "owner", None)
    return bool(
        (trainer and trainer in keys)
        or (owner and owner in user_ids)
    )


def _manager_or_filters():
    """frappe.db.get_all OR-filters scoped to the manager's reportees."""
    scope = _my_manager_team_scope()
    parts = []
    if scope.get("keys"):
        parts.append(["trainer", "in", scope["keys"]])
    if scope.get("user_ids"):
        parts.append(["owner", "in", scope["user_ids"]])
    if not parts:
        # Fail closed: a manager with no reportees must never see all data.
        parts.append(["name", "=", "__ld_manager_no_reportees__"])
    return parts


def _manager_trainer_allowed(trainer_keys):
    keys = set(_my_manager_team_scope().get("keys") or [])
    return bool(keys & set(trainer_keys or []))


def _assert_manager_trainer(trainer):
    value = (trainer or "").strip()
    if not value:
        frappe.throw(_("Select a trainer from your team."))
    if value not in set(_my_manager_team_scope().get("keys") or []):
        frappe.throw(
            _("You can assign trainings only to trainers who report to you."),
            frappe.PermissionError,
        )


def _my_trainer_name():
    """Employee name linked to the current user (trainer identity for scoping)."""
    return frappe.db.get_value("Employee", {"user_id": frappe.session.user}, "employee_name")


def _owner_scope():
    """Scope visibility: admins all; L&D Managers their reportees; trainers own."""
    if _is_admin():
        return {}
    if _is_manager():
        return _manager_or_filters()
    if not _is_trainer():
        return {}
    scope = {"owner": frappe.session.user}
    trainer_name = _my_trainer_name()
    if trainer_name:
        scope["trainer"] = trainer_name
    return scope


def _owner_scope_sql(params, prefix="scope"):
    """SQL equivalent of _owner_scope() for raw-SQL reports.

    Returns a condition string ("" for admins). Non-admin non-trainers are
    rejected by callers before reaching here.
    """
    if _is_admin():
        return ""
    if _is_manager():
        scope = _my_manager_team_scope()
        parts = []
        if scope.get("keys"):
            params[prefix + "_mgr_trainer"] = scope["keys"]
            parts.append(f"t.trainer IN %({prefix}_mgr_trainer)s")
        if scope.get("user_ids"):
            params[prefix + "_mgr_owner"] = scope["user_ids"]
            parts.append(f"t.owner IN %({prefix}_mgr_owner)s")
        # Fail closed if the manager has no reportees.
        return "(" + " OR ".join(parts) + ")" if parts else "1=0"
    scope = _owner_scope()
    if not scope:
        return ""
    parts = []
    if scope.get("owner"):
        params[prefix + "_owner"] = scope["owner"]
        parts.append(f"t.owner = %({prefix}_owner)s")
    if scope.get("trainer"):
        params[prefix + "_trainer"] = scope["trainer"]
        parts.append(f"t.trainer = %({prefix}_trainer)s")
    return "(" + " OR ".join(parts) + ")"


def _pref_geo_scope():
    """Current user's geography access from Report Preference (Permission Mgr).

    Returns None when unrestricted (L&D Admin / Trainer, or no/disabled/empty
    preference), else {"zones": set, "regions": set, "districts": set,
    "sols": set} in TRAINING vocab (zones/regions digit-normalised, HO kept
    as-is). Training rows match when ANY of their geographies (or legacy
    fields) intersects the allowed sets.

    Trainers and L&D Admins are intentionally exempt from the Permission
    Manager geography restriction. Trainers still see only their own /
    assigned trainings via ``_owner_scope()``; Admins see everything.
    """
    import re as _re
    if _is_admin() or _is_trainer() or _is_manager():
        return None
    pref_name = frappe.db.get_value("Report Preference", {"user": frappe.session.user}, "name")
    if not pref_name and frappe.db.exists("Report Preference", frappe.session.user):
        pref_name = frappe.session.user
    if not pref_name:
        return None
    try:
        doc = frappe.get_doc("Report Preference", pref_name)
    except Exception:
        return None
    if not doc.get("enabled"):
        return None

    def _digits(s):
        m = _re.findall(r"\d+", str(s or ""))
        return m[0].lstrip("0") or "0" if m else None

    def _norm_region(s):
        s = str(s or "").strip()
        if s.lower() in ("ho", "head office", "h.o."):
            return "HO"
        d = _digits(s)
        return d if d is not None else s.strip().lower()

    def _norm_zone(s):
        d = _digits(s)
        return d if d is not None else str(s or "").strip().lower()

    zones, regions, districts, sols = set(), set(), set(), set()
    dzones, dregions, ddistricts, dsols = [], [], [], []
    for d in doc.get("zone", []):
        if not d.zone:
            continue
        z = _norm_zone(d.zone)
        if z is None:
            continue
        zones.add(z)
        dz = ("ZONE-" + z) if z[:1].isdigit() else str(d.zone).strip()
        if dz not in dzones:
            dzones.append(dz)
    for d in doc.get("region", []):
        if not d.region:
            continue
        r = _norm_region(d.region)
        if r is None:
            continue
        regions.add(r)
        dr = "HO" if r == "HO" else (("REGION-" + r) if r[:1].isdigit() else str(d.region).strip())
        if dr not in dregions:
            dregions.append(dr)
    for d in doc.get("district", []):
        if not d.district:
            continue
        v = str(d.district).strip()
        districts.add(v.lower())
        if v not in ddistricts:
            ddistricts.append(v)
    for d in doc.get("sol_id", []):
        if not d.sol_id:
            continue
        v = str(d.sol_id).strip()
        sols.add(v)
        if v not in dsols:
            dsols.append(v)
    zones.discard(None)
    regions.discard(None)
    if not (zones or regions or districts or sols):
        return None
    return {
        "zones": zones, "regions": regions, "districts": districts, "sols": sols,
        "display": {"zones": dzones, "regions": dregions, "districts": ddistricts, "branches": dsols},
    }


@frappe.whitelist()
def get_my_access_scope():
    """Current user's geo access (training vocab) for prefilling UI filters."""
    scope = _pref_geo_scope()
    empty = {"restricted": False, "zones": [], "regions": [], "districts": [], "branches": []}
    if not scope:
        return empty
    d = scope.get("display", {})
    return {
        "restricted": True,
        "zones": d.get("zones", []),
        "regions": d.get("regions", []),
        "districts": d.get("districts", []),
        "branches": d.get("branches", []),
    }


def _in_pref_geo(geos, legacy, scope):
    """True when a training (geographies list + legacy row) is inside the
    user's Report Preference access. Empty scope handled by caller (None)."""
    import re as _re

    def _zdigits(s):
        m = _re.findall(r"\d+", str(s or ""))
        return (m[0].lstrip("0") or "0") if m else None

    def _zmatch(val):
        d = _zdigits(val)
        v = d if d is not None else str(val or "").strip().lower()
        return v in scope["zones"]

    def _rmatch(val):
        toks = [t.strip() for t in str(val or "").split(",") if t.strip()]
        if not toks:
            return False
        for tok in toks:
            if tok.lower() == "all":
                return True
            if tok.lower() in ("ho", "head office", "h.o."):
                v = "HO"
            else:
                d = _zdigits(tok)
                v = d if d is not None else tok.lower()
            if v in scope["regions"]:
                return True
        return False

    candidates = []
    for g in geos or []:
        candidates.append(g)
    if legacy is not None:
        candidates.append({
            "branch": legacy.branch or "",
            "zone": legacy.zone or "",
            "region": legacy.region or "",
            "district": legacy.district or "",
        })
    for c in candidates:
        if scope["sols"] and (c.get("branch") or "") in scope["sols"]:
            return True
        if scope["zones"] and _zmatch(c.get("zone")):
            return True
        if scope["regions"] and _rmatch(c.get("region")):
            return True
        if scope["districts"] and str(c.get("district") or "").strip().lower() in scope["districts"]:
            return True
    return False


def _safe_year_month(year, month):
    try:
        year = int(year)
        month = int(month)
    except (TypeError, ValueError):
        today = frappe.utils.getdate()
        year, month = today.year, today.month
    if month < 1 or month > 12:
        today = frappe.utils.getdate()
        year, month = today.year, today.month
    if year < 2000 or year > 2100:
        year = frappe.utils.getdate().year
    return year, month


def _format_time(t):
    if not t:
        return ""
    try:
        return frappe.utils.get_time(t).strftime("%I:%M %p")
    except Exception:
        return str(t) if t else ""


def _resolve_training_times(start_t, end_t, duration_hours):
    """Return formatted (start_time, end_time), auto-calculating from 10:00 AM if missing but duration is given."""
    st_fmt = _format_time(start_t)
    et_fmt = _format_time(end_t)
    if (not st_fmt or not et_fmt) and duration_hours:
        try:
            h = float(duration_hours)
            if h > 0:
                if not st_fmt:
                    st_fmt = "10:00 AM"
                if not et_fmt:
                    start_sec = 10 * 3600
                    end_sec = min(18 * 3600, start_sec + int(round(h * 3600)))
                    eh = end_sec // 3600
                    em = (end_sec % 3600) // 60
                    ap = "AM" if eh < 12 else "PM"
                    hr = eh % 12 or 12
                    et_fmt = f"{hr}:{em:02d} {ap}"
        except (ValueError, TypeError):
            pass
    return st_fmt, et_fmt


def _normalize_time(t):
    """Accept '9:30 AM' / '14:00' and return a 24h HH:MM:SS value for the Time field."""
    if not t:
        return None
    t = str(t).strip()
    if ":" not in t:
        return None
    m = re.match(r"^(\d{1,2})(?::(\d{2}))?(?::(\d{2}))?\s*([AaPp][Mm])?$", t)
    if not m:
        return t
    h, mi, sec, ap = int(m.group(1)), int(m.group(2) or 0), int(m.group(3) or 0), (m.group(4) or "").upper()
    if ap == "PM" and h < 12:
        h += 12
    if ap == "AM" and h == 12:
        h = 0
    if h > 23 or mi > 59 or sec > 59:
        return t
    return f"{h:02d}:{mi:02d}:{sec:02d}"


@frappe.whitelist()
def get_user_role_info():
    """Current user's L&D role context + linked Employee geo (for filtered views)."""
    roles = frappe.get_roles(frappe.session.user)
    employee = frappe.db.get_value(
        "Employee",
        {"user_id": frappe.session.user},
        ["name", "employee_name", "custom_zone", "custom_region", "custom_district", "sahayog_branch"],
        as_dict=True,
    )
    is_admin = _is_admin()
    is_manager = _is_manager()
    if is_manager and not is_admin:
        team_ids = _my_manager_team_ids()
    else:
        team_ids = _my_team_ids()
    user_roles = set(roles)
    manager_team = []
    if is_manager and not is_admin and team_ids:
        manager_team = frappe.db.get_all(
            "Employee",
            filters={"name": ["in", team_ids]},
            fields=["name", "employee_name"],
            order_by="employee_name asc",
            limit_page_length=0,
        )
        manager_team = [
            {"id": e.name, "name": e.employee_name or e.name}
            for e in manager_team
        ]
    return {
        "user": frappe.session.user,
        "is_ld_admin": is_admin,
        "is_ld_manager": is_manager,
        "is_ld_trainer": _is_trainer(),
        "is_ld_viewer": "L&D Viewer" in roles,
        "employee": employee or {},
        "roles": roles,
        "manager_team": manager_team,
        "has_team": bool(team_ids),
        "team_count": len(team_ids),
        # Team Training tab: reportees + an L&D role (so no other team's
        # data is ever visible; grant via the existing L&D Viewer role).
        "can_see_team": bool(team_ids) and bool(
            user_roles & (ADMIN_ROLES | TRAINER_ROLES | MANAGER_ROLES | {"L&D Viewer"})
        ),
    }


@frappe.whitelist()
def get_training_programs():
    """Active Training Titles for the calendar's program dropdown."""
    rows = _get_training_title_rows()
    return [
        {
            "name": str(r.get("training_title") or "").strip(),
            "div": r.get("division") or "other",
            "division": r.get("division") or "",
            "category": r.get("category") or OTHER_TRAINING_CATEGORY,
            "aliases": _title_aliases(r.get("aliases")),
        }
        for r in rows
        if str(r.get("training_title") or "").strip()
    ]


@frappe.whitelist()
def add_training_title(title, division=None, category=None, aliases=None):
    """Create a Training Title master record from the calendar dialog (admin only)."""
    if not _is_admin():
        frappe.throw(_("Only L&D Admin can add training titles."), frappe.PermissionError)

    title = (title or "").strip()
    if not title:
        frappe.throw(_("Training title is required."))

    if frappe.db.sql(
        "SELECT name FROM `tabTraining Title` WHERE LOWER(training_title) = LOWER(%s) LIMIT 1",
        (title,),
    ):
        frappe.throw(_("Training title already exists."))

    existing_match = _resolve_training_title(title)
    if existing_match:
        frappe.throw(_("Training title or alias already exists."))

    allowed_categories = {"Functional Training", "Retail Asset Training", "SS Training", OTHER_TRAINING_CATEGORY}
    category = (category or OTHER_TRAINING_CATEGORY).strip()
    if category not in allowed_categories:
        frappe.throw(_("Invalid category: {0}").format(category))

    if division and not frappe.db.exists("Division", division):
        frappe.throw(_("Division not found: {0}").format(division))

    alias_lines = _title_aliases(aliases)
    doc = frappe.get_doc(
        {
            "doctype": "Training Title",
            "training_title": title,
            "division": division or None,
            "category": category,
            "aliases": "\n".join(alias_lines),
            "enabled": 1,
        }
    ).insert(ignore_permissions=True)
    return {
        "name": doc.training_title,
        "div": doc.division,
        "division": doc.division,
        "category": doc.category,
        "aliases": _title_aliases(doc.aliases),
    }


def _my_employee_id():
    """Employee id linked to the current user (None if not linked)."""
    return frappe.db.get_value("Employee", {"user_id": frappe.session.user}, "name")


def _my_team_ids():
    """Active reportees (Employee ids) of the current user. [] when not a team leader."""
    me = _my_employee_id()
    if not me:
        return []
    return frappe.db.get_all(
        "Employee",
        filters={"reports_to": me, "status": "Active"},
        pluck="name",
    ) or []


def _require_team_access():
    """Team Training APIs: reportees + an L&D role (Viewer/Admin/Trainer/Manager).

    Role grants eligibility, reportees scope the data — other teams' data
    is never visible. Grant access via the existing L&D Viewer role.
    """
    if _is_manager():
        team_ids = _my_manager_team_ids()
    else:
        team_ids = _my_team_ids()
    if not team_ids:
        frappe.throw(_("Team training view is available only for team leaders."))
    user_roles = set(frappe.get_roles(frappe.session.user))
    if not (user_roles & (ADMIN_ROLES | TRAINER_ROLES | MANAGER_ROLES | {"L&D Viewer"})):
        frappe.throw(_("You don't have permission to view team trainings. Ask your admin for the L&D Viewer role."))
    return team_ids


@frappe.whitelist()
def get_holidays(year, month):
    # Holidays for current user (Sundays + state-wise holiday list) for a month.
    # Priority: 1) Employee.holiday_list (manual override)
    #           2) State holiday list derived from employee's branch state
    #           3) Company default_holiday_list (last resort)
    year, month = _safe_year_month(year, month)
    last_day = calendar.monthrange(year, month)[1]
    holidays = {}
    for day in range(1, last_day + 1):
        d = frappe.utils.getdate(f"{year}-{month:02d}-{day:02d}")
        if d.weekday() == 6:
            holidays[str(d)] = "Sunday"

    # State (upper-cased from Sahayog Branch) -> Holiday List name prefix
    _STATE_PREFIX = {
        "MAHARASHTRA": "Maharashtra",
        "MADHYA PRADESH": "Madhya Pradesh",
        "KARNATAKA": "Karnataka",
        "UTTARAKHAND": "Uttarakhand",
        "HIMACHAL PRADESH": "Himachal Pradesh",
        "CHANDIGARH": "Chandigarh",
        "PUDUCHERRY": "Pondicherry",
        "JAMMU AND KASHMIR": "Jammu & Kashmir",
    }

    emp = frappe.db.get_value(
        "Employee",
        {"user_id": frappe.session.user},
        ["holiday_list", "company", "sahayog_branch"],
        as_dict=True,
    )

    holiday_list = None
    if emp:
        # 1. Use employee's explicitly set holiday_list
        if emp.holiday_list:
            holiday_list = emp.holiday_list

        # 2. Try state-wise holiday list from employee's branch
        if not holiday_list and emp.sahayog_branch:
            try:
                state = frappe.db.get_value("Sahayog Branch", emp.sahayog_branch, "state")
                if state:
                    prefix = _STATE_PREFIX.get(str(state).strip().upper())
                    if prefix:
                        # Try current year first, then any year for that state
                        cand = f"{prefix} - {year}"
                        if frappe.db.exists("Holiday List", cand):
                            holiday_list = cand
                        else:
                            # Fallback to any existing list for this state
                            holiday_list = frappe.db.get_value(
                                "Holiday List", {"name": ["like", f"{prefix} - %"]}, "name"
                            )
            except Exception:
                pass

        # 3. Last resort: company default holiday list
        if not holiday_list and emp.company:
            holiday_list = frappe.db.get_value("Company", emp.company, "default_holiday_list")

    if holiday_list:
        rows = frappe.db.sql(
            "SELECT holiday_date, description FROM `tabHoliday` WHERE parent=%(hl)s AND holiday_date BETWEEN %(start)s AND %(end)s",
            {"hl": holiday_list, "start": f"{year}-{month:02d}-01", "end": f"{year}-{month:02d}-{last_day:02d}"},
            as_dict=True,
        )
        for r in rows:
            d_str = str(r.holiday_date)[:10]
            # Overwrite Sunday with holiday description (more informative)
            holidays[d_str] = (r.description or "Holiday").strip() if r.description else "Holiday"
    return holidays


# ─────────────────────────────────────────────────────────────────────────────
# Calendar data
# ─────────────────────────────────────────────────────────────────────────────

@frappe.whitelist()
def get_calendar_data(year, month, zone=None, region=None, district=None, branch=None, trainer_id=None, program=None):
    """Trainings for a given month with status info, shaped for the calendar."""
    year, month = _safe_year_month(year, month)
    last_day = calendar.monthrange(year, month)[1]
    month_start = f"{year}-{month:02d}-01"
    month_end = f"{year}-{month:02d}-{last_day}"
    # Pad ±7 days so the visible grid's prev/next-month filler cells (and
    # week views spanning the boundary) also get their trainings.
    pad_start = str(frappe.utils.add_days(month_start, -7))
    pad_end = str(frappe.utils.add_days(month_end, 7))

    filters = {
        "docstatus": ["<", 2],
        # Any training whose date range overlaps the padded window
        "from_date": ["<=", pad_end],
    }
    scope_or_filters = _owner_scope()

    rows = frappe.db.get_all(
        "Training",
        filters=filters,
        or_filters=scope_or_filters,
        fields=CALENDAR_FIELDS + BUDGET_FIELDS,
        order_by="from_date asc, start_time asc",
    )
    # Keep only trainings that reach into (or end within) the padded window.
    # Missing to_date falls back to from_date (single-day).
    rows = [r for r in rows if str(r.to_date or r.from_date or "")[:10] >= pad_start]

    if trainer_id and str(trainer_id).strip():
        # Trainer-ID search: resolve the ID to employee names, then match
        # Training.trainer (which stores employee_name, not the ID).
        q = str(trainer_id).strip()
        names = frappe.db.get_all(
            "Employee",
            filters={"name": ["like", f"%{q}%"]},
            pluck="employee_name",
        )
        name_set = {n for n in (names or []) if n}
        rows = [r for r in rows if (r.trainer or "") in name_set]

    if program and str(program).strip():
        # Program search: case-insensitive substring match on training_program.
        q = str(program).strip().lower()
        rows = [r for r in rows if q in (r.training_program or "").lower()]

    # Enrich with geographies for post-filtering (supports multi-branch)
    geo_map = _get_geographies_map([r.name for r in rows])
    has_geo_filter = any([zone, region, district, branch])
    if has_geo_filter:
        filtered = []
        for r in rows:
            geos = geo_map.get(r.name, [])
            if geos:
                if not _geography_matches(geos, zone, region, district, branch):
                    continue
            else:
                if zone and (r.zone or "").strip().lower() != zone.strip().lower():
                    continue
                if region and not _region_match(r.region, region):
                    continue
                if district and (r.district or "").strip().lower() != district.strip().lower():
                    continue
                if branch and (r.branch or "").strip().lower() != branch.strip().lower():
                    continue
            filtered.append(r)
        rows = filtered

    # Report Preference access (Permission Manager): user only sees trainings
    # inside their allowed zones/regions/districts/branches. Intersects with
    # any explicit filters above; admins are unrestricted.
    _pref = _pref_geo_scope()
    if _pref:
        rows = [r for r in rows if _in_pref_geo(geo_map.get(r.name, []), r, _pref)]

    participants = _participant_counts([r.name for r in rows])
    show_budget = True

    out = []
    for r in rows:
        from_date = str(r.from_date or "")[:10]
        to_date = str(r.to_date or r.from_date or "")[:10]
        geos = geo_map.get(r.name, [])
        branches = [g["branch"] for g in geos if g["branch"]] if geos else ([r.branch] if r.branch else [])
        st_disp, et_disp = _resolve_training_times(r.start_time, r.end_time, r.program_duration_hours)
        out.append({
            "name": r.name,
            "date": from_date,
            "from_date": from_date,
            "to_date": to_date,
            "scheduled_dates": parse_scheduled_dates(r.scheduled_dates),
            "time": st_disp,
            "start_time": st_disp,
            "end_time": et_disp,
            "training_program": r.training_program or "",
            "trainer": r.trainer,
            "trainer_name": r.trainer or "",
            "training_location": r.training_location or "",
            "training_type": r.training_type or "",
            "zone": r.zone or "",
            "region": r.region or "",
            "district": r.district or "",
            "branch": r.branch or "",
            "geographies": geos,
            "branches": branches,
            "participants": participants.get(r.name, 0),
            "number_of_participants": r.number_of_participants or 0,
            "number_of_participants_attended": r.number_of_participants_attended or 0,
            "program_duration_hours": r.program_duration_hours or 0,
            "is_adhoc": r.is_adhoc or 0,
            "docstatus": r.docstatus,
            "status": get_training_status(r),
            "status_override": r.status_override or "",
            "postponed_on": str(r.postponed_on or "")[:10],
            "postponement_reason": r.postponement_reason or "",
            "cancelled_on": str(r.cancelled_on or "")[:10],
            "cancellation_reason": r.cancellation_reason or "",
            "original_from_date": str(r.original_from_date or "")[:10],
            "original_to_date": str(r.original_to_date or "")[:10],
            "original_start_time": _format_time(r.original_start_time),
            "original_end_time": _format_time(r.original_end_time),
            "training_delivered": r.training_delivered or 0,
            "attendance_marked": r.attendance_marked or 0,
            "pre_assessment_taken": r.pre_assessment_taken or 0,
            "post_assessment_taken": r.post_assessment_taken or 0,
            "feedback_taken": r.feedback_taken or 0,
            "trainer_remarks": r.trainer_remarks or "",
            "budget_amount": (r.budget_amount if show_budget else None),
            "actual_expense": (r.actual_expense if show_budget else None),
        })
    return out


@frappe.whitelist()
def get_training_list(
    status=None,
    zone=None,
    region=None,
    district=None,
    branch=None,
    from_date=None,
    to_date=None,
    search=None,
    is_adhoc=None,
    limit=500,
):
    """Flat, filterable list of training records for the Trainings tab."""
    filters = {"docstatus": ["<", 2]}
    scope_or_filters = _owner_scope()
    if from_date:
        filters["from_date"] = [">=", from_date]
    if to_date:
        filters["to_date"] = ["<=", to_date]
    if is_adhoc in ("1", "0"):
        filters["is_adhoc"] = int(is_adhoc)
    if search:
        filters["training_program"] = ["like", f"%{search}%"]

    rows = frappe.db.get_all(
        "Training",
        filters=filters,
        or_filters=scope_or_filters,
        fields=CALENDAR_FIELDS + BUDGET_FIELDS,
        order_by="from_date desc, start_time desc",
        limit_page_length=limit,
    )
    has_geo_filter = any([zone, region, district, branch])
    if has_geo_filter:
        geo_map = _get_geographies_map([r.name for r in rows])
        filtered = []
        for r in rows:
            geos = geo_map.get(r.name, [])
            if geos:
                if not _geography_matches(geos, zone, region, district, branch):
                    continue
            else:
                if zone and r.zone != zone:
                    continue
                if region and not _region_match(r.region, region):
                    continue
                if district and r.district != district:
                    continue
                if branch and r.branch != branch:
                    continue
            filtered.append(r)
        rows = filtered
    else:
        geo_map = _get_geographies_map([r.name for r in rows])

    # Report Preference access (Permission Manager) — same rule as calendar.
    _pref = _pref_geo_scope()
    if _pref:
        rows = [r for r in rows if _in_pref_geo(geo_map.get(r.name, []), r, _pref)]

    participants = _participant_counts([r.name for r in rows])
    show_budget = True
    req_status = (status or "").strip().lower().replace(" ", "") or None

    out = []
    for r in rows:
        st = (get_training_status(r) or "").strip().lower().replace(" ", "")
        if req_status and st != req_status:
            continue
        from_date_v = str(r.from_date or "")[:10]
        to_date_v = str(r.to_date or r.from_date or "")[:10]
        geos = geo_map.get(r.name, [])
        branches = [g["branch"] for g in geos if g["branch"]] if geos else ([r.branch] if r.branch else [])
        out.append({
            "name": r.name,
            "from_date": from_date_v,
            "to_date": to_date_v,
            "scheduled_dates": parse_scheduled_dates(r.scheduled_dates),
            "time": _format_time(r.start_time),
            "end_time": _format_time(r.end_time),
            "training_program": r.training_program or "",
            "trainer": r.trainer or "",
            "trainer_name": r.trainer or "",
            "training_location": r.training_location or "",
            "training_type": r.training_type or "",
            "zone": r.zone or "",
            "region": r.region or "",
            "district": r.district or "",
            "branch": r.branch or "",
            "geographies": geos,
            "branches": branches,
            "participants": participants.get(r.name, 0),
            "number_of_participants": r.number_of_participants or 0,
            "number_of_participants_attended": r.number_of_participants_attended or 0,
            "program_duration_hours": r.program_duration_hours or 0,
            "is_adhoc": r.is_adhoc or 0,
            "docstatus": r.docstatus,
            "status": st,
            "training_delivered": r.training_delivered or 0,
            "attendance_marked": r.attendance_marked or 0,
            "pre_assessment_taken": r.pre_assessment_taken or 0,
            "post_assessment_taken": r.post_assessment_taken or 0,
            "feedback_taken": r.feedback_taken or 0,
            "trainer_remarks": r.trainer_remarks or "",
            "budget_amount": (r.budget_amount if show_budget else None),
            "actual_expense": (r.actual_expense if show_budget else None),
        })
    return out


@frappe.whitelist()
def get_training_details(name):
    """Single training record (drawer view)."""
    if not _is_admin():
        info = frappe.db.get_value("Training", name, ["owner", "trainer"], as_dict=True) or {}
        if _is_manager():
            if not _manager_can_access_training(info):
                frappe.throw(_("You don't have permission to view this training."))
        elif _is_trainer():
            is_own = info.owner == frappe.session.user or (
                info.trainer and info.trainer == _my_trainer_name()
            )
            if not is_own:
                frappe.throw(_("You don't have permission to view this training."))
    doc = frappe.get_doc("Training", name)
    r = doc.as_dict()
    r["date"] = str(doc.from_date or "")[:10]
    r["from_date"] = str(doc.from_date or "")[:10]
    r["to_date"] = str(doc.to_date or doc.from_date or "")[:10]
    r["scheduled_dates"] = parse_scheduled_dates(doc.scheduled_dates)
    st_disp, et_disp = _resolve_training_times(doc.start_time, doc.end_time, doc.program_duration_hours)
    r["time"] = st_disp
    r["start_time"] = st_disp
    r["end_time"] = et_disp
    geos = []
    for g in (doc.get("geographies") or []):
        geos.append({
            "branch": g.branch or "",
            "zone": g.zone or "",
            "region": g.region or "",
            "district": g.district or "",
        })
    r["geographies"] = geos
    r["branches"] = [g["branch"] for g in geos if g["branch"]]
    participants_list = frappe.db.get_all(
        "Training Participant",
        filters={"parent": name},
        fields=["name", "reference_doctype", "agent_employee", "full_name", "attendance_status"],
        order_by="idx asc",
    )
    r["participant_list"] = participants_list
    r["participants"] = len(participants_list)
    # Ensure additional_to is included (new field for mail recipients)
    r["additional_to"] = doc.additional_to or ""
    # Budget visible to all roles (writes stay L&D Admin-only).
    return r


def _participant_counts(names):
    if not names:
        return {}
    placeholders = ", ".join(["%s"] * len(names))
    counts = {}
    for parent, count in frappe.db.sql(
        f"select parent, count(*) from `tabTraining Participant` "
        f"where parent in ({placeholders}) group by parent",
        names,
    ):
        counts[parent] = count
    return counts


# ─────────────────────────────────────────────────────────────────────────────
# Status overview (summary counts)
# ─────────────────────────────────────────────────────────────────────────────

@frappe.whitelist()
def get_status_overview(year, month, zone=None, region=None, district=None, branch=None):
    """Counts by calendar status for the month (matches get_training_status)."""
    year, month = _safe_year_month(year, month)
    last_day = calendar.monthrange(year, month)[1]

    filters = {
        "docstatus": ["<", 2],
        "from_date": ["<=", f"{year}-{month:02d}-{last_day}"],
    }
    scope_or_filters = _owner_scope()

    rows = frappe.db.get_all(
        "Training", filters=filters, or_filters=scope_or_filters, fields=["name", "from_date", "to_date", "docstatus", "status", "status_override", "scheduled_dates", *COMPLETION_FIELDS, "zone", "region", "district", "branch"]
    )
    month_start = f"{year}-{month:02d}-01"
    rows = [r for r in rows if str(r.to_date or r.from_date or "")[:10] >= month_start]

    has_geo_filter = any([zone, region, district, branch])
    if has_geo_filter:
        geo_map = _get_geographies_map([r.name for r in rows])
        filtered = []
        for r in rows:
            geos = geo_map.get(r.name, [])
            if geos:
                if not _geography_matches(geos, zone, region, district, branch):
                    continue
            else:
                if zone and r.zone != zone:
                    continue
                if region and not _region_match(r.region, region):
                    continue
                if district and r.district != district:
                    continue
                if branch and r.branch != branch:
                    continue
            filtered.append(r)
        rows = filtered

    counts = {"draft": 0, "upcoming": 0, "inprogress": 0, "completed": 0, "pending": 0}
    for r in rows:
        st = get_training_status(r)
        key = st.lower()
        if st == "In Progress":
            key = "inprogress"
        counts[key] = counts.get(key, 0) + 1

    counts["total"] = len(rows)
    return counts


# ─────────────────────────────────────────────────────────────────────────────
# Create / update (schedule -> conduct -> completed)
# ─────────────────────────────────────────────────────────────────────────────

@frappe.whitelist()
def preview_scheduled_dates(from_date=None, to_date=None, trainer=None, branches=None):
    """Portal pre-check for multi-day scheduling.

    Returns the actual conducted dates and the dates that would be excluded
    (Sundays / blocked holidays), using the same server-side rule that
    ``create_training`` and ``update_training_schedule`` apply on save so the
    frontend confirmation covers trainer-specific and selected-branch holidays
    too. Single-day ranges return empty lists (their checks stay unchanged).
    """
    _require_can_write()
    if not from_date or not to_date:
        return {"scheduled_dates": [], "excluded_dates": []}
    start = frappe.utils.getdate(from_date)
    end = frappe.utils.getdate(to_date)
    if end <= start:
        return {"scheduled_dates": [], "excluded_dates": []}

    if isinstance(branches, str):
        branches = frappe.parse_json(branches)
    branch_codes = [
        (b.get("branch") or b.get("name")) if isinstance(b, dict) else b
        for b in (branches or [])
    ]
    branch_codes = [str(b) for b in branch_codes if b]

    scheduled = compute_scheduled_dates(
        trainer=(trainer or "").strip() or None,
        from_date=from_date,
        to_date=to_date,
        branches=branch_codes,
    )
    scheduled_set = set(scheduled)
    excluded = []
    day = start
    while day <= end:
        iso = str(day)
        if iso not in scheduled_set:
            excluded.append(iso)
        day = frappe.utils.add_days(day, 1)
    return {"scheduled_dates": scheduled, "excluded_dates": excluded}


@frappe.whitelist()
def create_training(**kwargs):
    """
    Schedule a training (L&D Admin / Trainer).
    Plain form, no submit workflow: the record is usable right after insert.

    Geography: accepts either single legacy fields (branch/zone/region/district)
    or new `geographies` param (JSON list of {branch} or branch codes). When
    geographies is provided, each branch's zone/region/district is auto-filled.
    """
    _require_can_write()

    allowed = {
        "training_program", "is_adhoc", "from_date", "to_date", "start_time", "end_time",
        "trainer", "training_location", "training_type", "zone", "region", "district", "branch",
        "trainer_remarks", "additional_cc", "training_delivered", "attendance_marked",
        "pre_assessment_taken", "post_assessment_taken", "feedback_taken",
        "number_of_participants", "number_of_participants_attended", "program_duration_hours",
    }
    doc = frappe.new_doc("Training")
    participants = frappe.parse_json(kwargs.get("participants") or "[]")
    geographies = frappe.parse_json(kwargs.get("geographies") or "[]")
    for field in allowed:
        if kwargs.get(field) not in (None, ""):
            doc.set(field, kwargs[field])
    if doc.get("training_program"):
        doc.training_program = _canonical_training_program(doc.training_program)
    if doc.get("number_of_participants") not in (None, ""):
        try:
            doc.number_of_participants = int(doc.number_of_participants)
        except (TypeError, ValueError):
            frappe.throw(_("Number of Participants must be a whole number."))
        if doc.number_of_participants < 0:
            frappe.throw(_("Number of Participants cannot be negative."))
    if doc.get("number_of_participants_attended") not in (None, ""):
        try:
            doc.number_of_participants_attended = int(doc.number_of_participants_attended)
        except (TypeError, ValueError):
            frappe.throw(_("Participants Attended must be a whole number."))
        if doc.number_of_participants_attended < 0:
            frappe.throw(_("Participants Attended cannot be negative."))
    if doc.start_time:
        doc.start_time = _normalize_time(doc.start_time)
    if doc.end_time:
        doc.end_time = _normalize_time(doc.end_time)
    # If start/end time not provided, keep blank (empty string) so DB stores NULL not auto-now
    if not kwargs.get("start_time"):
        doc.start_time = ""
    if not kwargs.get("end_time"):
        doc.end_time = ""
    # Single-day training: to_date defaults to from_date
    if not doc.to_date and doc.from_date:
        doc.to_date = doc.from_date

    # L&D Managers can only schedule trainings for their own reportees.
    if _is_manager() and not _is_admin():
        _assert_manager_trainer(doc.get("trainer"))

    seen_branches = set()
    for geo in geographies:
        branch_val = None
        if isinstance(geo, dict):
            branch_val = geo.get("branch") or geo.get("name")
        elif isinstance(geo, str):
            branch_val = geo
        if not branch_val or branch_val in seen_branches:
            continue
        seen_branches.add(branch_val)
        geo_info = frappe.db.get_value(
            "Sahayog Branch", branch_val, ["zone", "region", "district"], as_dict=True
        ) or {}
        doc.append("geographies", {
            "branch": branch_val,
            "zone": geo_info.get("zone") or (geo.get("zone") if isinstance(geo, dict) else "") or "",
            "region": geo_info.get("region") or (geo.get("region") if isinstance(geo, dict) else "") or "",
            "district": geo_info.get("district") or (geo.get("district") if isinstance(geo, dict) else "") or "",
        })

    if doc.get("geographies"):
        first = doc.geographies[0]
        doc.branch = first.branch
        doc.zone = first.zone
        doc.region = first.region
        doc.district = first.district

    # Multi-day portal trainings: persist the actual conducted dates. Sundays
    # and blocked holidays inside From/To are excluded, not conducted. This is
    # computed server-side only — client-supplied values are never trusted.
    if (
        doc.from_date
        and doc.to_date
        and frappe.utils.getdate(doc.to_date) > frappe.utils.getdate(doc.from_date)
    ):
        _branches = [
            g.branch for g in (doc.get("geographies") or []) if g.branch
        ] or ([doc.branch] if doc.branch else [])
        _scheduled = compute_scheduled_dates(
            trainer=(doc.trainer or "").strip() or None,
            from_date=doc.from_date,
            to_date=doc.to_date,
            branches=_branches,
        )
        if not _scheduled:
            frappe.throw(
                _(
                    "No valid training day remains after excluding Sundays/holidays "
                    "in the selected range."
                )
            )
        doc.scheduled_dates = frappe.as_json(_scheduled)

    for p in participants:
        if isinstance(p, str):
            # Legacy: plain employee id string
            doc.append("participants", {
                "reference_doctype": "Employee",
                "agent_employee": p,
            })
        elif isinstance(p, dict):
            ref_type = p.get("reference_doctype") or "Employee"
            ref_id = p.get("agent_employee") or p.get("employee") or p.get("name")
            full_name = p.get("full_name") or p.get("employee_name") or ""
            if ref_id:
                doc.append("participants", {
                    "reference_doctype": ref_type,
                    "agent_employee": ref_id,
                    "full_name": full_name,
                })

    doc.insert()
    result = get_training_details(doc.name)
    _holiday_warnings = warnings_for_training(doc)
    if _holiday_warnings:
        result["holiday_warnings"] = _holiday_warnings
    return result


@frappe.whitelist()
def update_training_status(training_name, field, value):
    """
    Trainer updates a completion checkpoint after conducting the training.
    Allowed: the 5 completion fields, trainer_remarks, or number_of_participants_attended.
    """
    if field not in (*COMPLETION_FIELDS, "trainer_remarks", "number_of_participants_attended"):
        frappe.throw(_("Field '{0}' is not allowed for status update.").format(field))

    doc = frappe.get_doc("Training", training_name)
    _ensure_can_update(doc)

    if field in COMPLETION_FIELDS and int(bool(value)):
        if not (_is_admin() or _is_manager()):
            _sched = parse_scheduled_dates(doc.get("scheduled_dates"))
            end_date = (
                max(_sched)
                if _sched
                else str(doc.to_date or doc.from_date or "")[:10]
            )
            if end_date and frappe.utils.getdate() < frappe.utils.getdate(end_date):
                frappe.throw(
                    _("Training status can be marked only on or after the Training End Date ({0}).").format(
                        frappe.utils.format_date(end_date)
                    )
                )
        # Completing (this tick makes 5/5) needs budget filled first (min ₹1
        # each) — no completion without budget.
        eff = {f: doc.get(f) for f in COMPLETION_FIELDS}
        eff[field] = 1
        if all(eff.values()):
            for fld, label in (("budget_amount", _("Budget Amount")), ("actual_expense", _("Actual Expense"))):
                if not doc.get(fld) or frappe.utils.flt(doc.get(fld)) < 1:
                    frappe.throw(
                        _("Fill {0} (minimum ₹1) before marking complete.").format(label)
                    )

    if field == "trainer_remarks":
        frappe.db.set_value("Training", training_name, "trainer_remarks", value)
    elif field == "number_of_participants_attended":
        try:
            val = int(value or 0)
        except (TypeError, ValueError):
            val = 0
        if val < 0:
            frappe.throw(_("Participants Attended cannot be negative."))
        frappe.db.set_value("Training", training_name, "number_of_participants_attended", val)
    else:
        frappe.db.set_value("Training", training_name, field, int(bool(value)))

    # Recompute derived status
    doc.reload()
    status = get_training_status(doc)
    frappe.db.set_value("Training", training_name, "status", status)
    frappe.db.commit()

    # Event-driven closure: the moment status hits Completed, queue the
    # closure mail (trainer + branch heads). Failures never break the
    # status save; the 9 AM cron stays as safety net.
    if status == "Completed":
        try:
            from sahayog.agent_and_bdo.ld_notifications import send_closure_for_training
            send_closure_for_training(training_name)
        except Exception as e:
            frappe.log_error(f"Event closure failed for {training_name}: {e}", "LD Notification")

    return {"success": True, "status": status}


@frappe.whitelist()
def update_participant_attendance(training_name, participant_name, attendance_status):
    """
    Mark a single participant Present/Absent. Reuses the existing
    Training Participant `attendance_status` field (no new field) and the
    existing `_ensure_can_update` permission check.

    `participant_name` is the child-table row name scoped to this Training,
    so a row from another Training can never be updated through here.
    Returns the updated attendance summary.
    """
    if attendance_status not in ("Present", "Absent"):
        frappe.throw(_("Attendance status must be Present or Absent."))

    doc = frappe.get_doc("Training", training_name)
    _ensure_can_update(doc)

    row = next((p for p in (doc.participants or []) if p.name == participant_name), None)
    if not row:
        frappe.throw(_("Participant not found in this training."))
    if (row.reference_doctype or "Employee") != "Agent":
        frappe.throw(_("Attendance marking is only applicable for SwayamSevikas."))

    # Direct set_value: avoids re-running full doc validations (e.g. the
    # Sunday/holiday schedule check) for an attendance-only change.
    frappe.db.set_value("Training Participant", row.name, "attendance_status", attendance_status)
    frappe.db.commit()
    return {"success": True, "summary": _attendance_summary(training_name)}


def _attendance_summary(training_name):
    """{total, present, absent, unmarked} for a training's participants."""
    rows = frappe.db.get_all(
        "Training Participant",
        filters={"parent": training_name, "parenttype": "Training"},
        fields=["attendance_status"],
    )
    summary = {"total": len(rows), "present": 0, "absent": 0, "unmarked": 0}
    for r in rows:
        if r.attendance_status == "Present":
            summary["present"] += 1
        elif r.attendance_status == "Absent":
            summary["absent"] += 1
        else:
            summary["unmarked"] += 1
    return summary


@frappe.whitelist()
def sync_participants(training_name, participants=None):
    """Add/remove participants on a training (no locks).

    `participants`: JSON list of {reference_doctype, agent_employee}.
    Sent as the full current list: missing pairs are appended, pairs absent
    from the list are removed. Kept rows (incl. attendance) are untouched.
    """
    doc = frappe.get_doc("Training", training_name)
    _ensure_can_update(doc)

    wanted = frappe.parse_json(participants or "[]") or []
    seen = []
    seen_set = set()
    types = set()
    for p in wanted:
        ref_type = (p.get("reference_doctype") or "Employee") if isinstance(p, dict) else "Employee"
        ref_id = (p.get("agent_employee") or p.get("employee") or "") if isinstance(p, dict) else ""
        if ref_id and (ref_type, ref_id) not in seen_set:
            seen_set.add((ref_type, ref_id))
            seen.append((ref_type, ref_id))
            types.add(ref_type)

    if len(types) > 1:
        frappe.throw(_("A training cannot have mixed participants. Please select either Employees or SwayamSevikas only."))

    existing_rows = frappe.db.get_all(
        "Training Participant",
        filters={"parent": training_name, "parenttype": "Training"},
        fields=["name", "reference_doctype", "agent_employee", "idx"],
        order_by="idx asc",
    )
    existing_map = {((r.reference_doctype or "Employee"), r.agent_employee): r for r in existing_rows}

    # Append newly added participants
    max_idx = max([r.idx for r in existing_rows] or [0])
    for ref_type, ref_id in seen:
        if (ref_type, ref_id) in existing_map:
            continue
        max_idx += 1
        full_name = frappe.db.get_value(
            "Agent" if ref_type == "Agent" else "Employee",
            ref_id,
            "agent_name" if ref_type == "Agent" else "employee_name",
        ) or ref_id
        frappe.get_doc({
            "doctype": "Training Participant",
            "parent": training_name,
            "parenttype": "Training",
            "parentfield": "participants",
            "idx": max_idx,
            "reference_doctype": ref_type,
            "agent_employee": ref_id,
            "full_name": full_name,
        }).insert(ignore_permissions=True)

    # Delete participants removed in the UI
    for (ref_type, ref_id), row in existing_map.items():
        if (ref_type, ref_id) not in seen_set:
            frappe.db.delete("Training Participant", row.name)

    frappe.db.commit()
    return {"success": True, "summary": _attendance_summary(training_name)}


@frappe.whitelist()
def update_budget(training_name, budget_amount=None, actual_expense=None):
    """Budget/expense capture — L&D Admin anytime; assigned trainer (owner or
    trainer match) on their own trainings, any time BEFORE completion.
    Completed trainings are fully locked via portal (desk validate() still
    demands both fields ≥₹1 there).
    """
    if _is_admin():
        pass
    else:
        _doc = frappe.get_doc("Training", training_name)
        _ensure_can_update(_doc)
    if budget_amount is None and actual_expense is None:
        # Nothing to change (DB columns are NOT NULL) — don't touch stored values
        return {"success": True}
    doc = frappe.get_doc("Training", training_name)
    if all(doc.get(f) for f in COMPLETION_FIELDS):
        # Already Completed: portal budget is fully locked — silently ignore
        # (readonly inputs on the portal prevent accidental changes; desk stays
        # available to L&D Admin as override via validate()).
        return {"success": True, "skipped": "completed"}
    # Not completed yet: free entry (the completing save fills budget first,
    # and the 5th-check gate demands it) — desk validate() enforces presence.
    # Cap: Actual Expense can never exceed Budget Amount (combined values).
    eff_b = budget_amount if budget_amount is not None else doc.get("budget_amount")
    eff_a = actual_expense if actual_expense is not None else doc.get("actual_expense")
    if eff_b not in (None, "") and eff_a not in (None, ""):
        if frappe.utils.flt(eff_a) > frappe.utils.flt(eff_b):
            frappe.throw(_("Actual Expense cannot exceed Budget Amount."))
    frappe.db.set_value("Training", training_name, "budget_amount", budget_amount)
    frappe.db.set_value("Training", training_name, "actual_expense", actual_expense)
    frappe.db.commit()
    return {"success": True}


def _clean_emails(raw):
    clean = []
    for part in str(raw or "").replace(";", ",").split(","):
        email = part.strip()
        if email and "@" in email and email not in clean:
            clean.append(email)
    return clean


@frappe.whitelist()
def update_training_emails(training_name, additional_cc=None, additional_to=None):
    """Save Additional CC / To emails from the Edit form (comma-separated).

    Same permission as other training updates (Admin, or owner/trainer).
    Invalid entries are dropped; empty string clears the list. Passing None
    leaves that list unchanged.
    """
    doc = frappe.get_doc("Training", training_name)
    _ensure_can_update(doc)
    if additional_cc is not None:
        frappe.db.set_value("Training", training_name, "additional_cc", ", ".join(_clean_emails(additional_cc)))
    if additional_to is not None:
        frappe.db.set_value("Training", training_name, "additional_to", ", ".join(_clean_emails(additional_to)))
    frappe.db.commit()
    return {"success": True}


@frappe.whitelist()
def update_training_flyer(training_name, flyer=None):
    """Attach/clear the flyer that goes out with this training's emails.

    `flyer` is the File URL returned by `upload_file`; empty string clears it.
    """
    doc = frappe.get_doc("Training", training_name)
    _ensure_can_update(doc)
    url = (flyer or "").strip()
    if url and not frappe.db.exists("File", {"file_url": url}):
        frappe.throw(_("Uploaded flyer not found. Please upload it again."))
    frappe.db.set_value("Training", training_name, "flyer", url)
    frappe.db.commit()
    return {"success": True, "flyer": url}


@frappe.whitelist()
def get_mail_recipients(training_name):
    """Preview who gets the invitation/closure mail, grouped by source.

    Read-only — shows exactly what _get_invitation_emails() will send.
    """
    from sahayog.agent_and_bdo.ld_notifications import (
        _get_branch_head_emails,
        _parse_cc,
        _trainer_email,
    )
    doc = frappe.get_doc("Training", training_name)
    _ensure_can_update(doc)

    participants = []
    for p in frappe.db.get_all(
        "Training Participant",
        filters={"parent": training_name},
        fields=["reference_doctype", "agent_employee", "full_name"],
        order_by="idx asc",
    ):
        if (p.reference_doctype or "Employee") != "Employee" or not p.agent_employee:
            continue
        email = frappe.db.get_value("Employee", p.agent_employee, "company_email") \
            or frappe.db.get_value("Employee", p.agent_employee, "personal_email")
        if email:
            participants.append({"name": p.full_name or p.agent_employee, "email": email})

    branch_heads = []
    for code, email in _get_branch_head_emails(doc):
        branch_heads.append({
            "branch": code,
            "branch_name": (frappe.db.get_value("Sahayog Branch", code, "branch") or "").strip(),
            "email": email,
        })
    trainer_email = _trainer_email(doc.trainer)
    return {
        "to": {
            "participants": participants,
            "branch_heads": branch_heads,
            "manual": _parse_cc(doc.additional_to),
        },
        "cc": {
            "trainer": trainer_email,
            "trainer_name": (doc.trainer or "").strip(),
            "manual": _parse_cc(doc.additional_cc),
        },
    }


@frappe.whitelist()
def send_training_invitation_now(training_name):
    """Manually queue the invitation mail for one training right now.

    Test/manual resend path for when the scheduler is off. Uses the same
    template + recipients as the cron, but never touches the milestone
    flags (so the 10 AM cron still sends on schedule).
    """
    from sahayog.agent_and_bdo import ld_notifications as _ldn
    if not _ldn._emails_enabled():
        frappe.throw(_("L&D email notifications are disabled (Sahayog Settings)."))
    doc = frappe.get_doc("Training", training_name)
    _ensure_can_update(doc)
    to_emails, cc_emails = _ldn._get_invitation_emails(doc)
    if not to_emails and not cc_emails:
        frappe.throw(_("No recipient email found (trainer / participants / CC)."))
    frappe.sendmail(
        recipients=to_emails or cc_emails,
        cc=cc_emails or None,
        sender=_ldn._get_sender(),
        subject=_ldn._training_invitation_subject(doc),
        message=_ldn._training_invitation_email_body(doc),
        attachments=_ldn._get_flyer_attachments(doc.name),
        expose_recipients="header",
        now=False,
    )
    return {"success": True, "to": to_emails, "cc": cc_emails}


# ─────────────────────────────────────────────────────────────────────────────
# Geography filters
# ─────────────────────────────────────────────────────────────────────────────

@frappe.whitelist()
def get_geo_options():
    """Distinct Zone / Region / District values sourced from Sahayog Branch."""
    rows = frappe.db.sql(
        """
        select distinct zone, region, district
        from `tabSahayog Branch`
        where (zone is not null and zone != '')
           or (region is not null and region != '')
           or (district is not null and district != '')
        """,
        as_dict=True,
    )
    zones, regions, districts = {}, {}, {}
    for r in rows:
        if r.zone:
            zones.setdefault(r.zone.strip().lower(), r.zone.strip())
        if r.region:
            regions.setdefault(r.region.strip().lower(), r.region.strip())
        if r.district:
            districts.setdefault(r.district.strip().lower(), r.district.strip())
    zones = set(zones.values())
    regions = set(regions.values())
    districts = set(districts.values())

    branches = frappe.db.get_all(
        "Sahayog Branch", filters={"disabled": ["!=", 1]}, pluck="name"
    ) if frappe.db.has_column("Sahayog Branch", "disabled") else frappe.db.get_all(
        "Sahayog Branch", pluck="name"
    )

    return {
        "zones": sorted(z for z in zones if z),
        "regions": sorted(r for r in regions if r),
        "districts": sorted(d for d in districts if d),
        "branches": sorted(branches or []),
    }


@frappe.whitelist()
def get_branch_options():
    """Branches for the Add Training picker: name (code) + display name, sorted."""
    filters = (
        {"disabled": ["!=", 1]}
        if frappe.db.has_column("Sahayog Branch", "disabled")
        else None
    )
    return frappe.db.get_all(
        "Sahayog Branch",
        fields=["name", "branch", "district", "region", "zone"],
        filters=filters,
        order_by="name asc",
        limit_page_length=0,
    )


# ─────────────────────────────────────────────────────────────────────────────
# MIS monthly report (L&D Admin)
# Column layout follows the Excel sheet shared by the MIS team.
# ─────────────────────────────────────────────────────────────────────────────

MIS_REPORT_COLUMNS = [
    {"key": "s_no", "label": "S.No"},
    {"key": "emp_id", "label": "Emp ID"},
    {"key": "name", "label": "Name"},
    {"key": "department", "label": "Department"},
    {"key": "division", "label": "Division"},
    {"key": "designation", "label": "Designation"},
    {"key": "date_of_joining", "label": "Date of Joining"},
    {"key": "manager_id", "label": "Manager ID"},
    {"key": "manager_name", "label": "Manager Name"},
    {"key": "branch_name", "label": "Branch Name"},
    {"key": "state", "label": "State"},
    {"key": "zone", "label": "Zone"},
    {"key": "training_start_date", "label": "Training Start Date"},
    {"key": "training_end_date", "label": "Training End date"},
    {"key": "program_name", "label": "Program Name"},
    # NOTE (client format, no data source yet — re-enable when tracked):
    # {"key": "program_sub_type", "label": "Program Sub type"},
    {"key": "training_type", "label": "Training Type"},
    {"key": "no_of_days", "label": "No of Day"},
    {"key": "duration_hours", "label": "Training duration (Hours)"},
    {"key": "man_day", "label": "Man Day"},
    # NOTE (needs per-day attendance tracking):
    # {"key": "day_1", "label": "Day-1"},
    # {"key": "day_2", "label": "Day-2"},
    # {"key": "day_3", "label": "Day-3"},
    # {"key": "day_4", "label": "Day-4"},
    # {"key": "day_5", "label": "Day-5"},
    # {"key": "day_6", "label": "Day -6"},
    {"key": "total_present", "label": "Total Present"},
    {"key": "attendance_pct", "label": "Attendance  %"},
    # NOTE (needs scores/certification tracking):
    # {"key": "attendance_pct", "label": "Attendance  %"},
    # {"key": "pre_test_score", "label": "Pre Test score"},
    # {"key": "post_test_score", "label": "Post Test Score"},
    # {"key": "total_score", "label": "Total Score"},
    # {"key": "passing_pct", "label": "Passing  %"},
    # {"key": "certification_status", "label": "Certification status"},
    {"key": "trainer_name", "label": "Trainer Name"},
    {"key": "trainer_id", "label": "Trainer ID"},
    {"key": "employee_status", "label": "Employee status"},
    {"key": "remarks", "label": "Remarks"},
]


def _training_hours(start_time, end_time, no_of_days):
    """Total training hours = daily (end-start) x days. '' when times missing.

    ``no_of_days`` must be the actual scheduled day count (legacy callers fall
    back to the inclusive range).
    """
    try:
        if not start_time or not end_time:
            return ""
        s = frappe.utils.get_time(start_time)
        e = frappe.utils.get_time(end_time)
        secs = (e.hour * 3600 + e.minute * 60 + e.second) - (s.hour * 3600 + s.minute * 60 + s.second)
        if secs <= 0:
            return ""
        total = round(secs / 3600 * (no_of_days or 1), 1)
        return int(total) if float(total).is_integer() else total
    except Exception:
        return ""


def _employee_columns():
    try:
        return {r[0] for r in frappe.db.sql("SHOW COLUMNS FROM `tabEmployee`")}
    except Exception:
        return set()


def _employee_master(emp_ids):
    """name -> employee row (incl. optional custom fields) for a set of employee ids."""
    if not emp_ids:
        return {}
    emp_cols = _employee_columns()
    fields = ["name", "employee_name", "department", "designation",
              "date_of_joining", "reports_to", "branch", "status"]
    for extra in ("custom_division", "custom_zone", "sahayog_branch"):
        if extra in emp_cols:
            fields.append(extra)
    out = {}
    for e in frappe.db.get_all(
        "Employee",
        filters={"name": ["in", list(emp_ids)]},
        fields=fields,
        limit_page_length=0,
    ):
        out[e.name] = e
    return out


def _manager_names(emp_rows):
    """reports_to employee id -> manager name."""
    mgr_ids = {e.reports_to for e in emp_rows.values() if e.reports_to}
    out = {}
    if not mgr_ids:
        return out
    for m in frappe.db.get_all(
        "Employee",
        filters={"name": ["in", list(mgr_ids)]},
        fields=["name", "employee_name"],
        limit_page_length=0,
    ):
        out[m.name] = m.employee_name or m.name
    return out


def _branch_meta(branch_ids):
    """Sahayog Branch name (code) -> {name, branch (display), state}."""
    if not branch_ids:
        return {}
    out = {}
    for b in frappe.db.get_all(
        "Sahayog Branch",
        filters={"name": ["in", list(branch_ids)]},
        fields=["name", "branch", "state"],
        limit_page_length=0,
    ):
        out[b.name] = b
    return out


def _trainer_ids(trainings):
    """trainer field stores employee_name; reverse lookup to Employee id."""
    trainer_names = {t.trainer for t in trainings if t.trainer}
    out = {}
    if not trainer_names:
        return out
    for tr in frappe.db.get_all(
        "Employee",
        filters={"employee_name": ["in", list(trainer_names)]},
        fields=["employee_name", "name"],
        limit_page_length=0,
    ):
        out[tr.employee_name] = tr.name
    return out


def _report_window(month=None, from_date=None, to_date=None):
    """Resolve a report's inclusive date window.

    A custom ``from_date`` + ``to_date`` wins (any length, e.g. a quarter);
    otherwise the original ``month`` (YYYY-MM) behaviour is preserved.
    """
    if from_date or to_date:
        if not from_date or not to_date:
            frappe.throw(_("Both From Date and To Date are required."))
        try:
            start_date = frappe.utils.getdate(from_date)
            end_date = frappe.utils.getdate(to_date)
        except Exception:
            frappe.throw(_("From Date and To Date must be valid dates."))
        if end_date < start_date:
            frappe.throw(_("To Date cannot be before From Date."))
        return str(start_date)[:10], str(end_date)[:10]

    parts = str(month or "").split("-")
    if len(parts) != 2:
        frappe.throw(_("Month is required in YYYY-MM format."))
    try:
        year, mm = int(parts[0]), int(parts[1])
    except (TypeError, ValueError):
        frappe.throw(_("Month is required in YYYY-MM format."))
    if mm < 1 or mm > 12:
        frappe.throw(_("Month must be between 01 and 12."))
    last_day = calendar.monthrange(year, mm)[1]
    return f"{year}-{mm:02d}-01", f"{year}-{mm:02d}-{last_day}"


@frappe.whitelist()
def get_mis_report(
    month=None,
    zone=None,
    region=None,
    district=None,
    branch=None,
    page=None,
    page_size=None,
    from_date=None,
    to_date=None,
):
    """Participant-level report matching the MIS Excel format.

    One row per training participant (plus trainings with no participants yet).
    Only Completed trainings are included (all 5 completion checks ticked);
    Draft / Upcoming / In Progress / Pending / Postponed / Cancelled rows are
    excluded.

    Date window: pass ``from_date`` + ``to_date`` for a custom range (e.g. a
    quarter), otherwise ``month`` (YYYY-MM) keeps the original single-month
    behaviour.

    Pagination happens at the SQL level: rows are the Training Ø Training
    Participant join (LEFT JOIN so trainings without participants still yield
    exactly one row), sliced with LIMIT/OFFSET. ``page_size=0`` (or ``None``
    combined with ``page_size<=0``) returns the full dataset for CSV export.
    """
    if not (_is_admin() or _is_trainer() or _is_manager()):
        frappe.throw(_("Only L&D Admin, L&D Manager and Trainers can generate this report."))

    start, end = _report_window(month, from_date, to_date)

    conds = [
        "t.docstatus < 2",
        "t.from_date <= %(end)s",
        "COALESCE(t.to_date, t.from_date) >= %(start)s",
        # Completed trainings only: all five completion checkpoints ticked.
        # This also excludes Postponed/Cancelled rows (they never have checks).
        "t.training_delivered = 1",
        "t.attendance_marked = 1",
        "t.pre_assessment_taken = 1",
        "t.post_assessment_taken = 1",
        "t.feedback_taken = 1",
    ]
    params = {"start": start, "end": end}
    for col in ("zone", "region", "district", "branch"):
        val = {"zone": zone, "region": region, "district": district, "branch": branch}[col]
        if val:
            conds.append(_geo_sql(col, val, "val_" + col, params))
    scope_cond = _owner_scope_sql(params)
    if scope_cond:
        conds.append(scope_cond)
    where = " AND ".join(conds)

    base = """
        FROM `tabTraining` t
        LEFT JOIN `tabTraining Participant` p
          ON p.parent = t.name AND p.parenttype = 'Training'
        WHERE {where}
    """.format(where=where)

    total = frappe.db.sql("SELECT COUNT(*) " + base, params)[0][0]

    page, page_size, offset = _paginate_args(page, page_size)
    if page_size:
        page_params = dict(params, page_size=page_size, offset=offset)
        rows = frappe.db.sql(
            "SELECT t.name AS training_name, t.training_program, t.from_date, t.to_date, "
            "t.scheduled_dates, "
            "t.trainer, t.is_adhoc, t.training_type, t.start_time, t.end_time, t.trainer_remarks, "
            "t.program_duration_hours, t.number_of_participants, t.number_of_participants_attended, "
            "p.idx, p.reference_doctype, p.agent_employee, p.full_name, p.attendance_status "
            + base
            + " ORDER BY t.from_date ASC, t.start_time ASC, p.idx ASC "
            "LIMIT %(page_size)s OFFSET %(offset)s",
            page_params,
            as_dict=True,
        )
    else:
        rows = frappe.db.sql(
            "SELECT t.name AS training_name, t.training_program, t.from_date, t.to_date, "
            "t.scheduled_dates, "
            "t.trainer, t.is_adhoc, t.training_type, t.start_time, t.end_time, t.trainer_remarks, "
            "t.program_duration_hours, t.number_of_participants, t.number_of_participants_attended, "
            "p.idx, p.reference_doctype, p.agent_employee, p.full_name, p.attendance_status "
            + base
            + " ORDER BY t.from_date ASC, t.start_time ASC, p.idx ASC",
            params,
            as_dict=True,
        )

    if not rows:
        return {"columns": MIS_REPORT_COLUMNS, "rows": [], "total": 0}

    # Per-training attendance buckets (for Attendance %); strict buckets —
    # only explicit Present counts, blank historic rows stay unmarked.
    _att = {}
    _pnames = list({r.training_name for r in rows if r.training_name})
    if _pnames:
        _ph = ", ".join(["%s"] * len(_pnames))
        for _parent, _status, _cnt in frappe.db.sql(
            f"SELECT parent, attendance_status, COUNT(*) FROM `tabTraining Participant` "
            f"WHERE parenttype = 'Training' AND parent IN ({_ph}) "
            f"GROUP BY parent, attendance_status",
            _pnames,
        ):
            _att.setdefault(_parent, {"Present": 0, "Absent": 0, "Unmarked": 0})
            if _status == "Present":
                _att[_parent]["Present"] = _cnt
            elif _status == "Absent":
                _att[_parent]["Absent"] = _cnt
            else:
                _att[_parent]["Unmarked"] = _att[_parent].get("Unmarked", 0) + _cnt

    # Only Employee-type participants can be enriched from Employee master
    emp_ids = {r.agent_employee for r in rows if r.agent_employee and r.reference_doctype == "Employee"}
    emp_data = _employee_master(emp_ids)
    mgr_names = _manager_names(emp_data)
    branch_ids = {
        (getattr(e, "sahayog_branch", "") or "") for e in emp_data.values()
        if getattr(e, "sahayog_branch", "")
    }
    branch_meta = _branch_meta(branch_ids)
    trainer_ids = _trainer_ids([_row_tag(t) for t in rows if t.trainer])

    out = []
    seq = offset
    for r in rows:
        seq += 1
        is_emp = (r.reference_doctype or "Employee") == "Employee"
        e = emp_data.get(r.agent_employee) if is_emp and r.agent_employee else None
        emp_branch_code = (getattr(e, "sahayog_branch", "") or "") if e else ""
        branch_meta_row = branch_meta.get(emp_branch_code) if emp_branch_code else None
        from_str = str(r.from_date or "")[:10]
        to_str = str(r.to_date or r.from_date or "")[:10]
        no_of_days = count_training_days(r.scheduled_dates, from_str, to_str)
        display_name = r.full_name or (e.employee_name if e else "") or r.agent_employee or ""
        # Attendance % is per-training (present ÷ invited), repeated on each row.
        _b = _att.get(r.training_name, {"Present": 0, "Absent": 0, "Unmarked": 0})
        _inv = _b.get("Present", 0) + _b.get("Absent", 0) + _b.get("Unmarked", 0)
        _present = _b.get("Present", 0)

        # Fallback to training-level headcount when child rows have no participants
        # or when child rows exist but attendance was not individually marked.
        try:
            _expected = int(r.number_of_participants or 0)
        except (TypeError, ValueError):
            _expected = 0
        try:
            _manual_attended = int(r.number_of_participants_attended or 0)
        except (TypeError, ValueError):
            _manual_attended = 0

        if not r.agent_employee:
            # Training without individual participant rows (e.g. bulk-uploaded)
            tot_present = _manual_attended if (_manual_attended > 0 or _expected > 0) else ""
            tot_invited = max(_expected, _manual_attended) if (_expected or _manual_attended) else 0
            _pct = round(_manual_attended * 100 / tot_invited, 1) if tot_invited else ""
        else:
            tot_present = 1 if r.attendance_status == "Present" else 0
            if _inv:
                if _present > 0:
                    _pct = round(_present * 100 / _inv, 1)
                elif _manual_attended > 0:
                    tot_invited = max(_inv, _expected)
                    _pct = round(_manual_attended * 100 / tot_invited, 1) if tot_invited else ""
                else:
                    _pct = 0.0
            elif _expected or _manual_attended:
                tot_invited = _expected if _expected > 0 else _manual_attended
                _pct = round(_manual_attended * 100 / tot_invited, 1) if tot_invited else ""
            else:
                _pct = ""

        # Duration: computed from times, else the stored program hours.
        _dur = _training_hours(r.start_time, r.end_time, no_of_days)
        if _dur == "":
            try:
                _hrs = float(r.program_duration_hours or 0)
                _dur = int(_hrs) if _hrs and float(_hrs).is_integer() else (_hrs or "")
            except (TypeError, ValueError):
                _dur = ""
        try:
            _man_day = (float(_dur) / 8) if _dur not in ("", None) else ""
            if _man_day != "" and float(_man_day).is_integer():
                _man_day = int(_man_day)
        except (TypeError, ValueError):
            _man_day = ""
        out.append({
            "s_no": seq,
            "emp_id": (r.agent_employee or "") if is_emp else "",
            "name": display_name,
            "department": (e.department or "") if e else "",
            "division": (getattr(e, "custom_division", "") or "") if e else "",
            "designation": (e.designation or "") if e else "",
            "date_of_joining": str(e.date_of_joining or "")[:10] if e and e.date_of_joining else "",
            "manager_id": (e.reports_to or "") if e else "",
            "manager_name": mgr_names.get(e.reports_to) if e and e.reports_to else "",
            "branch_name": (
                (branch_meta_row.branch or branch_meta_row.name)
                if branch_meta_row
                else emp_branch_code or ((e.branch or "") if e else "")
            ),
            "state": (branch_meta_row.state or "") if branch_meta_row else "",
            "zone": (getattr(e, "custom_zone", "") or "") if e else "",
            "training_start_date": from_str,
            "training_end_date": to_str,
            "program_name": r.training_program or "",
            "program_sub_type": "",
            "training_type": r.training_type or "",
            "no_of_days": no_of_days,
            "duration_hours": _dur,
            "man_day": _man_day,
            "day_1": "",
            "day_2": "",
            "day_3": "",
            "day_4": "",
            "day_5": "",
            "day_6": "",
            "total_present": tot_present,
            "attendance_pct": _pct,
            "pre_test_score": "",
            "post_test_score": "",
            "total_score": "",
            "passing_pct": "",
            "certification_status": "",
            "trainer_name": r.trainer or "",
            "trainer_id": trainer_ids.get(r.trainer) or "",
            "employee_status": (e.status or "") if e else "",
            "remarks": r.trainer_remarks or "",
        })
    return {"columns": MIS_REPORT_COLUMNS, "rows": out, "total": total}


# ─────────────────────────────────────────────────────────────────────────────
# Training Adherence & Costing report (L&D Admin)
# One row per training (not per participant). Column layout follows the
# client-shared sheet. Fields with no data source yet (invitations,
# verticle, scores, costing remark) return blank.
# ─────────────────────────────────────────────────────────────────────────────

ADHERENCE_REPORT_COLUMNS = [
    {"key": "facilitator_name", "label": "Facilitator Name"},
    {"key": "program_name", "label": "Program Name"},
    # NOTE (no data source yet — re-enable when tracked):
    # {"key": "training_verticle", "label": "Training Verticle"},
    {"key": "training_type", "label": "Training Type"},
    {"key": "start_date", "label": "Start Date"},
    {"key": "end_date", "label": "End Date"},
    {"key": "duration_hours", "label": "Training Duration (Hours)"},
    {"key": "man_day", "label": "Man Day"},
    {"key": "zone", "label": "Zone"},
    {"key": "training_location", "label": "Training Location"},
    # NOTE (needs invitation tracking):
    # {"key": "invitation_shared", "label": "Invitation Shared  ( Yes/No)"},
    {"key": "participants_invited", "label": "Number of participants invited"},
    # {"key": "additional_invitation", "label": "Additional Invitatation"},
    # {"key": "actual_invited", "label": "Actual Invited"},
    {"key": "training_completed", "label": "Training Completed/ Not Completed"},
    {"key": "training_status", "label": "Training Status"},
    {"key": "training_delivered", "label": "Training Delivered"},
    {"key": "attendance_marked", "label": "Attendance Marked"},
    {"key": "pre_assessment_taken", "label": "Pre-Assessment Taken"},
    {"key": "post_assessment_taken", "label": "Post-Assessment Taken"},
    {"key": "feedback_taken", "label": "Feedback Taken"},
    {"key": "participants_attended", "label": "Number of participants  attended the session"},
    {"key": "closure_report_shared", "label": "Clouser Report Shared  ( Yes/No)"},
    {"key": "absentee_count", "label": "Abseentee count"},
    {"key": "absentee_pct", "label": "Abseentee %"},
    {"key": "training_remark", "label": "Training Remark"},
    {"key": "budget_amount", "label": "Budget Amount"},
    {"key": "training_costing", "label": "Training Costing"},
    # NOTE (no budget-remark field on Training):
    # {"key": "costing_remark", "label": "Costing Remark"},
]


@frappe.whitelist()
def get_adherence_report(
    month=None,
    zone=None,
    region=None,
    district=None,
    branch=None,
    page=None,
    page_size=None,
    from_date=None,
    to_date=None,
):
    """Training-level adherence & costing rows for a month or custom range."""
    if not (_is_admin() or _is_trainer() or _is_manager()):
        frappe.throw(_("Only L&D Admin, L&D Manager and Trainers can generate this report."))
    start, end = _report_window(month, from_date, to_date)

    conds = [
        "t.docstatus < 2",
        "t.from_date <= %(end)s",
        "COALESCE(t.to_date, t.from_date) >= %(start)s",
    ]
    params = {"start": start, "end": end}
    for col in ("zone", "region", "district", "branch"):
        val = {"zone": zone, "region": region, "district": district, "branch": branch}[col]
        if val:
            conds.append(_geo_sql(col, val, "val_" + col, params))
    scope_cond = _owner_scope_sql(params)
    if scope_cond:
        conds.append(scope_cond)
    where = " AND ".join(conds)

    base = "FROM `tabTraining` t WHERE {where}".format(where=where)
    total = frappe.db.sql("SELECT COUNT(*) " + base, params)[0][0]

    page, page_size, offset = _paginate_args(page, page_size)
    select_fields = (
        "SELECT t.name, t.training_program, t.training_type, t.from_date, t.to_date, "
        "t.scheduled_dates, "
        "t.trainer, t.zone, t.branch, t.training_location, t.status, t.status_override, t.docstatus, "
        "t.training_delivered, t.attendance_marked, t.pre_assessment_taken, "
        "t.post_assessment_taken, t.feedback_taken, t.number_of_participants, "
        "t.number_of_participants_attended, t.start_time, t.end_time, "
        "t.program_duration_hours, "
        "t.trainer_remarks, t.budget_amount, t.actual_expense, t.closure_sent "
    )
    order = " ORDER BY t.from_date ASC, t.start_time ASC"
    if page_size:
        page_params = dict(params, page_size=page_size, offset=offset)
        trainings = frappe.db.sql(
            select_fields + base + order + " LIMIT %(page_size)s OFFSET %(offset)s",
            page_params,
            as_dict=True,
        )
    else:
        trainings = frappe.db.sql(select_fields + base + order, params, as_dict=True)

    if not trainings:
        return {"columns": ADHERENCE_REPORT_COLUMNS, "rows": [], "total": 0}

    # Attendance + participant counts per training
    names = [t.name for t in trainings]
    placeholders = ", ".join(["%s"] * len(names))
    counts = {}
    for parent, status, cnt in frappe.db.sql(
        f"SELECT parent, attendance_status, COUNT(*) FROM `tabTraining Participant` "
        f"WHERE parenttype = 'Training' AND parent IN ({placeholders}) "
        f"GROUP BY parent, attendance_status",
        names,
    ):
        # Strict buckets: only explicit Present/Absent count; anything else
        # (e.g. blank historic rows) stays unmarked, never assumed Present.
        bucket = {"Present": 0, "Absent": 0, "Unmarked": 0}
        counts.setdefault(parent, dict(bucket))
        if status == "Present":
            counts[parent]["Present"] = cnt
        elif status == "Absent":
            counts[parent]["Absent"] = cnt
        else:
            counts[parent]["Unmarked"] = counts[parent].get("Unmarked", 0) + cnt

    out = []
    seq = offset
    geo_map = _get_geographies_map([t.name for t in trainings])
    branch_codes = set()
    for t in trainings:
        for g in geo_map.get(t.name, []):
            if g["branch"]:
                branch_codes.add(g["branch"])
        if t.branch:
            branch_codes.add(t.branch)
    branch_meta = _branch_meta(branch_codes)

    def _branch_label(code):
        if not code:
            return ""
        m = branch_meta.get(code)
        disp = (m.branch or "") if m else ""
        return f"{code} - {disp}" if disp else code

    for t in trainings:
        seq += 1
        c = counts.get(t.name, {"Present": 0, "Absent": 0, "Unmarked": 0})
        present = c.get("Present", 0)
        absent = c.get("Absent", 0)
        invited = present + absent + c.get("Unmarked", 0)
        # Bulk trainings have no participant rows yet — fall back to the
        # expected headcount so "invited" is never understated.
        try:
            expected = int(t.number_of_participants or 0)
        except (TypeError, ValueError):
            expected = 0
        if expected > invited:
            invited = expected

        attended = present
        # For employee trainings (where individual attendance marking is off)
        # or where present == 0, use manual headcount if entered:
        manual_attended = int(getattr(t, "number_of_participants_attended", 0) or 0)
        if not attended and manual_attended > 0:
            attended = manual_attended
            if not absent and invited >= attended:
                absent = max(0, invited - attended)
        if invited < attended:
            invited = attended

        # Status is time-dependent (Upcoming -> Pending) and reschedules set
        # status_override without rewriting the stored status column, so derive
        # it fresh here instead of trusting the denormalised `status` value.
        status = get_training_status(_row_tag(t))
        is_completed = status == "Completed"
        geos = geo_map.get(t.name, [])
        codes = [g["branch"] for g in geos if g["branch"]] or ([t.branch] if t.branch else [])
        _adh_days = count_training_days(t.scheduled_dates, t.from_date, t.to_date)
        _adh_dur = _training_hours(t.start_time, t.end_time, _adh_days)
        if _adh_dur == "":
            try:
                _adh_hrs = float(t.program_duration_hours or 0)
                _adh_dur = int(_adh_hrs) if _adh_hrs and float(_adh_hrs).is_integer() else (_adh_hrs or "")
            except (TypeError, ValueError):
                _adh_dur = ""
        # Trainer Man Day counts only for Completed programs; any other status
        # (In Progress / Pending / Upcoming / Postponed / Cancelled) shows 0.
        if is_completed:
            try:
                _adh_man_day = (float(_adh_dur) / 8) if _adh_dur not in ("", None) else ""
                if _adh_man_day != "" and float(_adh_man_day).is_integer():
                    _adh_man_day = int(_adh_man_day)
            except (TypeError, ValueError):
                _adh_man_day = ""
        else:
            _adh_man_day = 0
        out.append({
            "s_no": seq,
            "facilitator_name": t.trainer or "",
            "program_name": t.training_program or "",
            "training_verticle": "",
            "training_type": t.training_type or "",
            "start_date": str(t.from_date or "")[:10],
            "end_date": str(t.to_date or t.from_date or "")[:10],
            "duration_hours": _adh_dur,
            "man_day": _adh_man_day,
            "zone": t.zone or "",
            # Branch label(s) when geographies/legacy branch exist; otherwise
            # fall back to the actual venue stored on the Training record.
            "training_location": (
                "; ".join(_branch_label(x) for x in codes)
                if codes
                else (t.training_location or "")
            ),
            "invitation_shared": "",
            "participants_invited": invited,
            "additional_invitation": "",
            "actual_invited": "",
            "training_completed": "Completed" if status == "Completed" else "Not Completed",
            "training_status": status,
            "training_delivered": "Yes" if t.training_delivered else "No",
            "attendance_marked": "Yes" if t.attendance_marked else "No",
            "pre_assessment_taken": "Yes" if t.pre_assessment_taken else "No",
            "post_assessment_taken": "Yes" if t.post_assessment_taken else "No",
            "feedback_taken": "Yes" if t.feedback_taken else "No",
            "participants_attended": attended,
            "closure_report_shared": "Yes" if t.closure_sent else "No",
            "absentee_count": absent,
            "absentee_pct": round(absent * 100 / invited, 1) if invited else "",
            "training_remark": t.trainer_remarks or "",
            "budget_amount": t.budget_amount or "",
            # Actual expenditure is reported only against Completed programs.
            "training_costing": (t.actual_expense or "") if is_completed else 0,
            "costing_remark": "",
        })
    return {"columns": ADHERENCE_REPORT_COLUMNS, "rows": out, "total": total}


# ─────────────────────────────────────────────────────────────────────────────
# Trainer Performance report: one row per trainer (trainer × status matrix)
# ─────────────────────────────────────────────────────────────────────────────

TRAINER_REPORT_COLUMNS = [
    {"key": "trainer_id", "label": "Trainer ID"},
    {"key": "trainer_name", "label": "Trainer Name"},
    {"key": "branch", "label": "Branch"},
    {"key": "total", "label": "Trainings"},
    {"key": "upcoming", "label": "Upcoming"},
    {"key": "inprogress", "label": "In Progress"},
    {"key": "completed", "label": "Completed"},
    {"key": "pending", "label": "Pending"},
    {"key": "cancelled", "label": "Cancelled/Rescheduled"},
    {"key": "overdue", "label": "Overdue"},
    {"key": "participants", "label": "Participants"},
    {"key": "hours", "label": "Training Hours"},
    {"key": "man_days", "label": "Man Days"},
    {"key": "completion_pct", "label": "Completion %"},
]


@frappe.whitelist()
def get_trainer_performance_report(
    month=None,
    zone=None,
    region=None,
    district=None,
    branch=None,
    page=None,
    page_size=None,
    from_date=None,
    to_date=None,
):
    """Trainer × status matrix for a month or custom range.

    One row per trainer with training counts by status, total participants
    handled and total program hours. Admins see all trainers; trainers see
    only their own row (same owner-scope policy as other reports).
    """
    if not (_is_admin() or _is_trainer() or _is_manager()):
        frappe.throw(_("Only L&D Admin, L&D Manager and Trainers can generate this report."))
    start, end = _report_window(month, from_date, to_date)

    conds = [
        "t.docstatus < 2",
        "t.from_date <= %(end)s",
        "COALESCE(t.to_date, t.from_date) >= %(start)s",
    ]
    params = {"start": start, "end": end}
    for col in ("zone", "region", "district", "branch"):
        val = {"zone": zone, "region": region, "district": district, "branch": branch}[col]
        if val:
            conds.append(_geo_sql(col, val, "val_" + col, params))
    scope_cond = _owner_scope_sql(params)
    if scope_cond:
        conds.append(scope_cond)
    where = " AND ".join(conds)

    trainings = frappe.db.sql(
        "SELECT t.name, t.training_program, t.from_date, t.to_date, "
        "t.scheduled_dates, "
        "t.start_time, t.end_time, t.trainer, "
        "t.program_duration_hours, t.training_delivered, t.attendance_marked, "
        "t.pre_assessment_taken, t.post_assessment_taken, t.feedback_taken, t.status, "
        "t.status_override, "
        "t.number_of_participants, t.number_of_participants_attended "
        "FROM `tabTraining` t WHERE {where} "
        "ORDER BY t.from_date ASC, t.start_time ASC".format(where=where),
        params,
        as_dict=True,
    )
    if not trainings:
        return {"columns": TRAINER_REPORT_COLUMNS, "rows": [], "total": 0}

    names = [t.name for t in trainings]
    placeholders = ", ".join(["%s"] * len(names))
    pcounts = {}
    for parent, cnt in frappe.db.sql(
        f"SELECT parent, COUNT(*) FROM `tabTraining Participant` "
        f"WHERE parenttype = 'Training' AND parent IN ({placeholders}) "
        f"GROUP BY parent",
        names,
    ):
        pcounts[parent] = cnt

    today_str = str(frappe.utils.getdate())
    agg = {}
    for t in trainings:
        trainer = (t.trainer or "").strip()
        if not trainer:
            continue
        a = agg.setdefault(trainer, {
            "total": 0, "upcoming": 0, "inprogress": 0, "completed": 0,
            "pending": 0, "cancelled": 0, "overdue": 0, "participants": 0,
            "hours": 0.0, "completed_hours": 0.0,
        })
        a["total"] += 1
        status = get_training_status(_row_tag(t))
        end_str = str(t.to_date or t.from_date or "")[:10]
        # Keep lifecycle statuses out of the generic "Pending" bucket so
        # cancelled / postponed / rescheduled programmes are visible separately.
        if status == "Completed":
            a["completed"] += 1
        elif status == "In Progress":
            a["inprogress"] += 1
        elif status == "Upcoming":
            a["upcoming"] += 1
        elif status in ("Cancelled", "Postponed", "Rescheduled"):
            a["cancelled"] += 1
        else:
            a["pending"] += 1
        # A cancelled / postponed / rescheduled programme must never be marked
        # overdue against the trainer.
        if (
            end_str
            and end_str < today_str
            and status not in ("Completed", "Cancelled", "Postponed", "Rescheduled")
        ):
            a["overdue"] += 1
        p_cnt = pcounts.get(t.name, 0)
        if not p_cnt:
            p_cnt = int(t.number_of_participants_attended or t.number_of_participants or 0)
        a["participants"] += p_cnt
        _days = count_training_days(t.scheduled_dates, t.from_date, t.to_date)
        try:
            _trn_hours = float(t.program_duration_hours or 0)
        except (TypeError, ValueError):
            _trn_hours = 0.0
        # Some completed programmes have no stored duration but do have
        # start/end times — derive hours from them (same fallback as Adherence).
        if not _trn_hours:
            _dur = _training_hours(t.start_time, t.end_time, _days)
            try:
                _trn_hours = float(_dur) if _dur not in ("", None) else 0.0
            except (TypeError, ValueError):
                _trn_hours = 0.0
        a["hours"] += _trn_hours
        # Man Days are earned only by Completed programs.
        if status == "Completed":
            a["completed_hours"] += _trn_hours

    trainer_ids = _trainer_ids([_row_tag({"trainer": name}) for name in agg])
    emp_data = _employee_master({tid for tid in trainer_ids.values() if tid})
    emp_by_name = {}
    for emp_id, e in emp_data.items():
        if getattr(e, "employee_name", ""):
            emp_by_name[e.employee_name] = e
    branch_codes = {
        (getattr(e, "sahayog_branch", "") or "") for e in emp_data.values()
    }
    branch_codes.discard("")
    branch_meta = _branch_meta(branch_codes)

    out = []
    for name, a in agg.items():
        tid = trainer_ids.get(name) or ""
        e = emp_data.get(tid) if tid else emp_by_name.get(name)
        branch_code = (getattr(e, "sahayog_branch", "") or "") if e else ""
        bm = branch_meta.get(branch_code)
        # Show "code - Branch Name" (readable); fall back to the raw code or
        # blank when the trainer cannot be resolved to an Employee.
        branch_label = (
            f"{branch_code} - {bm.branch}" if bm and getattr(bm, "branch", "") else branch_code
        )
        hours = round(a["hours"], 1)
        completed_hours = round(a["completed_hours"], 1)
        completion_pct = round(a["completed"] * 100.0 / a["total"], 1) if a["total"] else 0
        if float(completion_pct).is_integer():
            completion_pct = int(completion_pct)
        try:
            # Man Days = completed-programme hours / 8; incomplete programmes
            # contribute 0 (so a trainer with no completed training shows 0).
            _trn_man_days = (completed_hours / 8) if completed_hours not in ("", None) else ""
            if _trn_man_days != "" and float(_trn_man_days).is_integer():
                _trn_man_days = int(_trn_man_days)
            else:
                _trn_man_days = round(_trn_man_days, 2) if _trn_man_days != "" else ""
        except (TypeError, ValueError):
            _trn_man_days = ""
        out.append({
            "trainer_id": tid,
            "trainer_name": name,
            "branch": branch_label,
            "total": a["total"],
            "upcoming": a["upcoming"],
            "inprogress": a["inprogress"],
            "completed": a["completed"],
            "pending": a["pending"],
            "cancelled": a["cancelled"],
            "overdue": a["overdue"],
            "participants": a["participants"],
            "hours": int(hours) if float(hours).is_integer() else hours,
            "man_days": _trn_man_days,
            "completion_pct": completion_pct,
        })
    out.sort(key=lambda r: (-r["total"], r["trainer_name"]))

    total = len(out)
    page, page_size, offset = _paginate_args(page, page_size)
    if page_size:
        out = out[offset:offset + page_size]
    return {"columns": TRAINER_REPORT_COLUMNS, "rows": out, "total": total}


class _RowTag(dict):
    """Minimal mapping so get_training_status / _trainer_ids accept a row."""

    def __getattr__(self, key):
        try:
            return self[key]
        except KeyError:
            return None


def _row_tag(row):
    return _RowTag((row or {}).items() if isinstance(row, dict) else {})


def _paginate_args(page, page_size):
    """Normalise (page, page_size, offset). page_size<=0/None-with-0 => no limit (all rows)."""
    if page_size in (None, 0):
        return 1, 0, 0
    try:
        page = max(1, int(page or 1))
    except (TypeError, ValueError):
        page = 1
    try:
        page_size = max(1, int(page_size or 50))
    except (TypeError, ValueError):
        page_size = 50
    return page, page_size, (page - 1) * page_size


# ─────────────────────────────────────────────────────────────────────────────
# Employee-wise training report (L&D Admin)
# BRD: "Employee wise training report for training attended YTD."
# ─────────────────────────────────────────────────────────────────────────────

EMPLOYEE_REPORT_COLUMNS = [
    {"key": "s_no", "label": "S.No"},
    {"key": "emp_id", "label": "Emp ID"},
    {"key": "employee_name", "label": "Employee Name"},
    {"key": "department", "label": "Department"},
    {"key": "division", "label": "Division"},
    {"key": "designation", "label": "Designation"},
    {"key": "branch_name", "label": "Branch"},
    {"key": "zone", "label": "Zone"},
    {"key": "training_date", "label": "Training Date"},
    {"key": "program_name", "label": "Training/Program Name"},
    {"key": "trainer_name", "label": "Trainer Name"},
    {"key": "status", "label": "Training Status"},
    {"key": "training_delivered", "label": "Training Delivered"},
    {"key": "attendance_marked", "label": "Attendance Marked"},
    {"key": "pre_assessment_taken", "label": "Pre-Assessment Taken"},
    {"key": "post_assessment_taken", "label": "Post-Assessment Taken"},
    {"key": "feedback_taken", "label": "Feedback Taken"},
]


@frappe.whitelist()
def get_employee_training_report(
    employee=None,
    from_date=None,
    to_date=None,
    zone=None,
    region=None,
    district=None,
    branch=None,
    page=None,
    page_size=None,
):
    """Employee-wise training history. One row per training participant.

    Defaults to the current financial year-to-date when no date bounds are given.
    Rows are paged at the SQL level (INNER JOIN on participants, LIMIT/OFFSET);
    ``page_size=0``/``None`` returns the full dataset for CSV export.
    """
    if not (_is_admin() or _is_trainer() or _is_manager()):
        frappe.throw(_("Only L&D Admin, L&D Manager and Trainers can generate this report."))

    today_dt = frappe.utils.getdate()
    from_dt = frappe.utils.getdate(from_date) if from_date else frappe.utils.getdate(f"{today_dt.year}-01-01")
    to_dt = frappe.utils.getdate(to_date) if to_date else today_dt
    if from_dt > to_dt:
        frappe.throw(_("From Date cannot be after To Date."))

    conds = [
        "t.docstatus < 2",
        "t.from_date <= %(to_dt)s",
        "COALESCE(t.to_date, t.from_date) >= %(from_dt)s",
    ]
    params = {"from_dt": str(from_dt), "to_dt": str(to_dt)}
    for col in ("zone", "region", "district", "branch"):
        val = {"zone": zone, "region": region, "district": district, "branch": branch}[col]
        if val:
            conds.append(_geo_sql(col, val, "val_" + col, params))
    scope_cond = _owner_scope_sql(params)
    if scope_cond:
        conds.append(scope_cond)

    q = (employee or "").strip().lower()
    if q:
        conds.append(
            "(LOWER(p.agent_employee) LIKE %(q)s OR LOWER(p.full_name) LIKE %(q)s)"
        )
        params["q"] = f"%{q}%"

    where = " AND ".join(conds)

    base = """
        FROM `tabTraining` t
        INNER JOIN `tabTraining Participant` p
          ON p.parent = t.name AND p.parenttype = 'Training'
        WHERE {where}
    """.format(where=where)

    total = frappe.db.sql("SELECT COUNT(*) " + base, params)[0][0]

    page, page_size, offset = _paginate_args(page, page_size)
    if page_size:
        page_params = dict(params, page_size=page_size, offset=offset)
        rows = frappe.db.sql(
            "SELECT t.name AS training_name, t.training_program, t.from_date, t.to_date, "
            "t.trainer, t.zone, t.training_delivered, t.attendance_marked, "
            "t.pre_assessment_taken, t.post_assessment_taken, t.feedback_taken, t.status, t.status_override, t.scheduled_dates, t.docstatus, "
            "p.idx, p.reference_doctype, p.agent_employee, p.full_name "
            + base
            + " ORDER BY t.from_date ASC, t.start_time ASC, p.idx ASC "
            "LIMIT %(page_size)s OFFSET %(offset)s",
            page_params,
            as_dict=True,
        )
    else:
        rows = frappe.db.sql(
            "SELECT t.name AS training_name, t.training_program, t.from_date, t.to_date, "
            "t.trainer, t.zone, t.training_delivered, t.attendance_marked, "
            "t.pre_assessment_taken, t.post_assessment_taken, t.feedback_taken, t.status, t.status_override, t.scheduled_dates, t.docstatus, "
            "p.idx, p.reference_doctype, p.agent_employee, p.full_name "
            + base
            + " ORDER BY t.from_date ASC, t.start_time ASC, p.idx ASC",
            params,
            as_dict=True,
        )

    if not rows:
        return {"columns": EMPLOYEE_REPORT_COLUMNS, "rows": [], "total": 0}

    emp_ids = {r.agent_employee for r in rows if r.agent_employee and r.reference_doctype == "Employee"}
    emp_data = _employee_master(emp_ids)
    branch_ids = {
        (getattr(e, "sahayog_branch", "") or "") for e in emp_data.values()
        if getattr(e, "sahayog_branch", "")
    }
    branch_meta = _branch_meta(branch_ids)

    def _yn(v):
        return "Yes" if v else "No"

    out = []
    seq = offset
    for r in rows:
        seq += 1
        is_emp = (r.reference_doctype or "Employee") == "Employee"
        e = emp_data.get(r.agent_employee) if is_emp and r.agent_employee else None
        emp_branch_code = (getattr(e, "sahayog_branch", "") or "") if e else ""
        branch_meta_row = branch_meta.get(emp_branch_code) if emp_branch_code else None
        date_label = str(r.from_date or "")[:10]
        if r.to_date and str(r.to_date)[:10] != str(r.from_date or "")[:10]:
            date_label += " to " + str(r.to_date)[:10]
        display_name = r.full_name or (e.employee_name if e else "") or r.agent_employee or ""
        status = get_training_status(_row_tag(r))
        out.append({
            "s_no": seq,
            "emp_id": (r.agent_employee or "") if is_emp else "",
            "employee_name": display_name,
            "department": (e.department or "") if e else "",
            "division": (getattr(e, "custom_division", "") or "") if e else "",
            "designation": (e.designation or "") if e else "",
            "branch_name": (
                (branch_meta_row.branch or branch_meta_row.name)
                if branch_meta_row
                else emp_branch_code or ((e.branch or "") if e else "")
            ),
            "zone": (getattr(e, "custom_zone", "") or "") or (r.zone or ""),
            "training_date": date_label,
            "program_name": r.training_program or "",
            "trainer_name": r.trainer or "",
            "status": status or "",
            "training_delivered": _yn(r.training_delivered),
            "attendance_marked": _yn(r.attendance_marked),
            "pre_assessment_taken": _yn(r.pre_assessment_taken),
            "post_assessment_taken": _yn(r.post_assessment_taken),
            "feedback_taken": _yn(r.feedback_taken),
        })
    return {"columns": EMPLOYEE_REPORT_COLUMNS, "rows": out, "total": total}


# ─────────────────────────────────────────────────────────────────────────────
# Team training view (Team Leaders)
# Same shape as the employee-wise report but scoped to the current user's
# reportees. Any role with a team can use it — no L&D Admin rights needed.
# ─────────────────────────────────────────────────────────────────────────────

TEAM_REPORT_COLUMNS = [
    {"key": "training_date", "label": "Date"},
    {"key": "employee_name", "label": "Employee"},
    {"key": "program_name", "label": "Training/Program"},
    {"key": "time_range", "label": "Time"},
    {"key": "location", "label": "Location"},
    {"key": "trainer_name", "label": "Trainer"},
    {"key": "status", "label": "Status"},
]


def _pretty_date_range(from_date, to_date):
    """Leader-friendly range: '17 Sep 2026' or '15–17 Sep 2026'."""
    try:
        f = frappe.utils.getdate(from_date) if from_date else None
        t = frappe.utils.getdate(to_date) if to_date else None
    except Exception:
        return str(from_date or "")[:10]
    if not f:
        return ""
    if not t or t == f:
        return f.strftime("%d %b %Y").lstrip("0")
    if f.year == t.year and f.month == t.month:
        return f"{f.day}–{t.day} {f.strftime('%b %Y')}"
    if f.year == t.year:
        return f"{f.strftime('%d %b')} – {t.strftime('%d %b %Y')}".replace(" 0", " ")
    return f"{f.strftime('%d %b %Y').lstrip('0')} – {t.strftime('%d %b %Y').lstrip('0')}"


@frappe.whitelist()
def get_my_team_members():
    """Reportees of the current user with all-time training counts."""
    team_ids = _require_team_access()
    members = frappe.db.get_all(
        "Employee",
        filters={"name": ["in", team_ids]},
        fields=["name", "employee_name"],
        order_by="employee_name asc",
        limit_page_length=0,
    )
    counts = {}
    placeholders = ", ".join(["%s"] * len(team_ids))
    for emp, cnt in frappe.db.sql(
        f"SELECT agent_employee, COUNT(*) FROM `tabTraining Participant` "
        f"WHERE parenttype = 'Training' AND agent_employee IN ({placeholders}) "
        f"GROUP BY agent_employee",
        team_ids,
    ):
        counts[emp] = cnt
    return [
        {
            "emp_id": m.name,
            "employee_name": m.employee_name or m.name,
            "training_count": counts.get(m.name, 0),
        }
        for m in members
    ]


@frappe.whitelist()
def get_team_training_report(
    employee=None,
    from_date=None,
    to_date=None,
    page=None,
    page_size=None,
):
    """Team-scoped training report. Shows all trainings where team members
    are the trainer — so a manager can track their team's training activity.
    Defaults to current year (Jan 1 → Dec 31).
    """
    team_ids = _require_team_access()

    today_dt = frappe.utils.getdate()
    from_dt = frappe.utils.getdate(from_date) if from_date else frappe.utils.getdate(f"{today_dt.year}-01-01")
    to_dt = frappe.utils.getdate(to_date) if to_date else frappe.utils.getdate(f"{today_dt.year}-12-31")
    if from_dt > to_dt:
        frappe.throw(_("From Date cannot be after To Date."))

    # Get team members' names (trainer field stores employee_name not ID)
    team_emp_data = frappe.db.get_all(
        "Employee",
        filters={"name": ["in", team_ids]},
        fields=["name", "employee_name", "sahayog_branch"],
    )
    team_names = [e.employee_name for e in team_emp_data if e.employee_name]

    if not team_names:
        return {"columns": TEAM_REPORT_COLUMNS, "rows": [], "total": 0}

    params = {"from_dt": str(from_dt), "to_dt": str(to_dt)}

    # Build trainer name keys for SQL IN clause
    trainer_keys = []
    for i, name in enumerate(team_names):
        key = f"tr_{i}"
        trainer_keys.append(f"%({key})s")
        params[key] = name

    conds = [
        "t.docstatus < 2",
        "t.from_date <= %(to_dt)s",
        "COALESCE(t.to_date, t.from_date) >= %(from_dt)s",
        f"t.trainer IN ({', '.join(trainer_keys)})",
    ]

    q = (employee or "").strip().lower()
    if q:
        # q can be emp_id (from dropdown) or free text (from search box)
        # resolve emp_id → employee_name so trainer field (which stores name) matches
        resolved_name = frappe.db.get_value("Employee", q.upper(), "employee_name") or q
        conds.append(
            "(LOWER(t.trainer) LIKE %(q)s OR LOWER(t.trainer) LIKE %(qn)s "
            "OR LOWER(t.training_program) LIKE %(q)s "
            "OR LOWER(t.training_location) LIKE %(q)s)"
        )
        params["q"] = f"%{q}%"
        params["qn"] = f"%{resolved_name.lower()}%"

    where = " AND ".join(conds)

    base = """
        FROM `tabTraining` t
        WHERE {where}
    """.format(where=where)

    total = frappe.db.sql("SELECT COUNT(*) " + base, params)[0][0]

    page, page_size, offset = _paginate_args(page, page_size)
    select_fields = (
        "SELECT t.name AS training_name, t.training_program, t.from_date, t.to_date, "
        "t.start_time, t.end_time, t.trainer, t.training_location, "
        "t.training_delivered, t.attendance_marked, "
        "t.pre_assessment_taken, t.post_assessment_taken, t.feedback_taken, t.status, "
        "t.status_override, t.scheduled_dates, t.docstatus "
    )
    order_limit = " ORDER BY t.from_date ASC, t.start_time ASC"
    if page_size:
        page_params = dict(params, page_size=page_size, offset=offset)
        rows = frappe.db.sql(
            select_fields + base + order_limit + " LIMIT %(page_size)s OFFSET %(offset)s",
            page_params,
            as_dict=True,
        )
    else:
        rows = frappe.db.sql(select_fields + base + order_limit, params, as_dict=True)

    if not rows:
        return {"columns": TEAM_REPORT_COLUMNS, "rows": [], "total": 0}

    # Build trainer name → employee map for enrichment
    trainer_name_to_emp = {e.employee_name: e for e in team_emp_data if e.employee_name}
    branch_ids = {e.sahayog_branch for e in team_emp_data if e.sahayog_branch}
    branch_meta = _branch_meta(branch_ids)

    out = []
    seq = offset
    for r in rows:
        seq += 1
        e = trainer_name_to_emp.get(r.trainer)
        emp_branch_code = (e.sahayog_branch or "") if e else ""
        branch_meta_row = branch_meta.get(emp_branch_code) if emp_branch_code else None
        from_str = str(r.from_date or "")[:10]
        to_str = str(r.to_date or r.from_date or "")[:10]
        status = get_training_status(_row_tag(r))
        start_fmt = _format_time(r.start_time)
        end_fmt = _format_time(r.end_time)
        if start_fmt and end_fmt:
            time_range = f"{start_fmt} – {end_fmt}"
        else:
            time_range = start_fmt or "—"
        branch_fallback = (
            (branch_meta_row.branch or branch_meta_row.name)
            if branch_meta_row
            else emp_branch_code
        )
        out.append({
            "s_no": seq,
            "name": r.training_name,
            "emp_id": e.name if e else "",
            "employee_name": "",  # blank until participant is added; Members cell shows — automatically
            "from_date": from_str,
            "to_date": to_str,
            "training_date": _pretty_date_range(from_str, to_str),
            "program_name": r.training_program or "",
            "time_range": time_range,
            "location": r.training_location or branch_fallback or "—",
            "trainer_name": r.trainer or "",
            "status": status or "",
            "docstatus": r.docstatus,
            "training_delivered": r.training_delivered or 0,
            "attendance_marked": r.attendance_marked or 0,
            "pre_assessment_taken": r.pre_assessment_taken or 0,
            "post_assessment_taken": r.post_assessment_taken or 0,
            "feedback_taken": r.feedback_taken or 0,
        })
    return {"columns": TEAM_REPORT_COLUMNS, "rows": out, "total": total}


@frappe.whitelist()
def get_trainer_options(enabled_only=True):
    """Active employees to pick as trainer / participants in the Add Training form."""
    filters = {}
    if enabled_only:
        filters["status"] = "Active"
    fields = ["name", "employee_name", "sahayog_branch"]
    # Optional enrichment for the 70/30 participant tables (backward-compatible:
    # extra keys are ignored by old frontends).
    for extra in ("department", "designation", "custom_division"):
        try:
            if frappe.db.has_column("Employee", extra):
                fields.append(extra)
        except Exception:
            pass
    return frappe.db.get_all(
        "Employee",
        filters=filters,
        fields=fields,
        order_by="employee_name asc",
        limit_page_length=0,
    )


@frappe.whitelist()
def get_agent_options(enabled_only=False):
    """All SwayamSevikas to pick as participants in the Add Training form.

    No status filter — agents of every status can be searched and added.
    ``enabled_only`` is kept for backward compatibility and is ignored.
    """
    return frappe.db.get_all(
        "Agent",
        fields=["name", "agent_name", "branch_name"],
        order_by="agent_name asc",
        limit_page_length=0,
    )


# ─────────────────────────────────────────────────────────────────────────────
# Permissions helpers
# ─────────────────────────────────────────────────────────────────────────────

def _require_can_write():
    if not (_is_admin() or _is_trainer() or _is_manager()):
        frappe.throw("You don't have permission to create trainings.")


def _ensure_can_update(doc):
    if _is_admin():
        return
    if _is_manager():
        if not _manager_can_access_training(doc):
            frappe.throw(_("You don't have permission to update this training."))
        return
    emp = frappe.db.get_value("Employee", {"user_id": frappe.session.user}, ["name", "employee_name"], as_dict=True) or {}
    emp_id = emp.get("name")
    emp_name = emp.get("employee_name")
    is_owner = (
        doc.owner == frappe.session.user
        or (emp_id and doc.trainer == emp_id)
        or (emp_name and doc.trainer == emp_name)
    )
    if not is_owner:
        frappe.throw(_("You don't have permission to update this training."))


def _require_completed(doc):
    """Extended trainer rights (type/time/budget) unlock only at 5/5 checks."""
    if not all(doc.get(f) for f in COMPLETION_FIELDS):
        frappe.throw(_("Allowed only after all completion checks are ticked."))


def _replace_geographies(training_name, geographies):
    """Replace a training's geography rows (see update_training_schedule)."""
    seen = []
    seen_set = set()
    for geo in geographies or []:
        if isinstance(geo, dict):
            code = (geo.get("branch") or geo.get("name") or "").strip()
        else:
            code = str(geo or "").strip()
        if code and code not in seen_set:
            seen_set.add(code)
            seen.append(code)
    if not seen:
        return
    resolved = []
    for code in seen:
        info = frappe.db.get_value(
            "Sahayog Branch", code, ["zone", "region", "district"], as_dict=True
        ) or {}
        resolved.append({
            "branch": code,
            "zone": info.get("zone") or "",
            "region": info.get("region") or "",
            "district": info.get("district") or "",
        })
    for row in frappe.db.get_all(
        "Training Geography", filters={"parent": training_name}, pluck="name"
    ):
        frappe.db.delete("Training Geography", row)
    for i, g in enumerate(resolved, start=1):
        frappe.get_doc({
            "doctype": "Training Geography",
            "parent": training_name,
            "parenttype": "Training",
            "parentfield": "geographies",
            "idx": i,
            **g,
        }).insert(ignore_permissions=True)
    first = resolved[0]
    frappe.db.set_value("Training", training_name, "branch", first["branch"])
    frappe.db.set_value("Training", training_name, "zone", first["zone"])
    frappe.db.set_value("Training", training_name, "region", first["region"])
    frappe.db.set_value("Training", training_name, "district", first["district"])


@frappe.whitelist()
def update_training_schedule(name, from_date=None, to_date=None, start_time=None, end_time=None, training_location=None, training_type=None, number_of_participants=None, geographies=None, is_adhoc=None, program_duration_hours=None, number_of_participants_attended=None):
    """
    Reschedule a training — L&D Admin can change anything; a trainer can
    reschedule only their own trainings (created by them or assigned to them).
    Updates date/time/location directly via db.set_value (no cancel/amend needed).
    Also accepts number_of_participants (expected headcount).
    """
    doc = frappe.get_doc("Training", name)
    _ensure_can_update(doc)

    old_from = str(doc.from_date or "")[:10]
    old_to = str(doc.to_date or doc.from_date or "")[:10]
    old_start = _normalize_time(doc.start_time) if doc.start_time else None
    old_end = _normalize_time(doc.end_time) if doc.end_time else None
    old_loc = doc.training_location or ""
    old_type = doc.training_type or ""
    had_schedule = bool(doc.from_date)

    if not from_date:
        frappe.throw(_("From Date is required."))

    to_date = to_date or from_date
    if frappe.utils.getdate(to_date) < frappe.utils.getdate(from_date):
        frappe.throw(_("To Date cannot be before From Date."))

    start_norm = _normalize_time(start_time) if start_time else None
    end_norm   = _normalize_time(end_time)   if end_time   else None

    if start_norm and end_norm:
        if frappe.utils.get_time(end_norm) <= frappe.utils.get_time(start_norm):
            frappe.throw(_("End Time must be after Start Time."))

    # Holiday rule (trainer-centric): block when the trainer or *all* selected
    # states are on holiday. A holiday in *some* states is allowed (warning).
    if geographies is not None:
        _geo_rows = frappe.parse_json(geographies) or []
        _branches = [
            (g.get("branch") or g.get("name"))
            for g in _geo_rows
            if isinstance(g, dict) and (g.get("branch") or g.get("name"))
        ]
    else:
        _branches = frappe.get_all("Training Geography", filters={"parent": name}, pluck="branch")

    # Multi-day reschedules persist actual conducted dates; single-day keeps
    # the existing holiday/Sunday block. Existing rows without this data keep
    # the old inclusive behaviour.
    multi_day = frappe.utils.getdate(to_date) > frappe.utils.getdate(from_date)
    _holiday_warnings = []
    if multi_day:
        _scheduled = compute_scheduled_dates(
            trainer=doc.trainer,
            from_date=from_date,
            to_date=to_date,
            branches=_branches,
        )
        if not _scheduled:
            frappe.throw(
                _(
                    "No valid training day remains after excluding Sundays/holidays "
                    "in the selected range."
                )
            )
        _scheduled_json = frappe.as_json(_scheduled)
    else:
        _block, _holiday_warnings = evaluate_training_holidays(
            trainer=doc.trainer,
            from_date=from_date,
            to_date=to_date,
            branches=_branches,
        )
        if _block:
            frappe.throw(_block)
        _scheduled_json = ""

    updates = {
        "from_date": from_date,
        "to_date":   to_date,
        "scheduled_dates": _scheduled_json,
    }
    if start_norm is not None:
        updates["start_time"] = start_norm
    if end_norm is not None:
        updates["end_time"] = end_norm
    if training_location is not None:
        updates["training_location"] = training_location
    if training_type is not None:
        if not training_type or training_type not in ("Classroom", "Virtual"):
            frappe.throw(_("Training Type is required and must be Classroom or Virtual."))
        updates["training_type"] = training_type
    if number_of_participants is not None:
        try:
            updates["number_of_participants"] = int(number_of_participants)
        except (TypeError, ValueError):
            frappe.throw(_("Number of Participants must be a whole number."))
        if updates["number_of_participants"] < 0:
            frappe.throw(_("Number of Participants cannot be negative."))
    if number_of_participants_attended is not None:
        try:
            updates["number_of_participants_attended"] = int(number_of_participants_attended)
        except (TypeError, ValueError):
            frappe.throw(_("Participants Attended must be a whole number."))
        if updates["number_of_participants_attended"] < 0:
            frappe.throw(_("Participants Attended cannot be negative."))
    if is_adhoc is not None:
        updates["is_adhoc"] = 1 if str(is_adhoc).strip().lower() in ("1", "true", "yes") else 0
    if program_duration_hours is not None:
        try:
            val = float(program_duration_hours)
        except (TypeError, ValueError):
            frappe.throw(_("Program Duration must be a number."))
        if val < 0:
            frappe.throw(_("Program Duration cannot be negative."))
        updates["program_duration_hours"] = val

    for field, value in updates.items():
        frappe.db.set_value("Training", name, field, value)

    # Geography replace (edit modal): participant auto-added branches and
    # manual branch edits were previously shown in the UI but never saved.
    # `geographies` = JSON list of {branch}; zone/region/district re-resolved
    # from Sahayog Branch, legacy fields mirror the first row. Skipped when
    # not sent (None) or empty (never wipe all rows by accident).
    if geographies is not None:
        _replace_geographies(name, frappe.parse_json(geographies) or [])

    to_date = to_date or from_date
    start_norm_cmp = _normalize_time(start_time) if start_time else None
    end_norm_cmp = _normalize_time(end_time) if end_time else None
    new_start = start_norm_cmp if start_norm_cmp is not None else old_start
    new_end = end_norm_cmp if end_norm_cmp is not None else old_end
    new_loc = training_location if training_location is not None else old_loc
    new_type = training_type if training_type is not None else old_type

    schedule_changed = (
        old_from != str(from_date)[:10]
        or old_to != str(to_date)[:10]
        or (old_start or "") != (new_start or "")
        or (old_end or "") != (new_end or "")
        or old_loc != (new_loc or "")
        or old_type != (new_type or "")
    )

    # Preserve original schedule (first-ever schedule) without overwriting.
    if not doc.original_from_date and (old_from or from_date):
        frappe.db.set_value("Training", name, "original_from_date", old_from or from_date)
        frappe.db.set_value("Training", name, "original_to_date", old_to or to_date)
        if old_start:
            frappe.db.set_value("Training", name, "original_start_time", old_start)
        if old_end:
            frappe.db.set_value("Training", name, "original_end_time", old_end)

    # Append previous schedule to history when an already-scheduled training changes.
    if had_schedule and schedule_changed:
        import json as _json
        hist_raw = frappe.db.get_value("Training", name, "schedule_history") or "[]"
        try:
            hist = _json.loads(hist_raw)
        except Exception:
            hist = []
        hist.append({
            "from_date": old_from,
            "to_date": old_to,
            "start_time": old_start,
            "end_time": old_end,
            "training_location": old_loc,
            "training_type": old_type,
        })
        frappe.db.set_value("Training", name, "schedule_history", _json.dumps(hist))

    if str(from_date)[:10] != old_from:
        frappe.db.set_value("Training", name, "invitation_7d_sent", 0)
        frappe.db.set_value("Training", name, "invitation_3d_sent", 0)

    # Rescheduled only when an already-scheduled training's schedule actually changed.
    if had_schedule and schedule_changed:
        frappe.db.set_value("Training", name, "status_override", "Rescheduled")

    frappe.db.commit()
    _result = {"success": True}
    if _holiday_warnings:
        _result["holiday_warnings"] = _holiday_warnings
    return _result


@frappe.whitelist()
def delete_training(name):
    """Delete a training — L&D Admin, or the trainer's own training
    (created by them or assigned to them)."""
    doc = frappe.get_doc("Training", name)
    _ensure_can_update(doc)
    if doc.docstatus == 1:
        doc.cancel()
    frappe.delete_doc("Training", name)
    return {"success": True}


@frappe.whitelist()
def cancel_training(name, reason=None):
    """Mark a training as Cancelled (system-set status)."""
    doc = frappe.get_doc("Training", name)
    _ensure_can_update(doc)
    if any(doc.get(f) for f in COMPLETION_FIELDS):
        frappe.throw(_("Cannot cancel a training that has started/completed."))
    if not doc.original_from_date and doc.from_date:
        doc.original_from_date = doc.from_date
        doc.original_to_date = doc.to_date or doc.from_date
        doc.original_start_time = doc.start_time
        doc.original_end_time = doc.end_time
    doc.status_override = "Cancelled"
    doc.cancelled_on = frappe.utils.getdate()
    doc.cancellation_reason = reason or ""
    doc.save(ignore_permissions=True)
    frappe.db.commit()
    return {"success": True}


@frappe.whitelist()
def postpone_training(name, reason=None):
    """Mark a training as Postponed (system-set status)."""
    doc = frappe.get_doc("Training", name)
    _ensure_can_update(doc)
    if any(doc.get(f) for f in COMPLETION_FIELDS):
        frappe.throw(_("Cannot postpone a training that has started/completed."))
    if not doc.original_from_date and doc.from_date:
        doc.original_from_date = doc.from_date
        doc.original_to_date = doc.to_date or doc.from_date
        doc.original_start_time = doc.start_time
        doc.original_end_time = doc.end_time
    doc.status_override = "Postponed"
    doc.postponed_on = frappe.utils.getdate()
    doc.postponement_reason = reason or ""
    doc.save(ignore_permissions=True)
    return {"success": True}



HISTORICAL_MAX_ROWS = 800
_HIST_COMPLETION_FIELDS = (
    "training_delivered",
    "attendance_marked",
    "pre_assessment_taken",
    "post_assessment_taken",
    "feedback_taken",
)


@frappe.whitelist()
def bulk_upload_training(month=None, historical=None):
    # Bulk upload v2: one row = one training. Columns: Training Date,
    # Program Name (or Training Title), Branch Code (SOL ID), Trainer ID
    # (Employee ID), Training Duration (days), Number of Participants.
    # When `month` (YYYY-MM, from the modal's month selector) is given,
    # only rows whose Training Date falls in that month are accepted —
    # other months are reported as row errors.
    #
    # Historical mode (`historical=1`): import past conducted trainings.
    # Skips the upload-month guard and the Sunday/holiday scheduling checks
    # (the training already happened), accepts To Date / times / completion
    # checks / closure / budget / remarks, and rejects future dates.
    if not _is_admin():
        frappe.throw(_("Only L&D Admin can bulk upload trainings."))
    historical = str(historical or "").strip().lower() in ("1", "true", "yes", "on")
    from frappe.utils.csvutils import read_csv_content
    from frappe.utils.xlsxutils import read_xlsx_file_from_attached_file
    import re

    file_doc = frappe.request.files.get("file")
    if not file_doc:
        return {"success": False, "message": _("No file uploaded")}

    try:
        ext = file_doc.filename.rsplit(".", 1)[-1].lower() if "." in file_doc.filename else ""
        content = file_doc.read()
        if ext == "csv":
            rows = read_csv_content(content)
        elif ext in ("xlsx", "xls"):
            # Pass raw bytes — Frappe reads them directly without creating a
            # File doc / DB query (the old unsaved File doc caused a 500).
            rows = read_xlsx_file_from_attached_file(fcontent=content)
        else:
            return {"success": False, "message": _("Unsupported file format: '{0}'. Please upload CSV or XLSX").format(ext or "unknown")}
        if not rows or len(rows) < 2:
            return {"success": False, "message": _("File is empty or has no data rows")}
        if historical:
            _data_rows = [r for r in rows[1:] if any(str(c or "").strip() for c in r)]
            if len(_data_rows) > HISTORICAL_MAX_ROWS:
                return {
                    "success": False,
                    "message": _(
                        "Historical upload allows up to {0} rows per file. "
                        "Please split the file (for example 3 months at a time) and upload again."
                    ).format(HISTORICAL_MAX_ROWS),
                }
        header = [h.strip() for h in rows[0]]
        header_lower = [h.strip().lower() for h in header]
        # Required columns (case-insensitive). Client-sheet aliases accepted:
        # Date->Training Date, Topic->Program Name, Branch Name->Branch Code,
        # "Program Duration in hours..."->duration hours,
        # "Number of participants invited"->headcount.
        # Branch Code is OPTIONAL (row + training can exist without a branch).
        # Day is derived from the date; Zone/Region auto-fetch from branch;
        # "attended" is marked later in the portal — all three are ignored.
        # One row = one training; no participant rows are added here.
        required = []
        if "training date" not in header_lower and "date" not in header_lower:
            required.append("Training Date (or Date)")
        if "trainer id" not in header_lower:
            required.append("Trainer ID")
        if "program name" not in header_lower and "training title" not in header_lower and "topic" not in header_lower:
            required.append("Program Name / Training Title (or Topic)")
        if required:
            return {"success": False, "message": _("Missing required column(s): {0}. Found: {1}").format(", ".join(required), ", ".join(header))}

        # Map lower->index (+ client header variants)
        col_idx = {h.lower(): i for i, h in enumerate(header)}
        for _h, _key in list(col_idx.items()):
            if _h.startswith("program duration"):
                col_idx.setdefault("program duration in hours", col_idx[_h])
            if _h.startswith("number of participants invited"):
                col_idx.setdefault("number of participants", col_idx[_h])
            if "attended" in _h:
                col_idx.setdefault("participants attended", col_idx[_h])

        def get_val(row, *keys):
            for key in keys:
                idx = col_idx.get(key.lower())
                if idx is not None and idx < len(row):
                    val = str(row[idx] or "").strip()
                    if val:
                        return val
            return ""

        def parse_training_date(raw):
            # Supports DD/MM/YYYY, DD-MM-YYYY, DD.MM.YYYY (and 2-digit year),
            # YYYY-MM-DD, and Excel datetime strings ("2026-10-03 00:00:00").
            # NOTE: frappe.utils.getdate("03-10-2026") parses as MM-DD-YYYY
            # (2026-03-10), so dash/dot dates must be handled explicitly here
            # and never fall through to getdate().
            s = str(raw or "").strip()
            if not s:
                raise ValueError("empty date")
            # Excel/CSV datetime strings: keep only the date part
            date_part = re.split(r"[T ]+", s, maxsplit=1)[0].strip()
            norm = re.sub(r"[.\-]+", "/", date_part)
            norm = re.sub(r"\s+/", "/", norm)
            norm = re.sub(r"/\s+", "/", norm)
            norm = norm.strip("/")
            m_iso = re.match(r"^(\d{4})/(\d{1,2})/(\d{1,2})$", norm)
            if m_iso:
                dated = f"{m_iso.group(1)}-{m_iso.group(2).zfill(2)}-{m_iso.group(3).zfill(2)}"
                frappe.utils.getdate(dated)  # validate
                return dated
            m_dmy = re.match(r"^(\d{1,2})/(\d{1,2})/(\d{2,4})$", norm)
            if m_dmy:
                dd = m_dmy.group(1).zfill(2)
                mm = m_dmy.group(2).zfill(2)
                yy = m_dmy.group(3)
                if len(yy) == 2:
                    yy = "20" + yy
                dated = f"{yy}-{mm}-{dd}"
                frappe.utils.getdate(dated)  # validate
                return dated
            # ISO with dashes (unambiguous) — validate strictly
            m_iso_dash = re.match(r"^(\d{4})-(\d{1,2})-(\d{1,2})$", date_part)
            if m_iso_dash:
                dated = f"{m_iso_dash.group(1)}-{m_iso_dash.group(2).zfill(2)}-{m_iso_dash.group(3).zfill(2)}"
                frappe.utils.getdate(dated)  # validate
                return dated
            raise ValueError(
                f"unsupported date format '{raw}'. Use DD/MM/YYYY or YYYY-MM-DD"
            )

        # Upload-month guard (modal month selector): rows outside the
        # selected month are rejected as errors, never created.
        sel_month = ""
        sel_label = ""
        if month and not historical:
            m = re.match(r"^(\d{4})-(\d{2})$", str(month).strip())
            if not m or not (1 <= int(m.group(2)) <= 12):
                return {"success": False, "message": _("Invalid upload month '{0}'. Use YYYY-MM.").format(month)}
            sel_month = f"{m.group(1)}-{m.group(2)}"
            sel_label = f"{calendar.month_name[int(m.group(2))]} {m.group(1)}"

        # System zone/region masters (for fuzzy sheet matching)
        valid_zones = [r[0] for r in frappe.db.sql(
            "SELECT DISTINCT zone FROM `tabSahayog Branch` "
            "WHERE zone IS NOT NULL AND zone != '' ORDER BY zone")]
        valid_regions = [r[0] for r in frappe.db.sql(
            "SELECT DISTINCT region FROM `tabSahayog Branch` "
            "WHERE region IS NOT NULL AND region != '' ORDER BY region")]

        def resolve_geo(raw, valid):
            """Sheet value -> system value. Exact (spacing/case-insensitive)
            first, then known aliases (HO = head office), then number-based
            (e.g. 'Zone 1' -> 'ZONE-1'). None = no match."""
            import re as _re
            token = _re.sub(r"\s+", " ", (raw or "")).strip().lower()
            if not token:
                return ""
            aliases = {
                "head office": "HO", "headoffice": "HO", "h.o.": "HO",
                "h o": "HO", "ho.": "HO",
            }
            if token in aliases and aliases[token] in valid:
                return aliases[token]
            lmap = {str(v).lower(): v for v in valid}
            if token in lmap:
                return lmap[token]
            m = _re.search(r"(\d+)", token)
            if m:
                num = m.group(1).lstrip("0") or "0"
                for v in valid:
                    vm = _re.search(r"(\d+)", str(v))
                    if vm and (vm.group(1).lstrip("0") or "0") == num:
                        return v
            return None

        def parse_yes_no(raw, label):
            """Yes/No checkbox column -> 1 / 0. Blank means 'not ticked'."""
            token = re.sub(r"\s+", "", str(raw or "")).lower()
            if not token:
                return 0
            if token in ("yes", "y", "1", "true", "t", "haan", "ha"):
                return 1
            if token in ("no", "n", "0", "false", "f", "nahi", "nahin"):
                return 0
            raise ValueError(label)

        def parse_time_value(raw):
            """HH:MM or HH:MM:SS -> HH:MM:SS (blank stays blank)."""
            s = str(raw or "").strip()
            if not s:
                return ""
            m = re.match(r"^(\d{1,2})[:.](\d{2})(?::(\d{2}))?$", s)
            if not m:
                raise ValueError(s)
            hh, mm, ss = int(m.group(1)), int(m.group(2)), int(m.group(3) or 0)
            if hh > 23 or mm > 59 or ss > 59:
                raise ValueError(s)
            return f"{hh:02d}:{mm:02d}:{ss:02d}"

        trainings = []
        errors = []
        unknown_programs = []
        corrected_programs = []
        program_warnings = []
        title_rows = _get_training_title_rows()
        for i, row in enumerate(rows[1:], start=2):
            if not any(str(c or "").strip() for c in row):
                continue
            training_date_raw = get_val(row, "Training Date", "Date")
            program = get_val(row, "Program Name", "Training Title", "Topic")
            branch_raw = get_val(row, "Branch Code", "Branch Name")
            trainer_id = get_val(row, "Trainer ID")
            type_raw = get_val(row, "Training Type", "Type")
            duration_raw = get_val(row, "Training Days", "Training Duration", "Duration", "Duration (Days)")
            count_raw = get_val(row, "Number of Participants", "No. of Participants", "Participants Count", "Participant Count", "Expected Participants", "Participants Invited")
            attended_raw = get_val(row, "Participants Attended", "Number of Participants Attended", "No. of Participants Attended", "Attended Count", "Attended", "Actual Attended")
            location_raw = get_val(row, "Training Location", "Location", "Venue")
            hours_raw = get_val(row, "Program Duration in Hours", "Program Duration", "Duration in Hours", "Duration Hours")
            # Historical-only columns (ignored in normal month-wise mode).
            to_date_raw = get_val(row, "To Date", "End Date")
            start_time_raw = get_val(row, "Start Time")
            end_time_raw = get_val(row, "End Time")
            delivered_raw = get_val(row, "Training Delivered", "Delivered")
            attendance_marked_raw = get_val(row, "Attendance Marked", "Attendance Taken")
            pre_assessment_raw = get_val(row, "Pre Assessment Taken", "Pre-Assessment Taken", "Pre Assessment")
            post_assessment_raw = get_val(row, "Post Assessment Taken", "Post-Assessment Taken", "Post Assessment")
            feedback_raw = get_val(row, "Feedback Taken", "Feedback")
            closure_raw = get_val(row, "Closure Report Shared", "Closure Sent", "Closure Report")
            budget_raw = get_val(row, "Budget Amount", "Budget")
            actual_raw = get_val(row, "Actual Expense", "Actual Cost", "Actual Expense (INR)")
            remarks_raw = get_val(row, "Trainer Remarks", "Remarks")

            if not training_date_raw:
                errors.append(f"Row {i}: Training Date is required")
                continue
            try:
                training_date = parse_training_date(training_date_raw)
            except Exception as e:
                errors.append(f"Row {i}: Invalid Training Date '{training_date_raw}': {e}")
                continue
            if sel_month and training_date[:7] != sel_month:
                errors.append(
                    f"Row {i}: Training Date '{training_date_raw}' is not in {sel_label} (selected upload month)"
                )
                continue
            # Sunday check skipped for historical imports — the training
            # already happened, including on past Sundays/holidays.
            _td = frappe.utils.getdate(training_date)
            _td_disp = f"{training_date[8:10]}/{training_date[5:7]}/{training_date[0:4]}"
            if historical:
                if _td > frappe.utils.getdate():
                    errors.append(
                        f"Row {i}: Training Date '{_td_disp}' is in the future — historical upload accepts past records only"
                    )
                    continue
            else:
                if _td.weekday() == 6:
                    errors.append(f"Row {i}: Training Date '{_td_disp}' is a Sunday — trainings cannot be scheduled on Sundays")
                    continue
                # Holiday check — trainer-centric (per-row Trainer ID), fallback to
                # uploader's holiday list only when no trainer is given.
                _trainer_for_row = (
                    trainer_id if (trainer_id and frappe.db.exists("Employee", trainer_id))
                    else frappe.db.get_value("Employee", {"user_id": frappe.session.user}, "name")
                )
                _block_hol, _holiday_skip = evaluate_training_holidays(
                    trainer=_trainer_for_row,
                    from_date=training_date,
                    to_date=training_date,
                )
                if _block_hol:
                    errors.append(f"Row {i}: {_block_hol}")
                    continue
            if not program or not str(program).strip():
                errors.append(f"Row {i}: Program Name / Training Title is required")
                continue
            raw_program = str(program).strip()
            matching_title = _resolve_training_title(raw_program, title_rows)
            if matching_title:
                canonical_program = str(matching_title.get("training_title") or raw_program).strip()
                if canonical_program != raw_program:
                    corrected_programs.append({
                        "row": i,
                        "original": raw_program,
                        "program": canonical_program,
                    })
            else:
                canonical_program = raw_program
                suggestions = _closest_program_names(raw_program, limit=3, title_rows=title_rows)
                unknown_programs.append({
                    "row": i,
                    "program": raw_program,
                    "suggestions": suggestions,
                })
                message = f"Row {i}: Unknown Program '{raw_program}'."
                if suggestions:
                    message += " Did you mean: " + ", ".join(suggestions) + "?"
                message += " Add it in Training Title / Aliases first, then upload again."
                errors.append(message)
                continue
            # Branch is optional: resolve when given, else blank geography.
            branch_code = ""
            if branch_raw:
                # SOL ID (Sahayog Branch.name) first, display name as fallback
                branch_code = frappe.db.get_value("Sahayog Branch", branch_raw, "name") or frappe.db.get_value("Sahayog Branch", {"branch": branch_raw}, "name")
                if not branch_code:
                    branch_code = frappe.db.get_value("Sahayog Branch", {"branch": ["like", branch_raw]}, "name")
                if not branch_code:
                    errors.append(f"Row {i}: Branch '{branch_raw}' not found")
                    continue
            if not trainer_id:
                errors.append(f"Row {i}: Trainer ID is required")
                continue
            if not frappe.db.exists("Employee", trainer_id):
                errors.append(f"Row {i}: Trainer ID '{trainer_id}' not found")
                continue
            trainer_name = frappe.db.get_value("Employee", trainer_id, "employee_name") or trainer_id
            # Training Type: Classroom / Virtual (case & spacing tolerant)
            type_token = "".join(str(type_raw or "").split()).lower()
            if type_token in ("classroom",):
                training_type = "Classroom"
            elif type_token in ("virtual",):
                training_type = "Virtual"
            else:
                errors.append(f"Row {i}: Training Type must be Classroom or Virtual (found '{type_raw}')")
                continue
            # Zone / Region: fuzzy-match sheet value to system master, then
            # cross-check against the branch's own geography (when a branch
            # is given). Sheet wins when the branch master is blank;
            # conflicts are rejected.
            branch_geo = frappe.db.get_value("Sahayog Branch", branch_code, ["zone", "region"], as_dict=True) if branch_code else None
            # Region accepts a single region, a comma-separated list
            # ("REGION-2, REGION-3"), or an All-variant (All / Region All /
            # Pan India) meaning every region. All of it is stored on the ONE
            # training — one sheet row never creates multiple trainings.
            region_raw = get_val(row, "Region")
            # Sheet uses many separators: comma, &, ;, /, + ("1,2&3", "1 & 3",
            # "Region-1,2,3,4"). Normalise them all to commas first.
            _rtmp = re.sub(r"[&;/+]", ",", str(region_raw or ""))
            _rtmp = re.sub(r"(?i)\band\b", ",", _rtmp)
            region_tokens = [t.strip() for t in _rtmp.split(",") if t.strip()]
            region_all = (
                len(region_tokens) == 1
                and re.sub(r"\s+", "", region_tokens[0]).lower() in (
                    "all", "allregion", "allregions", "regionall", "regionalls",
                    "panindia", "allindia",
                )
            )
            zone_sheet = resolve_geo(get_val(row, "Zone"), valid_zones)
            zone_sheet_input = (get_val(row, "Zone") or "").strip()
            zone_accepted_fresh = False
            if zone_sheet_input and zone_sheet is None:
                # Zone not present in the branch master yet (e.g. a new zone
                # like "Zone 7") - accept it as a free-form zone on the Training
                # zone (Data) field instead of rejecting the whole row.
                zone_sheet = re.sub(r"[\s_]+", "-", zone_sheet_input.upper()).strip("-")
                zone_accepted_fresh = True
            region_list = []
            if region_all:
                if branch_code:
                    errors.append(f"Row {i}: Region 'All' cannot be combined with Branch '{branch_raw}' — leave Branch blank or set a specific Region")
                    continue
                if not zone_sheet:
                    errors.append(f"Row {i}: Region 'All' needs a valid Zone in the Zone column (found '{get_val(row, 'Zone')}')")
                    continue
                region_list = ["All"]
            elif region_tokens:
                bad_token = None
                for _tok in region_tokens:
                    _rv = resolve_geo(_tok, valid_regions)
                    if _rv is None:
                        bad_token = _tok
                        break
                    if _rv not in region_list:
                        region_list.append(_rv)
                if bad_token is not None:
                    errors.append(f"Row {i}: Region '{bad_token}' not recognised (valid: {', '.join(valid_regions)} or 'All')")
                    continue
                if branch_code and len(region_list) > 1:
                    errors.append(f"Row {i}: Multiple regions cannot be combined with Branch '{branch_raw}' — leave Branch blank or set a single Region")
                    continue
                if zone_sheet and not zone_accepted_fresh:
                    zone_regions = {r[0] for r in frappe.db.sql(
                        "SELECT DISTINCT region FROM `tabSahayog Branch` "
                        "WHERE zone = %s AND region IS NOT NULL AND region != ''", (zone_sheet,))}
                    bad = [x for x in region_list if x not in zone_regions]
                    if bad:
                        errors.append(f"Row {i}: Region(s) '{', '.join(bad)}' are not in Zone '{zone_sheet}'")
                        continue
            _bz = (branch_geo.zone or "") if branch_geo else ""
            _br = (branch_geo.region or "") if branch_geo else ""
            zone_final = zone_sheet or _bz
            region_final = ", ".join(region_list) if region_list else _br
            if zone_sheet and _bz and zone_sheet != _bz:
                errors.append(f"Row {i}: Zone '{zone_sheet}' does not match branch '{branch_code}' (branch is in '{_bz}')")
                continue
            if len(region_list) == 1 and not region_all and _br and region_list[0] != _br:
                errors.append(f"Row {i}: Region '{region_list[0]}' does not match branch '{branch_code}' (branch is in '{_br}')")
                continue
            if not duration_raw:
                duration = 1
            else:
                try:
                    duration = int(float(duration_raw))
                except Exception:
                    errors.append(f"Row {i}: Invalid Training Duration '{duration_raw}'")
                    continue
                if duration < 1:
                    errors.append(f"Row {i}: Training Duration must be 1 or more")
                    continue
            if not count_raw:
                count = 0
            else:
                try:
                    count = int(float(count_raw))
                except Exception:
                    errors.append(f"Row {i}: Invalid Number of Participants '{count_raw}'")
                    continue
                if count < 0:
                    errors.append(f"Row {i}: Number of Participants cannot be negative")
                    continue
            if not attended_raw:
                attended_count = 0
            else:
                try:
                    attended_count = int(float(attended_raw))
                except Exception:
                    errors.append(f"Row {i}: Invalid Participants Attended '{attended_raw}'")
                    continue
                if attended_count < 0:
                    errors.append(f"Row {i}: Participants Attended cannot be negative")
                    continue
            # Program duration in hours: numbers only, blank allowed
            if not hours_raw:
                hours = None
            else:
                try:
                    hours = float(hours_raw)
                except Exception:
                    errors.append(f"Row {i}: Invalid Program Duration in Hours '{hours_raw}' (numbers only)")
                    continue
                if hours < 0:
                    errors.append(f"Row {i}: Program Duration in Hours cannot be negative")
                    continue
            # ── Historical-only fields ───────────────────────────────────
            to_date_value = ""
            hist_flags = {}
            budget = actual = None
            start_time_value = end_time_value = ""
            remarks_value = ""
            if historical:
                if to_date_raw:
                    try:
                        to_date_value = parse_training_date(to_date_raw)
                    except Exception as e:
                        errors.append(f"Row {i}: Invalid To Date '{to_date_raw}': {e}")
                        continue
                    if frappe.utils.getdate(to_date_value) < _td:
                        errors.append(f"Row {i}: To Date '{to_date_raw}' cannot be before Training Date")
                        continue
                    duration = (frappe.utils.getdate(to_date_value) - _td).days + 1
                try:
                    for _fld, _raw, _label in (
                        ("training_delivered", delivered_raw, "Training Delivered"),
                        ("attendance_marked", attendance_marked_raw, "Attendance Marked"),
                        ("pre_assessment_taken", pre_assessment_raw, "Pre Assessment Taken"),
                        ("post_assessment_taken", post_assessment_raw, "Post Assessment Taken"),
                        ("feedback_taken", feedback_raw, "Feedback Taken"),
                        ("closure_sent", closure_raw, "Closure Report Shared"),
                    ):
                        hist_flags[_fld] = parse_yes_no(_raw, _label)
                except ValueError as e:
                    errors.append(f"Row {i}: {e} must be Yes or No")
                    continue
                if budget_raw:
                    try:
                        budget = float(re.sub(r"[₹,$,\s]", "", str(budget_raw)))
                    except Exception:
                        errors.append(f"Row {i}: Invalid Budget Amount '{budget_raw}'")
                        continue
                    if budget < 1:
                        errors.append(f"Row {i}: Budget Amount must be at least ₹1")
                        continue
                if actual_raw:
                    try:
                        actual = float(re.sub(r"[₹,$,\s]", "", str(actual_raw)))
                    except Exception:
                        errors.append(f"Row {i}: Invalid Actual Expense '{actual_raw}'")
                        continue
                    if actual < 0:
                        errors.append(f"Row {i}: Actual Expense cannot be negative")
                        continue
                if budget is not None and actual is not None and actual > budget:
                    errors.append(f"Row {i}: Actual Expense cannot exceed Budget Amount")
                    continue
                _hist_score = sum(1 for _f in _HIST_COMPLETION_FIELDS if hist_flags.get(_f))
                if _hist_score == len(_HIST_COMPLETION_FIELDS) and (budget is None or actual is None):
                    errors.append(
                        f"Row {i}: Completed historical training needs Budget Amount and Actual Expense"
                    )
                    continue
                if _hist_score < len(_HIST_COMPLETION_FIELDS):
                    program_warnings.append(
                        f"Row {i}: {_hist_score}/5 completion checks — this record will show as "
                        f"{'In Progress' if _hist_score else 'Pending'}, not Completed "
                        f"(MIS report includes Completed trainings only)"
                    )
                try:
                    start_time_value = parse_time_value(start_time_raw)
                    end_time_value = parse_time_value(end_time_raw)
                except ValueError:
                    errors.append(f"Row {i}: Start Time / End Time must be HH:MM (24-hour)")
                    continue
                if start_time_value and end_time_value and end_time_value < start_time_value:
                    errors.append(f"Row {i}: End Time cannot be before Start Time")
                    continue
                if bool(start_time_value) != bool(end_time_value):
                    errors.append(f"Row {i}: Start Time and End Time must both be given, or both left blank")
                    continue
                remarks_value = remarks_raw
            trainings.append({
                "training_date": training_date,
                "program": canonical_program,
                "branch_code": branch_code,
                "trainer_name": trainer_name.strip(),
                "training_type": training_type,
                "zone": zone_final,
                "region": region_final,
                "duration": duration,
                "count": count,
                "attended_count": attended_count,
                "hours": hours,
                "location": location_raw,
                "to_date": to_date_value,
                "start_time": start_time_value,
                "end_time": end_time_value,
                "flags": hist_flags,
                "budget": budget,
                "actual": actual,
                "remarks": remarks_value,
                "historical": historical,
            })

        if not trainings:
            return {
                "success": False,
                "message": _("No valid trainings found"),
                "errors": errors,
                "unknown_programs": unknown_programs,
                "corrected_programs": corrected_programs,
                "warnings": program_warnings,
            }

        created = 0
        skipped = 0
        seen = set()
        for t in trainings:
            from_date = t["training_date"]
            # Duration: to_date = from_date + (duration - 1); historical rows
            # may carry an explicit To Date computed earlier.
            to_date = t.get("to_date") or str(frappe.utils.add_days(from_date, t["duration"] - 1))
            # Skip when the same program already exists on the same date with
            # the same trainer — within file and in the database. Same
            # program/date with a different trainer is a separate training.
            key = (from_date, t["program"].strip().lower(), t["trainer_name"].strip().lower())
            try:
                if key in seen or frappe.db.exists("Training", {"from_date": from_date, "training_program": t["program"], "trainer": t["trainer_name"]}):
                    skipped += 1
                    seen.add(key)
                    continue
                seen.add(key)
                doc = frappe.new_doc("Training")
                doc.training_program = t["program"]
                doc.from_date = from_date
                doc.to_date = to_date
                doc.trainer = t["trainer_name"]
                doc.training_type = t["training_type"]
                doc.training_location = t["location"]
                doc.number_of_participants = t["count"]
                doc.number_of_participants_attended = t["attended_count"]
                if t["hours"] is not None:
                    doc.program_duration_hours = t["hours"]
                if t.get("historical"):
                    # Past records: skip Sunday/holiday scheduling validation.
                    doc.flags.ignore_holiday_check = True
                    # Unknown historical times stay blank; don't invent 10:00
                    # or auto-fill end from Program Duration in Hours.
                    doc.flags.ignore_time_autofill = True
                    doc.start_time = t.get("start_time") or ""
                    doc.end_time = t.get("end_time") or ""
                    for _fld, _val in (t.get("flags") or {}).items():
                        setattr(doc, _fld, 1 if _val else 0)
                    if t.get("budget") is not None:
                        doc.budget_amount = t["budget"]
                    if t.get("actual") is not None:
                        doc.actual_expense = t["actual"]
                    if t.get("remarks"):
                        doc.trainer_remarks = t["remarks"]
                else:
                    doc.start_time = ""
                    doc.end_time = ""
                # Branch geography only when a branch was given (district from
                # master); otherwise zone/region live on the legacy fields.
                if t["branch_code"]:
                    _dgeo = frappe.db.get_value("Sahayog Branch", t["branch_code"], ["district"], as_dict=True) or {}
                    doc.append("geographies", {"branch": t["branch_code"], "zone": t["zone"], "region": t["region"], "district": _dgeo.district or ""})
                # Legacy sync handled in before_save, but set first for safety
                if doc.geographies:
                    doc.branch = doc.geographies[0].branch
                    doc.zone = doc.geographies[0].zone
                    doc.region = doc.geographies[0].region
                    doc.district = doc.geographies[0].district
                else:
                    doc.zone = t["zone"]
                    doc.region = t["region"]
                # No participant rows here — headcount lives in
                # number_of_participants; rows are added separately.
                doc.insert(ignore_permissions=True)
                created += 1
            except Exception as e:
                import traceback
                frappe.log_error(traceback.format_exc(), "Bulk Upload Training")
                _fd = from_date
                _fd_disp = f"{_fd[8:10]}/{_fd[5:7]}/{_fd[0:4]}" if len(_fd) == 10 else _fd
                errors.append(f"Training {t['program']} on {_fd_disp}: {str(e)}")

        # Build response
        msg = f"Created {created} trainings"
        if skipped:
            msg += f", Skipped {skipped} duplicates"
        if corrected_programs:
            msg += f", {len(corrected_programs)} program names corrected"
        if unknown_programs:
            msg += f", {len(unknown_programs)} unknown programs"
        if errors:
            msg += f", {len(errors)} errors"
        return {
            "success": True,
            "message": msg,
            "created": created,
            "skipped": skipped,
            "errors": errors,
            "unknown_programs": unknown_programs,
            "corrected_programs": corrected_programs,
            "warnings": program_warnings,
            "total_groups": len(trainings),
        }
    except Exception as e:
        import traceback
        frappe.log_error(traceback.format_exc(), "Bulk Upload Training")
        return {"success": False, "message": _("Unexpected error: {0}").format(str(e))}


@frappe.whitelist()
def get_bulk_upload_template(historical=None):
    # One row = one training. No participant rows — headcount goes in
    # "Number of Participants". Duration auto-sets To Date in the app.
    # Sample uses real program / SOL ID / trainer ID values from the system.
    import csv, io
    hist = str(historical or "").strip().lower() in ("1", "true", "yes", "on")
    out = io.StringIO()
    w = csv.writer(out)
    if hist:
        w.writerow([
            "S.No", "Training Date", "Program Name", "Branch Code",
            "Zone", "Region", "Trainer ID", "Training Type", "Training Location",
            "Training Days", "Program Duration in Hours",
            "Number of Participants", "Participants Attended", "Training Delivered",
            "Attendance Marked", "Pre Assessment Taken", "Post Assessment Taken",
            "Feedback Taken", "Closure Report Shared", "Budget Amount",
            "Actual Expense", "Trainer Remarks",
        ])
        w.writerow([
            "1", "15/01/2026", "CRM Training", "1000", "ZONE-1", "HO",
            "1754", "Classroom", "GONDIA-HO", "3", "18",
            "20", "18", "Yes", "Yes", "Yes", "Yes", "Yes", "Yes",
            "15000", "12000", "Historical record migrated from legacy sheet",
        ])
    else:
        w.writerow(["S.No", "Training Date", "Program Name", "Branch Code", "Zone", "Region", "Trainer ID", "Training Type", "Training Location", "Training Days", "Program Duration in Hours", "Number of Participants", "Participants Attended"])
        w.writerow(["1", "28/09/2026", "CRM Training", "1000", "ZONE-1", "HO", "1754", "Classroom", "GONDIA-HO", "3", "6", "20", "18"])
        w.writerow(["2", "29/09/2026", "JLL Process Training", "1012", "ZONE-1", "REGION-1", "8751", "Virtual", "GONDIA", "1", "2", "15", "15"])
    return out.getvalue()


@frappe.whitelist()
def get_branch_geo(branch):
    """Return zone / region / district for a Sahayog Branch (used by Add Training modal)."""
    if not branch:
        return {}
    geo = frappe.db.get_value(
        "Sahayog Branch", branch, ["zone", "region", "district"], as_dict=True
    )
    return geo or {}


# ─────────────────────────────────────────────────────────────────────────────
# L&D Training Dashboard — consolidated data API
# ─────────────────────────────────────────────────────────────────────────────

# Legacy client's programme classification. Each category maps to the programmes
# it contains; names are matched case/punctuation-insensitively. Enabled Training
# Title master records take priority; hard-coded matching remains as fallback.
TRAINING_CATEGORY_PROGRAMS = {
    "Functional Training": [
        ("AUDIT TRAINING", ["Audit Training Program"]),
        ("BBMC", ["Branch Manager Business Accumen Program", "Branch Manager Business Acumen Program",
                  "Branch Business Master Class/ License to Operate"]),
        ("Branch Operations Excellence Program", []),
        ("Branch Visit", ["BRANCH VISIT"]),
        ("CRM Training", []),
        ("DDS Product Training", []),
        ("Enablement program", ["Enablement Program"]),
        ("Insurance Excellance Program", ["Insurance Excellence Program"]),
        ("S-ONE Program", ["S One Program"]),
        ("Utkarsh Training", ["Utkarsh - Elevation Journey"]),
    ],
    "Retail Asset Training": [
        ("FOT Induction Program", ["FOT Star Induction Program"]),
        ("JLL Process Training", []),
        ("JLL Refresher Training", []),
        ("Liecence to Operate JLL", ["License to Operate JLL", "Licence to Operate JLL", "RAMC/LTO", "LTO"]),
        ("Retail Asset Master Class", []),
        ("UTKARSH - JLL", []),
    ],
    "SS Training": [
        ("Aarambh Workshop", ["AARAMBH WORKSHOP"]),
        ("NIRMAN WORKSHOP", []),
        ("PRAGATI PATH WORKSHOP", []),
    ],
}
OTHER_TRAINING_CATEGORY = "Other"


def _norm_program_name(value):
    """Lower-case and strip everything except letters/digits for loose matching."""
    return re.sub(r"[^a-z0-9]", "", str(value or "").lower())


# normalized alias -> (category, display programme name); legacy fallback when
# a Training Title master match is not available.
_PROGRAM_CATEGORY_LOOKUP = {}
for _category, _programs in TRAINING_CATEGORY_PROGRAMS.items():
    for _display, _aliases in _programs:
        for _alias in [_display, *_aliases]:
            _PROGRAM_CATEGORY_LOOKUP[_norm_program_name(_alias)] = (_category, _display)


def _title_aliases(raw_aliases):
    """Return explicit aliases; one alternate name per line."""
    if not raw_aliases:
        return []
    if isinstance(raw_aliases, (list, tuple, set)):
        values = raw_aliases
    else:
        values = str(raw_aliases).splitlines()
    return [str(alias).strip() for alias in values if str(alias).strip()]


def _get_training_title_rows():
    """Enabled Training Title master rows; safe before migration."""
    try:
        return frappe.db.get_all(
            "Training Title",
            filters={"enabled": 1},
            fields=["name", "training_title", "category", "aliases", "division"],
            order_by="training_title asc",
            limit_page_length=0,
        )
    except Exception:
        # Schema may not be migrated yet; legacy matching remains available.
        try:
            return frappe.db.get_all(
                "Training Title",
                filters={"enabled": 1},
                fields=["name", "training_title"],
                order_by="training_title asc",
                limit_page_length=0,
            )
        except Exception:
            return []


def _resolve_training_title(program, title_rows=None):
    """Match raw programme name to enabled Training Title + explicit aliases."""
    key = _norm_program_name((program or "").strip() if isinstance(program, str) else program)
    if not key:
        return None
    rows = _get_training_title_rows() if title_rows is None else title_rows
    for row in rows or []:
        title = str(row.get("training_title") or "").strip()
        if not title:
            continue
        names = [title, *_title_aliases(row.get("aliases"))]
        if any(_norm_program_name(name) == key for name in names):
            return row
    return None


def _canonical_training_program(program):
    """Canonicalize known titles/aliases without renaming unknown history."""
    raw = (program or "").strip()
    match = _resolve_training_title(raw)
    if match:
        return str(match.get("training_title") or raw).strip()
    return raw


def _closest_program_names(program, limit=3, title_rows=None):
    """Suggestions only; never auto-apply a fuzzy match."""
    import difflib

    raw = str(program or "").strip()
    if not raw:
        return []
    rows = _get_training_title_rows() if title_rows is None else title_rows
    names = []
    for row in rows or []:
        title = str(row.get("training_title") or "").strip()
        if title:
            names.append(title)
        names.extend(_title_aliases(row.get("aliases")))
    for _category, _display in _PROGRAM_CATEGORY_LOOKUP.values():
        names.append(_display)
    deduped = []
    seen = set()
    for name in names:
        key = _norm_program_name(name)
        if not key or key in seen:
            continue
        seen.add(key)
        deduped.append(name)
    return difflib.get_close_matches(raw, deduped, n=limit, cutoff=0.55)


def _program_category(program, title_rows=None):
    """Return (category, display programme name) for a Training programme name."""
    raw = str(program or "").strip()
    match = _resolve_training_title(raw, title_rows)
    if match:
        match_category = str(match.get("category") or "").strip()
        display = str(match.get("training_title") or raw).strip()
        if match_category:
            return match_category, display
        # Schema exists but is not migrated / no explicit category yet.
        found = _PROGRAM_CATEGORY_LOOKUP.get(_norm_program_name(raw or display))
        if found:
            return found[0], display or found[1]
        return OTHER_TRAINING_CATEGORY, display
    found = _PROGRAM_CATEGORY_LOOKUP.get(_norm_program_name(raw))
    if found:
        return found
    return OTHER_TRAINING_CATEGORY, (raw or "Unspecified")


@frappe.whitelist()
def get_dashboard_data(year=None, month=None, zone=None, region=None, district=None, branch=None, trainer=None, program=None):
    """
    Single API call for the L&D Training Dashboard.
    Returns: kpis, zone_table, monthly_trend, program_coverage, category_coverage,
             upcoming_trainings, insights.
    Only accessible to L&D Admin / System Manager.
    """
    # Accessible to all users. Admins see everything; non-admins are scoped
    # to their Report Preference (geo) when one is configured.
    _scope = None if _is_admin() else _pref_geo_scope()

    import calendar as cal_mod

    today = frappe.utils.getdate()
    year = int(year) if year else today.year
    month = int(month) if month else today.month
    year, month = _safe_year_month(year, month)

    last_day = cal_mod.monthrange(year, month)[1]
    month_start = f"{year}-{month:02d}-01"
    month_end   = f"{year}-{month:02d}-{last_day}"
    today_str   = str(today)

    # ---------- Fetch all Training rows for the month ----------
    filters = {
        "docstatus": ["<", 2],
        "from_date": ["<=", month_end],
    }
    all_rows = frappe.db.get_all(
        "Training", filters=filters,
        fields=[
            "name", "owner", "from_date", "to_date", "start_time", "status",
            "training_program", "trainer", "zone", "region", "district", "branch",
            "training_type", "is_adhoc", "number_of_participants",
            *COMPLETION_FIELDS, "budget_amount", "actual_expense", "status_override",
        ],
        order_by="from_date asc",
        limit_page_length=5000,
    )
    # keep only rows whose end (to_date or from_date) falls within the month
    all_rows = [r for r in all_rows if str(r.to_date or r.from_date or "")[:10] >= month_start]

    # Trainers/Managers are exempt from the Permission Manager geo filter, so
    # keep their dashboard limited to their own / team trainings.
    if not _is_admin():
        if _is_manager():
            all_rows = [r for r in all_rows if _manager_can_access_training(r)]
        elif _is_trainer():
            _own = _owner_scope()
            all_rows = [
                r for r in all_rows
                if r.owner == _own.get("owner")
                or (_own.get("trainer") and r.trainer == _own.get("trainer"))
            ]

    # trainer filter (param was previously unused)
    trainer_keys_set = None
    if trainer and str(trainer).strip():
        t = str(trainer).strip()
        emp = frappe.db.get_value("Employee", t, ["name", "employee_name"], as_dict=True)
        if not emp:
            emp = frappe.db.get_value("Employee", {"employee_name": t}, ["name", "employee_name"], as_dict=True)
        keys = {k for k in ((emp["name"], emp["employee_name"]) if emp else (t,)) if k}
        trainer_keys_set = keys
        # Managers may view their reportees; trainers only themselves.
        if not _is_admin():
            if _is_manager():
                if not _manager_trainer_allowed(keys):
                    frappe.throw(_("You can only view dashboard data for your team."), frappe.PermissionError)
            else:
                self_emp = frappe.db.get_value("Employee", {"user_id": frappe.session.user}, ["name", "employee_name"], as_dict=True)
                self_keys = {k for k in ((self_emp["name"], self_emp["employee_name"]) if self_emp else ()) if k}
                if not (keys & self_keys):
                    frappe.throw(_("You can only view your own dashboard."), frappe.PermissionError)
        all_rows = [r for r in all_rows if (r.trainer or "") in keys]

    # geo filter
    geo_names = [r.name for r in all_rows]
    geo_map = _get_geographies_map(geo_names) if geo_names else {}

    if _scope:
        all_rows = [r for r in all_rows if _in_pref_geo(geo_map.get(r.name, []), r, _scope)]

    def geo_ok(r):
        geos = geo_map.get(r.name, [])
        if geos:
            return _geography_matches(geos, zone, region, district, branch)
        if zone     and r.zone     != zone:     return False
        if region   and not _region_match(r.region, region): return False
        if district and r.district != district: return False
        if branch   and r.branch   != branch:   return False
        return True

    def prog_ok(r):
        if not program: return True
        return (r.training_program or "") == program

    def trainer_ok(r):
        if not trainer: return True
        if trainer_keys_set:
            return (r.trainer or "") in trainer_keys_set
        return (r.trainer or "") == trainer

    rows = [r for r in all_rows if geo_ok(r) and prog_ok(r) and trainer_ok(r)]

    # ---------- Prev month for % change ----------
    pm = month - 1 if month > 1 else 12
    py = year if month > 1 else year - 1
    pm_last = cal_mod.monthrange(py, pm)[1]
    pm_start = f"{py}-{pm:02d}-01"
    pm_end   = f"{py}-{pm:02d}-{pm_last}"
    prev_rows_raw = frappe.db.get_all(
        "Training", filters={"docstatus": ["<", 2], "from_date": ["<=", pm_end]},
        fields=["name", "owner", "from_date", "to_date", "status", "status_override", "trainer", *COMPLETION_FIELDS],
        limit_page_length=5000,
    )
    prev_rows = [r for r in prev_rows_raw if str(r.to_date or r.from_date or "")[:10] >= pm_start]
    if _is_manager() and not _is_admin():
        prev_rows = [r for r in prev_rows if _manager_can_access_training(r)]

    def _st(r):
        sc = sum(1 for f in COMPLETION_FIELDS if r.get(f))
        if sc == 5: return "completed"
        if sc > 0:  return "inprogress"
        so = str(r.get("status_override") or r.get("status") or "").lower()
        if so in ("cancelled", "postponed", "rescheduled"): return so
        end = str(r.to_date or r.from_date or "")[:10]
        if not end: return "draft"
        return "upcoming" if end >= today_str else "pending"

    # ---------- KPIs ----------
    total   = len(rows)
    comp    = sum(1 for r in rows if _st(r) == "completed")
    inp     = sum(1 for r in rows if _st(r) == "inprogress")
    upc     = sum(1 for r in rows if _st(r) == "upcoming")
    pend    = sum(1 for r in rows if _st(r) == "pending")
    canc    = sum(1 for r in rows if _st(r) == "cancelled")
    comp_rate = round(comp / total * 100) if total else 0

    pt = len(prev_rows)
    pc = sum(1 for r in prev_rows if _st(r) == "completed")
    pu = sum(1 for r in prev_rows if _st(r) == "upcoming")
    pp = sum(1 for r in prev_rows if _st(r) == "pending")
    pi = sum(1 for r in prev_rows if _st(r) == "inprogress")
    pr = round(pc / pt * 100) if pt else 0

    def _chg(cur, prev):
        if not prev: return None
        return round((cur - prev) / prev * 100)

    kpis = {
        "total_planned":   {"value": total,     "prev": pt,  "change": _chg(total, pt)},
        "conducted":       {"value": comp,       "prev": pc,  "change": _chg(comp, pc)},
        "upcoming":        {"value": upc,        "prev": pu,  "change": _chg(upc, pu)},
        "inprogress":      {"value": inp,        "prev": pi,  "change": _chg(inp, pi)},
        "pending":         {"value": pend,       "prev": pp,  "change": _chg(pend, pp)},
        "completion_rate": {"value": comp_rate,  "prev": pr,  "change": _chg(comp_rate, pr)},
    }

    # ---------- Daily / Weekly / Monthly coverage ----------
    import datetime
    is_curr_m = (year == today.year and month == today.month)
    if is_curr_m:
        ref_day = today
        ref_day_str = today_str
        ref_dow = ref_day.weekday()
        wk_start = ref_day - datetime.timedelta(days=ref_dow)
        wk_end   = wk_start + datetime.timedelta(days=6)
        wk_s, wk_e = str(wk_start)[:10], str(wk_end)[:10]
        monthly_end = today_str
    elif (year, month) < (today.year, today.month):
        # Past month: show month-end as reference
        ref_day = frappe.utils.getdate(month_end)
        ref_day_str = month_end
        ref_dow = ref_day.weekday()
        wk_start = ref_day - datetime.timedelta(days=ref_dow)
        wk_end   = ref_day
        wk_s, wk_e = str(wk_start)[:10], str(wk_end)[:10]
        monthly_end = month_end
    else:
        # Future month: show month-start as reference
        ref_day = frappe.utils.getdate(month_start)
        ref_day_str = month_start
        ref_dow = ref_day.weekday()
        wk_start = ref_day
        wk_end   = min(frappe.utils.getdate(month_end), ref_day + datetime.timedelta(days=6))
        wk_s, wk_e = str(wk_start)[:10], str(wk_end)[:10]
        monthly_end = month_end

    # Daily: reference day's trainings
    day_rows = [r for r in rows if str(r.from_date or "")[:10] <= ref_day_str <= str(r.to_date or r.from_date or "")[:10]]
    d_planned = len(day_rows)
    d_conducted = sum(1 for r in day_rows if _st(r) == "completed")
    d_pending = d_planned - d_conducted

    # Weekly: reference week
    wk_rows = [r for r in rows if str(r.from_date or "")[:10] <= wk_e and str(r.to_date or r.from_date or "")[:10] >= wk_s]
    w_planned = len(wk_rows)
    w_conducted = sum(1 for r in wk_rows if _st(r) == "completed")
    w_pending = w_planned - w_conducted

    m_conducted = comp
    m_pending = pend + inp

    coverage = {
        "daily":   {"label": ref_day_str, "planned": d_planned, "conducted": d_conducted, "pending": d_pending, "pct": round(d_conducted/d_planned*100) if d_planned else 0},
        "weekly":  {"label": f"{wk_s} to {wk_e}", "planned": w_planned, "conducted": w_conducted, "pending": w_pending, "pct": round(w_conducted/w_planned*100) if w_planned else 0},
        "monthly": {"label": f"{month_start} to {monthly_end}", "planned": total, "conducted": m_conducted, "pending": m_pending, "pct": comp_rate},
    }

    # ---------- Monthly trend (weekly buckets in current month) ----------
    trend = []
    wk = 1
    d = frappe.utils.getdate(month_start)
    last_d = frappe.utils.getdate(month_end)
    while d <= last_d:
        w_end = min(d + datetime.timedelta(days=6), last_d)
        ws, we = str(d)[:10], str(w_end)[:10]
        wrows = [r for r in rows if str(r.from_date or "")[:10] <= we and str(r.to_date or r.from_date or "")[:10] >= ws]
        trained = sum(1 for r in wrows if _st(r) == "completed")
        planned_w = len(wrows)
        trend.append({
            "label": f"{d.day}–{w_end.day} {['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'][month-1]}",
            "trained": trained, "planned": planned_w,
        })
        d = w_end + datetime.timedelta(days=1)
        wk += 1

    # ---------- Program-wise coverage ----------
    prog_map = {}
    type_map = {}
    for r in rows:
        p = r.training_program or "Other"
        if p not in prog_map:
            prog_map[p] = {"planned": 0, "conducted": 0}
        prog_map[p]["planned"] += 1
        if _st(r) == "completed":
            prog_map[p]["conducted"] += 1

        tt = (r.training_type or "").strip() or "Unspecified"
        if tt not in type_map:
            type_map[tt] = {"planned": 0, "conducted": 0}
        type_map[tt]["planned"] += 1
        if _st(r) == "completed":
            type_map[tt]["conducted"] += 1

    prog_coverage = sorted(
        [{"program": p, "planned": v["planned"], "conducted": v["conducted"],
          "pct": round(v["conducted"]/v["planned"]*100) if v["planned"] else 0}
         for p, v in prog_map.items()],
        key=lambda x: -x["planned"]
    )[:8]

    type_coverage = sorted(
        [{"type": t, "planned": v["planned"], "conducted": v["conducted"],
          "pct": round(v["conducted"]/v["planned"]*100) if v["planned"] else 0}
         for t, v in type_map.items()],
        key=lambda x: -x["planned"]
    )

    # ---------- Category-wise coverage (client's programme classification) ----------
    # Built from all rows (program_coverage is truncated to the top 8, which
    # would make the category totals incomplete).
    cat_map = {}
    title_rows = _get_training_title_rows()
    for r in rows:
        category, display = _program_category(r.training_program, title_rows)
        cat = cat_map.setdefault(category, {"planned": 0, "conducted": 0, "programs": {}})
        cat["planned"] += 1
        is_completed = _st(r) == "completed"
        if is_completed:
            cat["conducted"] += 1

        prog = cat["programs"].setdefault(display, {"planned": 0, "conducted": 0})
        prog["planned"] += 1
        if is_completed:
            prog["conducted"] += 1

    category_coverage = []
    ordered_categories = list(TRAINING_CATEGORY_PROGRAMS)
    if OTHER_TRAINING_CATEGORY in cat_map:
        ordered_categories.append(OTHER_TRAINING_CATEGORY)
    for category in ordered_categories:
        v = cat_map.get(category)
        if not v:
            continue
        programs = sorted(
            [{"program": p, "planned": pv["planned"], "conducted": pv["conducted"],
              "pct": round(pv["conducted"]/pv["planned"]*100) if pv["planned"] else 0}
             for p, pv in v["programs"].items()],
            key=lambda x: (-x["planned"], x["program"])
        )
        category_coverage.append({
            "category": category,
            "planned": v["planned"],
            "conducted": v["conducted"],
            "pct": round(v["conducted"]/v["planned"]*100) if v["planned"] else 0,
            "programs": programs,
        })

    # ---------- Zone-wise table ----------
    # Normalize zone names (case-insensitive) to avoid duplicate rows (e.g. ZONE-3 vs Zone-3)
    # Always normalize to standard uppercase "ZONE-X" format for consistency
    zone_canonical = {}  # lower_key -> display_name
    for r in rows:
        geos = geo_map.get(r.name, [])
        if geos:
            for g in geos:
                zn = (g.get("zone") or "").strip()
                if zn:
                    key = zn.lower()
                    if key not in zone_canonical:
                        zone_canonical[key] = zn.upper() if zn.lower().startswith("zone") else zn
        elif r.zone:
            zn = r.zone.strip()
            key = zn.lower()
            if key not in zone_canonical:
                zone_canonical[key] = zn.upper() if zn.lower().startswith("zone") else zn

    zone_table = []
    for zkey in sorted(zone_canonical):
        z = zone_canonical[zkey]
        z_rows = []
        for r in rows:
            geos = geo_map.get(r.name, [])
            if geos:
                if any((g.get("zone") or "").strip().lower() == zkey for g in geos): z_rows.append(r)
            elif (r.zone or "").strip().lower() == zkey:
                z_rows.append(r)
        zp = len(z_rows)
        zc = sum(1 for r in z_rows if _st(r) == "completed")
        zi = sum(1 for r in z_rows if _st(r) == "inprogress")
        zpend = sum(1 for r in z_rows if _st(r) in ("pending", "upcoming"))
        zone_table.append({
            "zone": z,
            "planned": zp, "planned_pct": round(zp/total*100) if total else 0,
            "conducted": zc, "conducted_pct": round(zc/zp*100) if zp else 0,
            "pending": zpend, "pending_pct": round(zpend/zp*100) if zp else 0,
            "completion_pct": round(zc/zp*100) if zp else 0,
        })
    # Add Pan India total row
    zone_table.append({
        "zone": "PAN India",
        "planned": total, "planned_pct": 100,
        "conducted": comp, "conducted_pct": comp_rate,
        "pending": pend, "pending_pct": round(pend/total*100) if total else 0,
        "completion_pct": comp_rate,
    })

    # ---------- Upcoming trainings ----------
    upcoming_list = []
    overdue_count = 0
    for r in rows:
        st = _st(r)
        if st == "pending":
            overdue_count += 1
        # Only show genuinely upcoming trainings (or if month is ongoing, trainings strictly whose end date >= today)
        if st == "upcoming":
            # Prefer geo_map zone for multi-geo trainings
            geos = geo_map.get(r.name, [])
            zones_str = ", ".join(sorted({(g.get("zone") or "").strip().upper() if (g.get("zone") or "").strip().lower().startswith("zone") else (g.get("zone") or "").strip() for g in geos if g.get("zone")})) if geos else (r.zone.upper() if (r.zone or "").lower().startswith("zone") else (r.zone or "—"))
            upcoming_list.append({
                "name": r.name,
                "program": r.training_program or "—",
                "from_date": str(r.from_date or "")[:10],
                "to_date": str(r.to_date or r.from_date or "")[:10],
                "zone": zones_str or "—",
                "trainer": r.trainer or "—",
                "status": st,
            })
    upcoming_list = sorted(upcoming_list, key=lambda x: x["from_date"])[:10]

    # ---------- Insights & Alerts ----------
    insights = []

    # Pending alert: zone with most pending
    if zone_table:
        max_pend = max((z for z in zone_table if z["zone"] != "PAN India"), key=lambda z: z["pending"], default=None)
        if max_pend and max_pend["pending"] > 0:
            insights.append({
                "type": "warning",
                "title": "Pending Trainings",
                "desc": f"{max_pend['zone']} — {max_pend['pending']} trainings pending (highest among zones)",
                "color": "orange",
            })

    # Low completion: zone below average
    avg_comp = comp_rate
    low_zones = [z for z in zone_table if z["zone"] != "PAN India" and z["completion_pct"] < avg_comp and z["planned"] >= 3]
    if low_zones:
        lz = min(low_zones, key=lambda z: z["completion_pct"])
        insights.append({
            "type": "alert",
            "title": "Low Completion Rate",
            "desc": f"{lz['zone']} — {lz['completion_pct']}% completion rate (vs. {avg_comp}% overall)",
            "color": "red",
        })

    # Best performer
    good_zones = [z for z in zone_table if z["zone"] != "PAN India" and z["planned"] >= 3]
    if good_zones:
        best = max(good_zones, key=lambda z: z["completion_pct"])
        insights.append({
            "type": "success",
            "title": "Highest Performance",
            "desc": f"{best['zone']} — {best['completion_pct']}% completion rate (highest among zones)",
            "color": "green",
        })

    # Upcoming in next 7 days
    next7 = str(today + datetime.timedelta(days=7))[:10]
    soon = [r for r in rows if today_str <= str(r.from_date or "")[:10] <= next7]
    if soon:
        insights.append({
            "type": "info",
            "title": "Trainings This Week",
            "desc": f"{len(soon)} training(s) scheduled in next 7 days",
            "color": "blue",
        })

    # Overdue alert: pending trainings whose end date has passed
    if overdue_count > 0:
        insights.append({
            "type": "warning",
            "title": "Overdue / Past-Due",
            "desc": f"{overdue_count} training(s) past their end date with no completion recorded",
            "color": "red",
        })

    # Trainer options for filter
    trainer_opts = sorted({r.trainer for r in all_rows if r.trainer})
    program_opts = sorted({r.training_program for r in all_rows if r.training_program})

    # Status distribution for donut/bar widget
    rescheduled = sum(1 for r in rows if _st(r) == "rescheduled")
    cancelled_c = sum(1 for r in rows if _st(r) == "cancelled")
    postponed   = sum(1 for r in rows if _st(r) == "postponed")
    status_dist = {
        "completed": comp, "inprogress": inp, "upcoming": upc,
        "pending": pend, "overdue": overdue_count,
        "rescheduled": rescheduled, "cancelled": cancelled_c, "postponed": postponed,
    }

    return {
        "kpis": kpis,
        "coverage": coverage,
        "monthly_trend": trend,
        "program_coverage": prog_coverage,
        "type_coverage": type_coverage,
        "category_coverage": category_coverage,
        "zone_table": zone_table,
        "upcoming_trainings": upcoming_list,
        "insights": insights,
        "status_dist": status_dist,
        "meta": {
            "month": month, "year": year,
            "month_label": ["January","February","March","April","May","June","July","August","September","October","November","December"][month-1],
            "today": today_str,
            "trainer_opts": trainer_opts,
            "program_opts": program_opts,
        }
    }


# ─────────────────────────────────────────────────────────────
# Trainers Directory
# ─────────────────────────────────────────────────────────────

@frappe.whitelist()
def get_trainers_list(search=None, department=None, branch=None, sort=None, page=1, page_size=12):
    """
    Returns paginated list of employees who have conducted at least one training
    (appear as trainer in Training doctype), enriched with Employee master fields.

    Filters: search (name), department, branch.
    Sort: name (default), total (most trainings), completed (most completed).
    """
    page      = int(page or 1)
    page_size = int(page_size or 12)

    manager_team_ids = None
    if _is_manager() and not _is_admin():
        manager_team_ids = _my_manager_team_ids()
        if not manager_team_ids:
            return {"trainers": [], "total": 0, "page": page, "page_size": page_size}

    # All distinct trainer values from Training doctype. The field stores
    # employee_name (portal + desk), but older rows may hold the Employee ID,
    # so resolve both to Employee records.
    trainer_rows = frappe.db.get_all(
        "Training",
        fields=["trainer"],
        filters={"docstatus": ["<", 2]},
        group_by="trainer",
    )
    trainer_values = list({r.trainer for r in trainer_rows if r.trainer})

    if not trainer_values:
        return {"trainers": [], "total": 0, "page": page, "page_size": page_size}

    resolved_filters = {"status": "Active"}
    if manager_team_ids is not None:
        resolved_filters = [
            ["status", "=", "Active"],
            ["name", "in", manager_team_ids],
        ]
    resolved = frappe.db.get_all(
        "Employee",
        filters=resolved_filters,
        or_filters=[
            ["name", "in", trainer_values],
            ["employee_name", "in", trainer_values],
        ],
        fields=["name", "employee_name"],
        limit_page_length=0,
    )
    trainer_ids = [e.name for e in resolved]
    key_by_id = {e.name: (e.employee_name or e.name) for e in resolved}
    if not trainer_ids:
        return {"trainers": [], "total": 0, "page": page, "page_size": page_size}

    # Fetch matching Employee records (all rows: sorting by stats happens
    # after counts, then the requested page is sliced).
    filters = [["name", "in", trainer_ids], ["status", "=", "Active"]]
    if department:
        filters.append(["department", "=", department])
    if branch:
        filters.append(["branch", "=", branch])

    or_filters = None
    if search:
        or_filters = [
            ["employee_name", "like", f"%{search}%"],
            ["name", "like", f"%{search}%"],
        ]

    fields = [
        "name", "employee_name", "designation", "department",
        "company_email", "cell_number", "image",
        "date_of_joining", "branch",
    ]
    employees = frappe.db.get_all(
        "Employee",
        filters=filters,
        or_filters=or_filters,
        fields=fields,
        order_by="employee_name asc",
        limit_page_length=0,
    )
    total = len(employees)
    if not employees:
        return {"trainers": [], "total": 0, "page": page, "page_size": page_size}

    # Bulk training counts (one query per metric instead of N per trainer).
    all_keys = set()
    for emp in employees:
        all_keys.add(emp["name"])
        all_keys.add(key_by_id[emp["name"]])
    keys = tuple(sorted(all_keys))

    def _count_map(extra_where="", params=None):
        query_params = {"keys": keys, **(params or {})}
        rows = frappe.db.sql(
            f"SELECT trainer, COUNT(*) AS c FROM `tabTraining` "
            f"WHERE docstatus < 2 AND trainer IN %(keys)s {extra_where} "
            f"GROUP BY trainer",
            query_params,
            as_dict=True,
        )
        return {r.trainer: r.c for r in rows}

    total_map = _count_map()
    completed_map = _count_map(
        "AND training_delivered = 1 AND attendance_marked = 1 "
        "AND pre_assessment_taken = 1 AND post_assessment_taken = 1 "
        "AND feedback_taken = 1"
    )
    upcoming_map = _count_map(
        "AND from_date >= %(today)s", {"today": str(frappe.utils.getdate())}
    )

    result = []
    for emp in employees:
        emp_id = emp["name"]
        emp_keys = (emp_id, key_by_id[emp_id])
        result.append({
            "employee_id":   emp_id,
            "name":          emp["employee_name"] or emp_id,
            "designation":   emp["designation"] or "",
            "department":    emp["department"] or "",
            "email":         emp["company_email"] or "",
            "phone":         emp["cell_number"] or "",
            "image":         emp["image"] or "",
            "branch":        emp["branch"] or "",
            "total":         sum(total_map.get(k, 0) for k in emp_keys),
            "completed":     sum(completed_map.get(k, 0) for k in emp_keys),
            "upcoming":      sum(upcoming_map.get(k, 0) for k in emp_keys),
        })

    sort_key = (sort or "name").strip().lower()
    if sort_key in ("total", "most_trainings"):
        result.sort(key=lambda r: (-r["total"], r["name"]))
    elif sort_key in ("completed", "most_completed"):
        result.sort(key=lambda r: (-r["completed"], r["name"]))
    else:
        result.sort(key=lambda r: (r["name"] or "").lower())

    start = (page - 1) * page_size
    return {
        "trainers": result[start:start + page_size],
        "total":    total,
        "page":     page,
        "page_size": page_size,
    }


@frappe.whitelist()
def get_trainer_profile(employee_id):
    """
    Returns full trainer profile: employee info + upcoming & recent trainings.
    """
    emp = frappe.db.get_value(
        "Employee", employee_id,
        [
            "name", "employee_name", "employee_number", "designation",
            "department", "sub_department", "custom_division",
            "custom_zone", "custom_region", "custom_district", "custom_cluter",
            "branch", "sahayog_branch", "sol_id",
            "company_email", "personal_email", "cell_number", "image",
            "company", "employment_type", "grade", "date_of_joining",
            "reports_to", "gender", "date_of_birth", "status", "blood_group",
            "custom_uhid_number",
        ],
        as_dict=True,
    )
    if not emp:
        frappe.throw(f"Employee {employee_id} not found.")

    # L&D Managers may only open profiles of their reportees.
    if _is_manager() and not _is_admin():
        if employee_id not in set(_my_manager_team_ids()):
            frappe.throw(_("You can only view trainers who report to you."), frappe.PermissionError)

    # Branch code: prefer the Employee's sol_id, then sahayog_branch, then
    # the Branch master's own sol_id.
    branch_code = emp.get("sol_id") or emp.get("sahayog_branch") or ""
    if not branch_code and emp.get("branch"):
        branch_code = frappe.db.get_value("Branch", emp["branch"], "sol_id") or ""

    # Reporting manager name (field stores Employee ID).
    reports_to_name = ""
    if emp.get("reports_to"):
        reports_to_name = frappe.db.get_value(
            "Employee", emp["reports_to"], "employee_name"
        ) or emp["reports_to"]

    # Training.trainer stores employee_name (portal + desk); older rows may
    # hold the Employee ID. Match either so profile stats are complete.
    trainer_keys = list({k for k in (employee_id, emp["employee_name"]) if k})

    today_str = str(frappe.utils.getdate())
    MONTHS_SHORT = ["Jan","Feb","Mar","Apr","May","Jun","Jul","Aug","Sep","Oct","Nov","Dec"]

    def fmt_session(t):
        d = str(t.from_date or "")[:10]
        p = d.split("-")
        return {
            "name":          t.name,
            "program":       t.training_program or "Training",
            "from_date":     d,
            "to_date":       str(t.to_date or d)[:10],
            "day":           p[2].lstrip("0") if len(p) == 3 else "",
            "month":         MONTHS_SHORT[int(p[1]) - 1] if len(p) == 3 else "",
            "training_type": t.training_type or "",
            "location":      t.training_location or "",
            "zone":          t.zone or t.training_location or "",
            "status":        get_training_status(t),
            "participants":  frappe.db.count("Training Participant", {"parent": t.name}),
        }

    # Upcoming sessions (next 60 days)
    upcoming_raw = frappe.db.get_all(
        "Training",
        filters={
            "trainer": ["in", trainer_keys],
            "from_date": [">=", today_str],
            "docstatus": ["<", 2],
        },
        fields=["name", "training_program", "from_date", "to_date",
                "training_type", "training_location",
                "status_override", "scheduled_dates",
                *COMPLETION_FIELDS],
        order_by="from_date asc",
        limit=5,
    )

    # Recent completed sessions (last 90 days)
    ninety_ago = str(frappe.utils.add_days(frappe.utils.getdate(), -90))
    recent_raw = frappe.db.get_all(
        "Training",
        filters={
            "trainer": ["in", trainer_keys],
            "from_date": ["between", [ninety_ago, today_str]],
            "docstatus": ["<", 2],
        },
        fields=["name", "training_program", "from_date", "to_date",
                "training_type", "training_location",
                "status_override", "scheduled_dates",
                *COMPLETION_FIELDS],
        order_by="from_date desc",
        limit=5,
    )

    total   = frappe.db.count("Training", {"trainer": ["in", trainer_keys], "docstatus": ["<", 2]})
    completed = frappe.db.count("Training", {
        "trainer": ["in", trainer_keys], "docstatus": ["<", 2],
        "training_delivered": 1, "attendance_marked": 1,
        "pre_assessment_taken": 1, "post_assessment_taken": 1, "feedback_taken": 1,
    })
    upcoming_count = frappe.db.count("Training", {
        "trainer": ["in", trainer_keys], "docstatus": ["<", 2],
        "from_date": [">=", today_str],
    })

    return {
        "employee_id":  emp["name"],
        "employee_number": emp.get("employee_number") or emp["name"],
        "name":         emp["employee_name"] or emp["name"],
        "designation":  emp["designation"] or "",
        "department":   emp["department"] or "",
        "sub_department": emp.get("sub_department") or "",
        "division":     emp.get("custom_division") or "",
        "zone":         emp.get("custom_zone") or "",
        "region":       emp.get("custom_region") or "",
        "district":     emp.get("custom_district") or "",
        "cluster":      emp.get("custom_cluter") or "",
        "branch":       emp["branch"] or "",
        "branch_code":  branch_code,
        "email":        emp["company_email"] or "",
        "personal_email": emp.get("personal_email") or "",
        "phone":        emp["cell_number"] or "",
        "image":        emp["image"] or "",
        "company":      emp.get("company") or "",
        "employment_type": emp.get("employment_type") or "",
        "grade":        emp.get("grade") or "",
        "date_of_joining": str(emp.get("date_of_joining") or ""),
        "reports_to":   emp.get("reports_to") or "",
        "reports_to_name": reports_to_name,
        "gender":       emp.get("gender") or "",
        "date_of_birth": str(emp.get("date_of_birth") or ""),
        "status":       emp.get("status") or "",
        "blood_group":  emp.get("blood_group") or "",
        "uhid":         emp.get("custom_uhid_number") or "",
        "total":        total,
        "completed":    completed,
        "upcoming_count": upcoming_count,
        "upcoming":     [fmt_session(t) for t in upcoming_raw],
        "recent":       [fmt_session(t) for t in recent_raw],
    }


@frappe.whitelist()
def get_trainer_dashboard_data(trainer=None, months=6, year=None, month=None):
    """
    Consolidated dashboard payload for a single trainer:
    bio + KPIs + monthly trend + program coverage + status counts +
    geography + upcoming/recent sessions + insights.

    If year + month are provided, KPIs and tables are filtered to that month only.
    trend always shows last `months` months for context.
    """
    months = int(months or 6)
    if months < 1 or months > 12:
        months = 6

    # Month filter
    filter_year  = int(year)  if year  else None
    filter_month = int(month) if month else None

    if not trainer:
        if _is_admin() or _is_manager():
            frappe.throw(_("trainer is required"))
        trainer = _my_trainer_name() or frappe.session.user

    emp = frappe.db.get_value("Employee", trainer, ["name", "employee_name"], as_dict=True)
    if not emp:
        emp = frappe.db.get_value("Employee", {"employee_name": trainer}, ["name", "employee_name"], as_dict=True)
    if not emp:
        frappe.throw(_("Trainer not found."))

    trainer_keys = list({k for k in (emp["name"], emp["employee_name"]) if k})

    # Permission: admin any; manager own reportees; otherwise only self.
    if not _is_admin():
        if _is_manager():
            if not _manager_trainer_allowed(trainer_keys):
                frappe.throw(_("You can only view trainer dashboards for your team."), frappe.PermissionError)
        else:
            self_emp = frappe.db.get_value("Employee", {"user_id": frappe.session.user}, ["name", "employee_name"], as_dict=True)
            self_keys = set()
            if self_emp:
                self_keys = {k for k in (self_emp["name"], self_emp["employee_name"]) if k}
            if not (set(trainer_keys) & self_keys):
                frappe.throw(_("You can only view your own trainer dashboard."), frappe.PermissionError)

    # Bio (mirrors get_trainer_profile).
    bio = frappe.db.get_value(
        "Employee", emp["name"],
        [
            "name", "employee_name", "employee_number", "designation",
            "department", "sub_department", "custom_division",
            "custom_zone", "custom_region", "custom_district", "custom_cluter",
            "branch", "sahayog_branch", "sol_id",
            "company_email", "personal_email", "cell_number", "image",
            "company", "employment_type", "grade", "date_of_joining",
            "reports_to", "gender", "date_of_birth", "status", "blood_group",
            "custom_uhid_number",
        ],
        as_dict=True,
    ) or {}

    branch_code = bio.get("sol_id") or bio.get("sahayog_branch") or ""
    if not branch_code and bio.get("branch"):
        branch_code = frappe.db.get_value("Branch", bio["branch"], "sol_id") or ""

    reports_to_name = ""
    if bio.get("reports_to"):
        reports_to_name = frappe.db.get_value("Employee", bio["reports_to"], "employee_name") or bio["reports_to"]

    today = frappe.utils.getdate()
    today_str = str(today)

    fields = ["name", "training_program", "from_date", "to_date", "start_time", "end_time",
              "training_type", "training_location", "zone", "region", "district", "branch",
              "number_of_participants", "number_of_participants_attended", "program_duration_hours", *COMPLETION_FIELDS,
              "budget_amount", "actual_expense", "status_override", "scheduled_dates"]

    rows = frappe.db.get_all(
        "Training",
        filters={"trainer": ["in", trainer_keys], "docstatus": ["<", 2]},
        fields=fields,
        order_by="from_date desc",
        limit_page_length=5000,
    )

    # Filter rows to selected month if year+month given
    if filter_year and filter_month:
        month_prefix = f"{filter_year}-{str(filter_month).zfill(2)}"
        rows = [r for r in rows if str(r.from_date or "").startswith(month_prefix)]

    def is_completed(r):
        return all(r.get(f) for f in COMPLETION_FIELDS)

    total = len(rows)
    completed = sum(1 for r in rows if is_completed(r))
    cancelled = sum(1 for r in rows if (r.status_override or "").lower() == "cancelled")
    postponed = sum(1 for r in rows if (r.status_override or "").lower() == "postponed")
    rescheduled = sum(1 for r in rows if (r.status_override or "").lower() == "rescheduled")
    in_progress = sum(1 for r in rows if 0 < sum(1 for f in COMPLETION_FIELDS if r.get(f)) < 5)
    upcoming_count = sum(1 for r in rows if str(r.from_date or "")[:10] >= today_str)
    pending_count = sum(1 for r in rows
                        if str(r.from_date or "")[:10] < today_str
                        and not is_completed(r)
                        and (r.status_override or "").lower() not in ("cancelled", "postponed", "rescheduled"))
    participants_total = sum((r.number_of_participants or 0) for r in rows)
    hours_total = round(sum(float(r.program_duration_hours or 0) for r in rows if is_completed(r)), 1)
    distinct_programs = len({(r.training_program or "Training") for r in rows})
    feedback_taken_count = sum(1 for r in rows if r.get("feedback_taken"))

    MONTHS_SHORT = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
    trend = []
    for i in range(months - 1, -1, -1):
        mdate = frappe.utils.add_months(today, -i)
        y, m = mdate.year, mdate.month
        key = f"{y}-{m:02d}"
        planned = sum(1 for r in rows if str(r.from_date or "")[:7] == key)
        conducted = sum(1 for r in rows if str(r.from_date or "")[:7] == key and is_completed(r))
        trend.append({"month": MONTHS_SHORT[m - 1], "year": y, "planned": planned, "conducted": conducted})

    prog_agg = {}
    for r in rows:
        p = r.training_program or "Training"
        a = prog_agg.setdefault(p, {"program": p, "planned": 0, "conducted": 0})
        a["planned"] += 1
        if is_completed(r):
            a["conducted"] += 1
    program_coverage = sorted(prog_agg.values(), key=lambda x: -(x["conducted"] or x["planned"]))

    status_counts = {
        "completed": completed, "inprogress": in_progress, "upcoming": upcoming_count,
        "pending": pending_count, "cancelled": cancelled, "postponed": postponed,
        "rescheduled": rescheduled,
    }

    geo_agg = {}
    for r in rows:
        z = r.zone or "—"
        g = geo_agg.setdefault(z, {"zone": z, "count": 0})
        g["count"] += 1
    geography = sorted(geo_agg.values(), key=lambda x: -x["count"])[:8]

    def fmt_session(t):
        d = str(t.from_date or "")[:10]
        p = d.split("-")
        return {
            "name": t.name,
            "program": t.training_program or "Training",
            "from_date": d,
            "to_date": str(t.to_date or d)[:10],
            "day": p[2].lstrip("0") if len(p) == 3 else "",
            "month": MONTHS_SHORT[int(p[1]) - 1] if len(p) == 3 else "",
            "training_type": t.training_type or "",
            "zone": t.zone or t.training_location or "—",
            "location": t.training_location or "",
            "status": get_training_status(t),
            "participants": frappe.db.count("Training Participant", {"parent": t.name}),
        }

    upcoming_raw = sorted([r for r in rows if str(r.from_date or "")[:10] >= today_str], key=lambda r: r.from_date or "")[:5]
    recent_raw = sorted([r for r in rows if str(r.from_date or "")[:10] < today_str], key=lambda r: r.from_date or "", reverse=True)[:5]

    # Zone-wise coverage: planned / conducted / participants per zone.
    zone_cov = {}
    for r in rows:
        z = r.zone or "—"
        g = zone_cov.setdefault(z, {"zone": z, "planned": 0, "conducted": 0, "participants": 0})
        g["planned"] += 1
        if is_completed(r):
            g["conducted"] += 1
        g["participants"] += (r.number_of_participants or 0)
    zone_coverage = sorted(zone_cov.values(), key=lambda x: -x["planned"])

    # Training history: last 10 trainings (any status).
    history_raw = sorted(rows, key=lambda r: str(r.from_date or ""), reverse=True)[:10]

    # Attendance aggregation across this trainer's trainings.
    training_names = [r.name for r in rows]
    att_total = 0
    att_present = 0
    att_absent = 0
    if training_names:
        parts = frappe.db.get_all(
            "Training Participant",
            filters={"parent": ["in", training_names]},
            fields=["attendance_status"],
            limit_page_length=0,
        )
        for p in parts:
            att_total += 1
            st = (p.attendance_status or "").strip().lower()
            if st == "present":
                att_present += 1
            elif st == "absent":
                att_absent += 1
        # Also account for employee trainings where individual rows are not marked
        parts_with_att = {p.parent for p in frappe.db.get_all(
            "Training Participant",
            filters={"parent": ["in", training_names], "attendance_status": ["in", ["Present", "Absent"]]},
            fields=["parent"],
            limit_page_length=0,
        )}
        for r in rows:
            if r.name not in parts_with_att and getattr(r, "number_of_participants_attended", 0):
                n_att = int(r.number_of_participants_attended or 0)
                n_exp = int(r.number_of_participants or 0)
                if n_att > 0:
                    att_present += n_att
                    att_total += max(n_att, n_exp)
                    if n_exp > n_att:
                        att_absent += (n_exp - n_att)
    att_rate = round((att_present / att_total * 100), 2) if att_total else 0.0

    insights = []
    overdue = [r for r in rows if str(r.to_date or r.from_date or "")[:10] < today_str
               and 0 < sum(1 for f in COMPLETION_FIELDS if r.get(f)) < 5]
    if overdue:
        insights.append({"color": "orange", "title": f"{len(overdue)} in-progress training(s) overdue",
                         "desc": "Completion checks pending past end date."})
    pending_budget = [r for r in rows if is_completed(r) and (not r.get("budget_amount") or not r.get("actual_expense"))]
    if pending_budget:
        insights.append({"color": "red", "title": f"{len(pending_budget)} completed training(s) missing budget",
                         "desc": "Fill budget & expense to close."})
    if not insights:
        insights.append({"color": "green", "title": "All clear", "desc": "No alerts for this trainer."})

    completion_rate = round((completed / total * 100) if total else 0, 1)

    return {
        "employee_id": bio.get("name") or emp["name"],
        "employee_number": bio.get("employee_number") or bio.get("name"),
        "name": bio.get("employee_name") or bio.get("name"),
        "designation": bio.get("designation") or "",
        "department": bio.get("department") or "",
        "sub_department": bio.get("sub_department") or "",
        "division": bio.get("custom_division") or "",
        "zone": bio.get("custom_zone") or "",
        "region": bio.get("custom_region") or "",
        "district": bio.get("custom_district") or "",
        "cluster": bio.get("custom_cluter") or "",
        "branch": bio.get("branch") or "",
        "branch_code": branch_code,
        "email": bio.get("company_email") or "",
        "personal_email": bio.get("personal_email") or "",
        "phone": bio.get("cell_number") or "",
        "image": bio.get("image") or "",
        "company": bio.get("company") or "",
        "employment_type": bio.get("employment_type") or "",
        "grade": bio.get("grade") or "",
        "date_of_joining": str(bio.get("date_of_joining") or ""),
        "reports_to": bio.get("reports_to") or "",
        "reports_to_name": reports_to_name,
        "gender": bio.get("gender") or "",
        "date_of_birth": str(bio.get("date_of_birth") or ""),
        "status": bio.get("status") or "",
        "blood_group": bio.get("blood_group") or "",
        "uhid": bio.get("custom_uhid_number") or "",
        "months": months,
        "kpis": {
            "total": total,
            "completed": completed,
            "upcoming": upcoming_count,
            "in_progress": in_progress,
            "pending": pending_count,
            "cancelled": cancelled,
            "postponed": postponed,
            "rescheduled": rescheduled,
            "participants": participants_total,
            "hours": hours_total,
            "distinct_programs": distinct_programs,
            "completion_rate": completion_rate,
        },
        "trend": trend,
        "program_coverage": program_coverage,
        "status_counts": status_counts,
        "geography": geography,
        "upcoming": [fmt_session(t) for t in upcoming_raw],
        "recent": [fmt_session(t) for t in recent_raw],
        "zone_coverage": zone_coverage,
        "training_history": [fmt_session(t) for t in history_raw],
        "attendance": {
            "total": att_total,
            "present": att_present,
            "absent": att_absent,
            "rate": att_rate,
        },
        "feedback_taken": feedback_taken_count,
        "insights": insights,
    }


@frappe.whitelist()
def get_trainer_departments():
    """All departments that have at least one trainer."""
    trainer_rows = frappe.db.get_all("Training", fields=["trainer"],
                                      filters={"docstatus": ["<", 2]}, group_by="trainer")
    values = [r.trainer for r in trainer_rows if r.trainer]
    if not values:
        return []
    emp_filters = {"status": "Active"}
    if _is_manager() and not _is_admin():
        manager_team_ids = _my_manager_team_ids()
        if not manager_team_ids:
            return []
        emp_filters = [["status", "=", "Active"], ["name", "in", manager_team_ids]]
    # trainer stores employee_name; match Employee ID too for older rows.
    depts = frappe.db.get_all("Employee",
                               filters=emp_filters,
                               or_filters=[["name", "in", values], ["employee_name", "in", values]],
                               fields=["department"], group_by="department")
    return sorted([d.department for d in depts if d.department])


@frappe.whitelist()
def get_trainer_branches():
    """All Employee branches that have at least one trainer."""
    trainer_rows = frappe.db.get_all("Training", fields=["trainer"],
                                      filters={"docstatus": ["<", 2]}, group_by="trainer")
    values = [r.trainer for r in trainer_rows if r.trainer]
    if not values:
        return []
    emp_filters = {"status": "Active"}
    if _is_manager() and not _is_admin():
        manager_team_ids = _my_manager_team_ids()
        if not manager_team_ids:
            return []
        emp_filters = [["status", "=", "Active"], ["name", "in", manager_team_ids]]
    rows = frappe.db.get_all("Employee",
                              filters=emp_filters,
                              or_filters=[["name", "in", values], ["employee_name", "in", values]],
                              fields=["branch"], group_by="branch")
    return sorted([r.branch for r in rows if r.branch])
