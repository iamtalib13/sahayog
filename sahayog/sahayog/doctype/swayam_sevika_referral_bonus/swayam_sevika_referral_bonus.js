// Copyright (c) 2026, Developer Team and contributors
// For license information, please see license.txt

const LOCKED_CHILD_FIELDS = ["remark", "referral_amount", "credit_date"];

function can_edit_locked_fields() {
	return (
		frappe.session.user === "Administrator" ||
		frappe.user.has_role("MIS User")
	);
}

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
