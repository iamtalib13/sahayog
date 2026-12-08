import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields


SUMMARY_FIELDS = (
    "from_city",
    "to_city",
    "departure_date",
    "return_date",
    "mode_of_travel",
    "estimated_travel_cost",
)

HIDDEN_ITINERARY_FIELDS = (
    "meal_preference",
    "travel_advance_required",
    "advance_amount",
)


def _set_property(doctype, fieldname, property_name, value, property_type):
    frappe.make_property_setter(
        {
            "doctype": doctype,
            "fieldname": fieldname,
            "property": property_name,
            "value": value,
            "property_type": property_type,
        }
    )


def execute():
    # 1. Unhide the built-in Travel Itinerary section & child table on Travel Request.
    _set_property("Travel Request", "travel_itinerary", "hidden", "0", "Check")
    _set_property("Travel Request", "itinerary", "hidden", "0", "Check")

    # 2. Convert parent route/cost custom fields into auto-synced summary fields
    #    so existing records, List View, Calendar and Notifications keep working.
    for fieldname in SUMMARY_FIELDS:
        cf_name = frappe.db.exists(
            "Custom Field", {"dt": "Travel Request", "fieldname": fieldname}
        )
        if cf_name:
            frappe.db.set_value(
                "Custom Field",
                cf_name,
                {
                    "reqd": 0,
                    "read_only": 1,
                },
            )

    section_cf = frappe.db.exists(
        "Custom Field",
        {"dt": "Travel Request", "fieldname": "travel_details_section"},
    )
    if section_cf:
        frappe.db.set_value(
            "Custom Field",
            section_cf,
            {
                "label": "Trip Summary (Auto-filled from Itinerary)",
                "collapsible": 1,
            },
        )

    # 3. Add per-leg Estimated Cost on Travel Itinerary.
    create_custom_fields(
        {
            "Travel Itinerary": [
                {
                    "fieldname": "estimated_cost",
                    "fieldtype": "Currency",
                    "label": "Estimated Cost",
                    "in_list_view": 1,
                    "columns": 1,
                    "insert_after": "mode_of_travel",
                }
            ]
        },
        update=True,
    )

    # 4. Align Travel Itinerary fields with Sahayog's travel policy and keep
    #    built-in lodging + other_details fields enabled.
    _set_property(
        "Travel Itinerary",
        "mode_of_travel",
        "options",
        "Train\nBus\nOwn Car\nCab\nAir\nBike",
        "Text",
    )
    _set_property("Travel Itinerary", "mode_of_travel", "reqd", "1", "Check")
    _set_property("Travel Itinerary", "mode_of_travel", "in_list_view", "1", "Check")
    _set_property("Travel Itinerary", "mode_of_travel", "columns", "1", "Int")

    _set_property("Travel Itinerary", "travel_from", "reqd", "1", "Check")
    _set_property("Travel Itinerary", "travel_from", "in_list_view", "1", "Check")
    _set_property("Travel Itinerary", "travel_from", "columns", "2", "Int")

    _set_property("Travel Itinerary", "travel_to", "reqd", "1", "Check")
    _set_property("Travel Itinerary", "travel_to", "in_list_view", "1", "Check")
    _set_property("Travel Itinerary", "travel_to", "columns", "2", "Int")

    _set_property("Travel Itinerary", "departure_date", "reqd", "1", "Check")
    _set_property("Travel Itinerary", "departure_date", "in_list_view", "1", "Check")
    _set_property("Travel Itinerary", "departure_date", "columns", "2", "Int")

    _set_property("Travel Itinerary", "arrival_date", "in_list_view", "1", "Check")
    _set_property("Travel Itinerary", "arrival_date", "columns", "2", "Int")

    for fieldname in HIDDEN_ITINERARY_FIELDS:
        _set_property("Travel Itinerary", fieldname, "hidden", "1", "Check")

    frappe.clear_cache(doctype="Travel Request")
    frappe.clear_cache(doctype="Travel Itinerary")
