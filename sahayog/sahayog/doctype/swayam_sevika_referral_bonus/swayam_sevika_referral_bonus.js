// Copyright (c) 2026, Developer Team and contributors
// For license information, please see license.txt

frappe.ui.form.on("Swayam Sevika Referral Bonus", {
	refresh(frm) {
		if (frm.is_new() && (!frm.doc.sub_field || !frm.doc.sub_field.length)) {
			frm.add_child("sub_field", { status: "Pending" });
			frm.refresh_field("sub_field");
		}
	},
});
