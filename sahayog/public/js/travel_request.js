function syncSummaryFromItinerary(frm) {
    const legs = frm.doc.itinerary || [];
    if (!legs.length) return;

    const first = legs[0];
    const last = legs[legs.length - 1];
    const depDates = legs.map((r) => (r.departure_date || "").slice(0, 10)).filter(Boolean);
    const endDates = legs
        .map((r) => (r.arrival_date || r.departure_date || "").slice(0, 10))
        .filter(Boolean);
    const modes = legs.map((r) => r.mode_of_travel).filter(Boolean);
    const totalCost = legs.reduce((sum, r) => sum + flt(r.estimated_cost), 0);

    if (first.travel_from) frm.set_value("from_city", first.travel_from);
    if (last.travel_to) frm.set_value("to_city", last.travel_to);
    if (depDates.length) frm.set_value("departure_date", depDates.sort()[0]);
    if (endDates.length) frm.set_value("return_date", endDates.sort().slice(-1)[0]);
    if (modes.length) {
        frm.set_value("mode_of_travel", modes.includes("Air") ? "Air" : modes[0]);
    }
    frm.set_value("estimated_travel_cost", totalCost);
}

frappe.ui.form.on("Travel Request", {
    setup(frm) {
        frm.set_query("reporting_manager", () => {
            return {
                filters: {
                    status: "Active",
                    name: ["!=", frm.doc.employee || ""],
                },
            };
        });
    },

    onload(frm) {
        if (frm.is_new() && !frm.doc.employee) {
            frappe.db
                .get_value("Employee", { user_id: frappe.session.user }, "name")
                .then((r) => {
                    // frappe.db.get_value returns { name: "..." }, not the raw value.
                    const employee = r.message && r.message.name;
                    if (employee) {
                        frm.set_value("employee", employee);
                    }
                });
        }
    },

    employee(frm) {
        if (!frm.doc.employee || frm.doc.reporting_manager) {
            return;
        }
        frappe.db.get_value("Employee", frm.doc.employee, "reports_to").then((r) => {
            const manager = r.message && r.message.reports_to;
            if (manager) {
                frm.set_value("reporting_manager", manager);
            }
        });
    },

    mode_of_travel(frm) {
        if (frm.doc.mode_of_travel === "Air") {
            frappe.show_alert({
                message: __(
                    "Air travel: Economy class + lowest fare only. Any exception needs COO approval."
                ),
                indicator: "orange",
            });
        }
    },

    // Persist typed approver remarks (and any other unsaved edits) before the
    // workflow action reloads the document from the database, otherwise the
    // remark typed in the form would be discarded.
    before_workflow_action(frm) {
        const action = frm.selected_workflow_action || "";
        if (
            action.toLowerCase().includes("reject") &&
            !(frm.doc.approver_remarks || "").trim()
        ) {
            // Frappe freezes the form before this hook; release it since we
            // are blocking the action.
            frappe.dom.unfreeze();
            frappe.throw(
                __(
                    "Please add a reason in Approver Remarks before rejecting this travel request."
                )
            );
            return;
        }
        if (frm.is_dirty()) {
            return frm.save();
        }
        return;
    },
});

frappe.ui.form.on("Travel Itinerary", {
    itinerary_add(frm, cdt, cdn) {
        const legs = frm.doc.itinerary || [];
        if (legs.length > 1) {
            const prev = legs[legs.length - 2];
            if (prev && prev.travel_to) {
                frappe.model.set_value(cdt, cdn, "travel_from", prev.travel_to);
            }
        }
        syncSummaryFromItinerary(frm);
    },
    itinerary_remove(frm) {
        syncSummaryFromItinerary(frm);
    },
    travel_from(frm) {
        syncSummaryFromItinerary(frm);
    },
    travel_to(frm) {
        syncSummaryFromItinerary(frm);
    },
    departure_date(frm) {
        syncSummaryFromItinerary(frm);
    },
    arrival_date(frm) {
        syncSummaryFromItinerary(frm);
    },
    estimated_cost(frm) {
        syncSummaryFromItinerary(frm);
    },
    mode_of_travel(frm, cdt, cdn) {
        const row = locals[cdt][cdn];
        if (row && row.mode_of_travel === "Air") {
            frappe.show_alert({
                message: __(
                    "Air travel: Economy class + lowest fare only. Any exception needs COO approval."
                ),
                indicator: "orange",
            });
        }
        syncSummaryFromItinerary(frm);
    },
});
