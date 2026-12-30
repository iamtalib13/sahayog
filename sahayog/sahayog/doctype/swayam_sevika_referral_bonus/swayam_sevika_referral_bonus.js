// Copyright (c) 2026, Developer Team and contributors
// For license information, please see license.txt

const LOCKED_CHILD_FIELDS = ["remark", "referral_amount", "credit_date"];

function can_edit_locked_fields() {
	return (
		frappe.session.user === "Administrator" ||
		frappe.user.has_role("MIS User")
	);
}

// Show Employee links as "Employee Name (EMP ID)" in this form.
frappe.form.link_formatters["Employee"] = function (value, doc) {
	const employee_name = doc && (doc.employee_name || doc.full_name || doc.name);
	if (employee_name && employee_name !== value) {
		return employee_name + " (" + value + ")";
	}
	return value;
};

function show_maker_employee_name(frm) {
	if (!frm.doc.maker_id) return;
	frappe.db.get_value("Employee", frm.doc.maker_id, "employee_name").then((r) => {
		const employee_name = r && r.message && r.message.employee_name;
		if (!employee_name) return;
		const label = employee_name + " (" + frm.doc.maker_id + ")";
		// Populate link title cache so the Link control displays the label.
		frappe.boot = frappe.boot || {};
		frappe.boot.link_title = frappe.boot.link_title || {};
		frappe.boot.link_title["Employee::" + frm.doc.maker_id] = label;
		if (frappe.utils && frappe.utils.update_link_title) {
			frappe.utils.update_link_title("Employee", frm.doc.maker_id, label);
		}
		frm.refresh_field("maker_id");
	});
}

function fetch_rm_details(rm_id) {
	return frappe.call({
		method: "sahayog.sahayog.doctype.swayam_sevika_referral_bonus.swayam_sevika_referral_bonus.get_rm_details",
		args: { rm_id: rm_id },
	});
}

frappe.ui.form.on("Swayam Sevika Referral Bonus Sub Field", {
	rm_id(frm, cdt, cdn) {
		const row = locals[cdt][cdn];
		const rm_id = (row.rm_id || "").trim();
		if (!rm_id) return;
		fetch_rm_details(rm_id).then((r) => {
			const d = (r && r.message) || {};
			if (!d.rm_name) return;
			frappe.model.set_value(cdt, cdn, "referrer_ss_name", d.rm_name || "");
			frappe.model.set_value(cdt, cdn, "savings_account", d.savings_account || "");
		});
	},

	new_ss_rm_id(frm, cdt, cdn) {
		const row = locals[cdt][cdn];
		const rm_id = (row.new_ss_rm_id || "").trim();
		if (!rm_id) return;
		fetch_rm_details(rm_id).then((r) => {
			const d = (r && r.message) || {};
			if (!d.rm_name) return;
			frappe.model.set_value(cdt, cdn, "new_ss_name", d.rm_name || "");
			frappe.model.set_value(cdt, cdn, "new_ss_creation_date", d.opening_date || "");
			frappe.model.set_value(cdt, cdn, "zone", d.zone || "");
			frappe.model.set_value(cdt, cdn, "region", d.region || "");
			frappe.model.set_value(cdt, cdn, "district", d.district || "");
			frappe.model.set_value(cdt, cdn, "branch", d.sol_id || "");
			frappe.model.set_value(cdt, cdn, "ss_creation_form", d.savings_account || "");
		});
	},
});

frappe.ui.form.on("Swayam Sevika Referral Bonus", {
	form_status(frm) {
		if (!["Approved", "Bonus Credited"].includes(frm.doc.form_status)) return;
		const pending = (frm.doc.sub_field || []).filter(
			(row) => !["Completed", "Rejected"].includes(row.status),
		);
		if (pending.length) {
			frappe.msgprint(
				__(
					"Form Status cannot be {0} until all rows are Completed or Rejected. Pending row(s): {1}",
					[
						frm.doc.form_status,
						pending.map((row) => row.idx).join(", "),
					],
				),
			);
			frm.set_value("form_status", "Pending Under Verification");
		}
	},
	refresh(frm) {
		if (frm.is_new() && (!frm.doc.sub_field || !frm.doc.sub_field.length)) {
			frm.add_child("sub_field", { status: "Pending" });
			frm.refresh_field("sub_field");
		}

		// Pre-select maker_id with the logged-in user's Employee for non-admin users.
		if (frm.is_new() && !frm.doc.maker_id && frappe.session.user !== "Administrator") {
			frappe.db.get_value("Employee", { user_id: frappe.session.user }, ["name", "employee_name"]).then((r) => {
				const employee = r && r.message && r.message.name;
				const employee_name = r && r.message && r.message.employee_name;
				if (employee) {
					if (employee_name) {
						frappe.boot = frappe.boot || {};
						frappe.boot.link_title = frappe.boot.link_title || {};
						frappe.boot.link_title["Employee::" + employee] = employee_name + " (" + employee + ")";
					}
					frm.set_value("maker_id", employee);
				}
			});
		}

		show_maker_employee_name(frm);

		if (!can_edit_locked_fields()) {
			frm.set_df_property("form_status", "read_only", 1);
			const grid =
				frm.fields_dict.sub_field && frm.fields_dict.sub_field.grid;
			if (grid) {
				LOCKED_CHILD_FIELDS.forEach((field) => {
					grid.update_docfield_property(field, "read_only", 1);
				});
			}
		}
	},
});
