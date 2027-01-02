// Copyright (c) 2026, Developer Team and contributors
// For license information, please see license.txt

function log_matching_branch_visit_template(frm) {
	if (!frm.doc.department) return;

	const buildFilters = (department) => {
		const filters = { department: department };
		if (frm.doc.branch_is === "Existing") {
			filters.for_new = 0;
		} else if (frm.doc.branch_is === "New") {
			filters.for_new = 1;
		}
		return filters;
	};

	const fetchTemplate = (filters) =>
		frappe.db.get_list("Branch Visit Template", {
			fields: ["name", "for_new"],
			filters,
			limit_page_length: 1,
		});

	fetchTemplate(buildFilters(frm.doc.department))
		.then((res) => {
			let match = res && res[0];
			if (match) return match;
			if (frm.doc.department !== "Administration") {
				return fetchTemplate(buildFilters("Administration")).then((r) => r && r[0]);
			}
			return null;
		})
		.then((match) => {
			if (match) {
				frm.set_value("template", match.name);
				if (frm.doc.template === match.name) {
					render_checklist(frm, frm.doc.template);
				}
			} else if (frm.doc.template) {
				render_checklist(frm, frm.doc.template);
			}
		});
}

function make_form_sidebar_collapsible(frm) {
	if (!frm.page || !frm.page.wrapper) return;

	let $page = $(frm.page.wrapper);
	let $sidebar_wrapper = $page.find(".layout-side-section");
	if (!$sidebar_wrapper.length) return;
	let $layout_main = $sidebar_wrapper.closest(".layout-main");

	if (!$("#bvr-sidebar-collapse-style").length) {
		$("head").append(`
			<style id='bvr-sidebar-collapse-style'>
				.layout-side-section.bvr-sidebar-collapsed { display: none !important; }
				.layout-main.bvr-sidebar-collapsed .layout-main-section-wrapper {
					width: 100% !important;
					max-width: 100% !important;
					flex: 0 0 100% !important;
				}
			</style>
		`);
	}

	if (!$sidebar_wrapper.data("bvr-sidebar-collapsible")) {
		$sidebar_wrapper.addClass("bvr-sidebar-collapsed");
		$layout_main.addClass("bvr-sidebar-collapsed");
		$sidebar_wrapper.data("bvr-sidebar-collapsible", true);
	}
	let collapsed = $sidebar_wrapper.hasClass("bvr-sidebar-collapsed");

	let $toggle = $(".page-head").find(".sidebar-toggle-btn").last();
	if (!$toggle.length) return;
	$toggle.attr("title", __("Toggle Sidebar"));
	$toggle.attr("aria-label", __("Toggle Sidebar"));
	$toggle.attr("aria-expanded", collapsed ? "false" : "true");
	$toggle.off("click").off("click.bvr-sidebar-collapse");
	$toggle.on("click.bvr-sidebar-collapse", function (e) {
		e.preventDefault();
		let collapsed = !$sidebar_wrapper.hasClass("bvr-sidebar-collapsed");
		$sidebar_wrapper.toggleClass("bvr-sidebar-collapsed", collapsed);
		$layout_main.toggleClass("bvr-sidebar-collapsed", collapsed);
		$toggle.attr("aria-expanded", collapsed ? "false" : "true");
		if (frm.page && frm.page.update_sidebar_icon) {
			frm.page.update_sidebar_icon();
		}
	});

	// cleanup earlier attachments-only collapse injection
	$("#bvr-attachments-collapse-style").remove();
	$("#bvr-hide-attachments-style").remove();
	$sidebar_wrapper.find(".form-attachments").removeClass("bvr-attachments-collapsed");
	if (frm.page && frm.page.update_sidebar_icon) {
		frm.page.update_sidebar_icon();
	}
}

frappe.ui.form.on("Branch Visit Review", {
	refresh(frm) {
		make_form_sidebar_collapsible(frm);
		const is_admin = frappe.session.user === "Administrator" || (frappe.user_roles || []).includes("System Manager");
		frm.set_query("visited_by", function () {
			return { filters: { status: "Active" } };
		});
		frm.set_query("branch_head", function () {
			return { filters: { status: "Active" } };
		});
		frm.set_df_property("branch_head", "read_only", frm.doc.branch_head ? 1 : 0);
		if (frm.is_new() && !is_admin) {
			frappe.db.get_value("Employee", { user_id: frappe.session.user }, "name").then((r) => {
				if (r && r.message && r.message.name) {
					frm.set_value("visited_by", r.message.name);
				}
			});
		}
		frm.set_df_property("status", "hidden", is_admin ? 0 : 1);
		frm.set_df_property("template", "hidden", is_admin ? 0 : 1);
		if (frappe.session.user !== "Administrator") {
			frm.set_df_property("review_section", "hidden", 1);
			frm.set_df_property("action_section", "hidden", 1);
			frm.set_df_property("summary_section", "hidden", 1);
			frm.set_df_property("section_break_mibr", "hidden", 1);
		}
		load_visit_details_designations(frm);
		// set_visit_details_access(frm);
		set_visitor_signoff_access(frm);
		set_branch_head_signoff_access(frm);
		set_admin_status_actions(frm);
		if (!frm.is_new()) {
			frm.set_df_property("visit_details_section", "hidden", 1);
		}
		render_status_flow(frm);
		show_visited_by_as_name_and_id(frm);
		if (frm.doc.template) {
			render_checklist(frm, frm.doc.template);
		} else if (frm.doc.responses && frm.doc.responses.length > 0) {
			render_checklist(frm, "");
		} else {
			frappe.call({
				method: "frappe.client.get_list",
				args: {
					doctype: "Branch Visit Template",
					fields: ["name"],
					limit_page_length: 2,
				},
				callback: function (r) {
					if (r.message && r.message.length === 1) {
						frm.set_value("template", r.message[0].name);
					} else if (frm.doc.responses && frm.doc.responses.length > 0) {
						render_checklist(frm, "");
					}
				},
			});
		}
	},
	validate(frm) {
		if (!frm.doc.key_strengths && frm.doc.responses && frm.doc.responses.length > 0) {
			let strengths = frm.doc.responses
				.filter(function (r) {
					return r.response && (parseInt(r.response) >= 3 || r.response === "Good" || r.response === "Excellent");
				})
				.map(function (r, idx) { return (idx + 1) + ". " + r.parameter_name; })
				.join("\n");
			frm.set_value("key_strengths", strengths);
		}
		if (!frm.doc.areas_requiring_attention && frm.doc.responses && frm.doc.responses.length > 0) {
			let areas = frm.doc.responses
				.filter(function (r) {
					return r.response && (r.response === "Needs Improvement" || (parseInt(r.response) <= 2 && parseInt(r.response) > 0));
				})
				.map(function (r) { return r.parameter_name; })
				.join("\n");
			if (areas) {
				frm.set_value("areas_requiring_attention", areas);
			}
		}
	},
	branch(frm) {
		set_branch_head_signoff_access(frm);
		if (frm.doc.branch) {
			frappe.call({
				method: "frappe.client.get_value",
				args: {
					doctype: "Sahayog Branch",
					filters: { name: frm.doc.branch },
					fieldname: ["sol_id", "district"],
				},
				callback: function (r) {
					if (r.message) {
						if (r.message.district) {
							frm.set_value("district", r.message.district);
						}
						if (r.message.sol_id) {
							frappe.call({
								method: "sahayog.branch_visit_review.api.get_branch_manager",
								args: { sol_id: r.message.sol_id },
								callback: function (res) {
									if (res.message && res.message.length > 0) {
										console.log("Branch Manager:", res.message);
										frm.set_value("branch_head", res.message[0].name);
										frm.set_df_property("branch_head", "read_only", 1);
									} else {
										frm.set_value("branch_head", "");
										frm.set_df_property("branch_head", "read_only", 0);
									}
								},
							});
						}
					}
				},
			});
		}
	},
	branch_code(frm) {
		if (frm.doc.branch_code) {
			frappe.call({
				method: "frappe.client.get_value",
				args: {
					doctype: "Sahayog Branch",
					filters: { sol_id: frm.doc.branch_code },
					fieldname: "district",
				},
				callback: function (r) {
					if (r.message && r.message.district) {
						frm.set_value("district", r.message.district);
					}
				},
			});
		}
	},
	visited_by(frm) {
		// set_visit_details_access(frm);
		set_visitor_signoff_access(frm);
		show_visited_by_as_name_and_id(frm);
		if (frm.doc.visited_by) {
			frappe.db.get_value("Employee", frm.doc.visited_by, "department").then((r) => {
				const dept = (r && r.message && r.message.department) || "";
				if (dept) {
					frm.set_value("department", dept);
				}
				log_matching_branch_visit_template(frm);
			});
		} else {
			frm.set_value("department", "");
			frm.set_value("template", "");
		}
	},
	branch_is(frm) {
		log_matching_branch_visit_template(frm);
		if (frm.doc.template) {
			render_checklist(frm, frm.doc.template);
		}
	},
	department(frm) {
		render_status_flow(frm);
		log_matching_branch_visit_template(frm);
		render_checklist(frm, frm.doc.template || "");
	},
	overall_assessment(frm) {
		update_overall_badge(frm);
	},
	template(frm) {
		if (frm.doc.template) {
			render_checklist(frm, frm.doc.template);
		} else if (frm.doc.responses && frm.doc.responses.length > 0) {
			render_checklist(frm, "");
		} else {
			frm.fields_dict.checklist.$wrapper.empty();
		}
	},
});

function update_overall_badge(frm) {
	let $select = frm.fields_dict.checklist.$wrapper.find(".bvr-overall-select");
	if ($select.length) {
		$select.val(frm.doc.overall_assessment || "");
	}
}

const VISIT_DETAILS_FIELDS = [
	"branch",
	"branch_code",
	"district",
	"region",
	"zone",
	"visit_date",
	"visited_by",
	"branch_head",
	"visit_duration",
	"template",
];

let visit_designations = ["Cluster Head", "Regional Head (RH)", "Zonal Head (ZH)"];
let visit_designations_loaded = false;

function load_visit_details_designations(frm) {
	// frm.set_query("visited_by", function () {
	// 	return { filters: { designation: ["in", visit_designations] } };
	// });
	if (visit_designations_loaded) {
		return;
	}
	visit_designations_loaded = true;
	frappe.call({
		method: "sahayog.branch_visit_review.api.get_visit_details_designations",
		callback: function (r) {
			if (r.message && r.message.length) {
				visit_designations = r.message;
			}
		},
	});
}

function set_visit_details_access(frm) {
	let set_read_only = function (value) {
		VISIT_DETAILS_FIELDS.forEach(function (field) {
			frm.set_df_property(field, "read_only", value);
		});
	};
	if (frm.doc.docstatus) {
		set_read_only(1);
		return;
	}
	if (frappe.session.user === "Administrator") {
		set_read_only(0);
		return;
	}
	frappe.call({
		method: "sahayog.branch_visit_review.api.can_user_edit_visit_details",
		args: { visited_by: frm.doc.visited_by },
		callback: function (r) {
			set_read_only(!!r.message ? 0 : 1);
		},
	});
}

function set_visitor_signoff_access(frm) {
	set_signoff_access(
		frm,
		"visitor_signoff",
		frm.doc.visited_by,
		"sahayog.branch_visit_review.api.can_visitor_sign_off",
		"visited_by"
	);
}

function set_branch_head_signoff_access(frm) {
	set_signoff_access(
		frm,
		"branch_head_signoff",
		frm.doc.branch,
		"sahayog.branch_visit_review.api.can_branch_head_sign_off",
		"branch"
	);
}

function set_signoff_access(frm, flag_field, value, method, arg_name) {
	if (frm.doc.docstatus) {
		frm.set_df_property(flag_field, "read_only", 1);
		return;
	}
	if (frappe.session.user === "Administrator") {
		frm.set_df_property(flag_field, "read_only", 0);
		return;
	}
	if (!value) {
		frm.set_df_property(flag_field, "read_only", 1);
		return;
	}
	let args = {};
	args[arg_name] = value;
	frappe.call({
		method: method,
		args: args,
		callback: function (r) {
			let can_sign = !!r.message && !frm.doc.docstatus;
			frm.set_df_property(flag_field, "read_only", can_sign ? 0 : 1);
		},
	});
}

const bvr_employee_name_cache = {};

function bvr_get_employee_name(employee) {
	if (!employee) return Promise.resolve("");
	if (bvr_employee_name_cache[employee] !== undefined) {
		return Promise.resolve(bvr_employee_name_cache[employee]);
	}
	return frappe.db
		.get_value("Employee", employee, "employee_name")
		.then((r) => {
			const employee_name = (r && r.message && r.message.employee_name) || employee;
			bvr_employee_name_cache[employee] = employee_name;
			return employee_name;
		})
		.catch(() => employee);
}

function show_visited_by_as_name_and_id(frm) {
	const field = frm.get_field("visited_by");
	if (!field) return;

	// Display "Employee Name (employee id)" while keeping the stored value as
	// the Employee id: override the field's title rendering so Frappe's own
	// refresh does not overwrite it, and map the display back to the id so
	// saving is unchanged.
	field.set_link_title = async function (value) {
		if (!value) {
			this.title_value_map = {};
			this.set_input_value("");
			return;
		}
		const employee_name = await bvr_get_employee_name(value);
		const display = employee_name && employee_name !== value
			? employee_name + " (" + value + ")"
			: value;
		this.title_value_map = this.title_value_map || {};
		this.title_value_map[display] = value;
		this.set_input_value(display);
	};

	field.set_link_title(frm.doc.visited_by || "");
}

function render_status_flow(frm) {
	const field = frm.fields_dict.status_flow;
	if (!field) return;

	if (frm.is_new()) {
		frm.set_df_property("status_flow", "hidden", 1);
		field.$wrapper.empty();
		return;
	}

	const is_admin_dept = ["Administration", "Admin"].includes(frm.doc.department);
	frm.set_df_property("status_flow", "hidden", 0);
	let html = "";

	if (is_admin_dept) {
		const steps = ["Draft", "Pending from BM", "Pending from CFO"];
		const status_order = ["Draft", "Pending from BM", "Pending from CFO", "Accepted by CFO"];
		const current = frm.doc.status || "Draft";
		const current_idx = Math.max(status_order.indexOf(current), 0);

		html += "<div class='bvr-status-flow' style='display:flex;align-items:stretch;width:100%;gap:0;background:#fff;border:1px solid #e6e9ef;border-radius:8px;margin-bottom:10px;overflow:hidden;'>";
		const status_colors = {
			"Draft": { bg: "#f3f4f6", fg: "#4b5563", dot: "#9ca3af", soft: "#f9fafb" },
			"Pending from BM": { bg: "#fff7ed", fg: "#c2410c", dot: "#f97316", soft: "#fffaf5" },
			"Pending from CFO": { bg: "#fefce8", fg: "#a16207", dot: "#eab308", soft: "#fffef5" },
			"Accepted by CFO": { bg: "#ecfdf3", fg: "#15803d", dot: "#22c55e", soft: "#f6fef9" },
			"Accepted by BM": { bg: "#ecfdf3", fg: "#15803d", dot: "#22c55e", soft: "#f6fef9" }
		};

		steps.forEach(function (step, i) {
			const done = current_idx > i || (current_idx === status_order.length - 1 && i === steps.length - 1);
			const is_active = current_idx === i && !done;
			const is_last = i === steps.length - 1;
			const display_step = (done && step.startsWith("Pending from ")) ? step.replace("Pending from ", "Accepted by ") : step;
			const color_key = is_active ? step : "Accepted by CFO";
			const colors = status_colors[color_key] || status_colors["Draft"];
			const muted = !is_active && !done;
			const bg = muted ? "#fcfcfd" : colors.soft;
			const title_color = muted ? "#667085" : colors.fg;
			const sub_color = muted ? "#98a2b3" : colors.fg;
			const dot_bg = muted ? "#e4e7ec" : colors.dot;
			const dot_color = muted ? "#667085" : "#fff";
			const icon = done ? "&#10003;" : (i + 1);
			let state_label = is_active ? "Current" : done ? "Done" : "Upcoming";
			if (done && step === "Draft") {
				state_label = "Submitted by visitor";
			}
			const border_right = is_last ? "none" : "1px solid #eceff3";

			html += "<div style='flex:1;min-width:0;display:flex;align-items:center;gap:8px;padding:8px 10px;background:" + bg + ";border-right:" + border_right + ";'>";
			html += "<span style='flex:0 0 22px;width:22px;height:22px;border-radius:50%;display:inline-flex;align-items:center;justify-content:center;font-size:11px;font-weight:700;background:" + dot_bg + ";color:" + dot_color + ";box-shadow:" + (is_active ? "0 0 0 3px rgba(94,100,255,.12)" : "none") + ";'>" + icon + "</span>";
			html += "<div style='min-width:0;display:flex;align-items:baseline;gap:6px;flex:1;'>";
			html += "<span style='font-size:12px;font-weight:600;color:" + title_color + ";white-space:nowrap;overflow:hidden;text-overflow:ellipsis;'>" + frappe.utils.escape_html(display_step) + "</span>";
			html += "<span style='font-size:10px;font-weight:500;color:" + sub_color + ";white-space:nowrap;'>" + state_label + "</span>";
			html += "</div>";
			if (!is_last) {
				html += "<span style='color:" + (done ? "#22c55e" : "#cfd4dc") + ";font-size:14px;line-height:1;flex:0 0 auto;padding-left:2px;'>&rsaquo;</span>";
			}
			html += "</div>";
		});
		html += "</div>";
	}

	// Visit details in single lines at the bottom.
	const render_meta_line = function (items) {
		let line = "<div class='bvr-status-flow-meta' style='display:flex;align-items:center;gap:16px;width:100%;padding:8px 12px;background:#f8f9fb;border:1px solid #e6e9ef;border-radius:8px;margin-bottom:10px;font-size:12px;white-space:nowrap;overflow-x:auto;'>";
		items.forEach(function (entry) {
			const label = entry[0];
			const value = entry[1] ? frappe.utils.escape_html(String(entry[1])) : "-";
			line += "<span style='flex:0 0 auto;'><span style='color:#667085;font-weight:500;'>" + label + ":</span> <span style='color:#16181d;font-weight:600;'>" + value + "</span></span>";
		});
		line += "</div>";
		return line;
	};

	const visited_by_display = frm.doc.visited_by
		? (frm.doc.visitor_name ? frm.doc.visitor_name + " (" + frm.doc.visited_by + ")" : frm.doc.visited_by)
		: "";

	let branch_meta_line = render_meta_line([
		["Branch code", frm.doc.branch],
		["Branch Name", frm.doc.branch_code],
		["District", frm.doc.district],
		["Region", frm.doc.region],
		["Zone", frm.doc.zone],
		["Branch is", frm.doc.branch_is],
	]);
	const print_btn = "<span class='bvr-print-btn' title='Print' style='flex:0 0 auto;margin-left:auto;cursor:pointer;color:#5e64ff;font-size:12px;font-weight:600;white-space:nowrap;'><i class='fa fa-print'></i> Print</span>";
	html += branch_meta_line.slice(0, branch_meta_line.lastIndexOf("</div>")) + print_btn + "</div>";

	let visit_details_line = render_meta_line([
		["Visit Date", frm.doc.visit_date],
		["Visited By", visited_by_display],
		["Department", frm.doc.department],
		["Status", frm.doc.status],
		["Branch Manager", frm.doc.branch_head],
		["Visit Duration", frm.doc.visit_duration],
		["Checklist Template", frm.doc.template],
	]);

	if (!frm.is_new()) {
		const pencil = "<span class='bvr-edit-visit-details' title='Show visit details' style='flex:0 0 auto;margin-left:auto;cursor:pointer;color:#5e64ff;font-size:12px;font-weight:600;white-space:nowrap;'>&#9998; view visiting detail</span>";
		const closing_index = visit_details_line.lastIndexOf("</div>");
		visit_details_line =
			visit_details_line.slice(0, closing_index) + pencil + visit_details_line.slice(closing_index);
	}
	html += visit_details_line;

	field.$wrapper.html(html);

	field.$wrapper.find(".bvr-print-btn").on("click", function () {
		frm.print_doc();
	});

	field.$wrapper.find(".bvr-edit-visit-details").on("click", function () {
		const is_hidden = frm.fields_dict.visit_details_section && frm.fields_dict.visit_details_section.df.hidden;
		frm.set_df_property("visit_details_section", "hidden", is_hidden ? 0 : 1);
		if (is_hidden && frm.scroll_to_field) {
			frm.scroll_to_field("branch");
		}
	});
}

function set_admin_status_actions(frm) {
	if (frm.is_new() || !frm.doc.name) return;

	const isAdmin = ["Administration", "Admin"].includes(frm.doc.department) || !!frm._bvr_is_admin_template;
	if (!isAdmin) return;

	if (frm.doc.docstatus === 1 && frm.doc.status === "Pending from BM") {
		frappe.call({
			method: "sahayog.branch_visit_review.api.can_branch_head_sign_off",
			args: { branch: frm.doc.branch },
			callback: function (r) {
				if (!r.message) return;
				frm.add_custom_button(__("Send to CFO"), function () {
					frappe.confirm(__("Send this review to CFO?"), function () {
						frm.call({
							method: "set_admin_review_status",
							doc: frm.doc,
							args: { status: "Pending from CFO" },
							freeze: true,
							callback: function () {
								frm.reload_doc();
							},
						});
					});
				}).addClass("btn-primary");
			},
		});
	}

	if (frm.doc.docstatus === 1 && frm.doc.status === "Pending from CFO") {
		const isCFO = frappe.session.user === "Administrator" || (frappe.user_roles || []).includes("CFO");
		if (!isCFO) return;
		frm.add_custom_button(__("Accept by CFO"), function () {
			frappe.confirm(__("Mark this review as Accepted by CFO?"), function () {
				frm.call({
					method: "set_admin_review_status",
					doc: frm.doc,
					args: { status: "Accepted by CFO" },
					freeze: true,
					callback: function () {
						frm.reload_doc();
					},
				});
			});
		}).addClass("btn-primary");
	}
}

function bindCustomEvents(frm, $row, cat, $area) {
	$area.find(".star").on("click", function () {
		let val = parseInt($(this).data("value"));
		$area.find(".star").each(function () {
			$(this).css("color", parseInt($(this).data("value")) <= val ? "gold" : "gray");
		});
		let parameter = $row.find(".custom-parameter").val() || "";
		if (parameter) {
			let existing = frm.doc.responses.find(function (r) { return r.parameter_name === parameter; });
			if (existing) {
				existing.response = val;
			} else {
				frm.add_child("responses", {
					category: cat.replace(/_/g, " "),
					parameter_name: parameter,
					response: val,
				});
			}
			frm.refresh_field("responses");
		}
	});

	$area.find("input[type='radio']").on("change", function () {
		let val = $(this).val();
		let parameter = $row.find(".custom-parameter").val() || "";
		if (parameter) {
			let existing = frm.doc.responses.find(function (r) { return r.parameter_name === parameter; });
			if (existing) {
				existing.response = val;
			} else {
				frm.add_child("responses", {
					category: cat.replace(/_/g, " "),
					parameter_name: parameter,
					response: val,
				});
			}
			frm.refresh_field("responses");
		}
	});

	$area.find(".custom-response-input").on("blur", function () {
		let val = $(this).val();
		let parameter = $row.find(".custom-parameter").val() || "";
		if (val && parameter) {
			let existing = frm.doc.responses.find(function (r) { return r.parameter_name === parameter; });
			if (existing) {
				existing.response = val;
			} else {
				frm.add_child("responses", {
					category: cat.replace(/_/g, " "),
					parameter_name: parameter,
					response: val,
				});
			}
			frm.refresh_field("responses");
		}
	});

	$area.find(".custom-multiple-select").on("change", function () {
		let val = $(this).val();
		let parameter = $row.find(".custom-parameter").val() || "";
		if (parameter) {
			let existing = frm.doc.responses.find(function (r) { return r.parameter_name === parameter; });
			if (existing) {
				existing.response = val;
			} else {
				frm.add_child("responses", {
					category: cat.replace(/_/g, " "),
					parameter_name: parameter,
					response: val,
				});
			}
			frm.refresh_field("responses");
		}
	});
}

function bvr_escape(value) {
	return (value || "").toString().replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
}

function open_action_item_quick_form(frm, idx, item) {
	item = item || {};
	let is_add = idx === null || idx === undefined;
	let is_admin_template = !!frm._bvr_is_admin_template;
	let has_ticket = !!item.sahayog_ticket;
	let base_default = (frm.doc.creation || "").toString().split(" ")[0] || frappe.datetime.get_today();
	let default_tat = frappe.datetime.add_days(base_default, 15);

	let fields = [
		{ fieldname: "action_item", label: __("Ticket"), fieldtype: "Small Text", reqd: 1 },
		{ fieldname: "responsible", fieldtype: "Data", hidden: 1 },
		{
			fieldname: "responsible_display",
			label: __("Responsible"),
			fieldtype: "HTML",
			options: `
				<div class="clearfix">
					<label class="control-label">Responsible</label>
				</div>
				<div class="employee-search-wrapper">
					<input type="text" class="form-control employee-search-input" placeholder="Search employee" autocomplete="off" value="">
					<div class="employee-dropdown"></div>
				</div>
			`,
		},
		{ fieldname: "priority", label: __("Priority"), fieldtype: "Select", options: "High\nMedium\nLow", default: "Medium" },
		{
			fieldname: "tat",
			label: is_admin_template ? __("Stage I Admin (Current Stage)") : __("Target Date (TAT)"),
			fieldtype: "Date",
		},
		{ fieldname: "status", label: __("Status"), fieldtype: "Select", options: "Open\nIn Progress\nResolved", default: "Open" },
		{ fieldname: "resolution_notes", label: __("Resolution Notes"), fieldtype: "Small Text" },
	];

	if (is_admin_template) {
		fields.push(
			{ fieldname: "stage_2_tat", label: __("Stage 2 Manoj Sir"), fieldtype: "Date" },
			{ fieldname: "stage_3_tat", label: __("Stage 3 CBO Sir"), fieldtype: "Date" },
			{ fieldname: "stage_4_tat", label: __("Stage - 4 CMD Sir"), fieldtype: "Date" }
		);
	}

	let dialog = new frappe.ui.Dialog({
		title: __(is_add ? "Add Ticket" : "Edit Ticket"),
		fields: fields,
	});

	let initial_values = Object.assign({}, item, {
		priority: item.priority || "Medium",
		status: item.status || "Open",
		tat: item.tat || default_tat,
	});
	if (is_admin_template && is_add) {
		initial_values.stage_2_tat = item.stage_2_tat || frappe.datetime.add_days(initial_values.tat, 4);
		initial_values.stage_3_tat = item.stage_3_tat || frappe.datetime.add_days(initial_values.stage_2_tat, 4);
		initial_values.stage_4_tat = item.stage_4_tat || frappe.datetime.add_days(initial_values.stage_3_tat, 4);
	}
	dialog.set_values(initial_values);

	let sync_resolution_notes_visibility = function (ticket_status) {
		let status = (ticket_status || "").toString().trim().toLowerCase();
		let show_resolution_notes = has_ticket && (status === "resolved" || status === "closed");
		dialog.set_df_property("resolution_notes", "hidden", !show_resolution_notes);
	};
	sync_resolution_notes_visibility("");
	if (has_ticket) {
		frappe.db.get_value("Sahayog Ticket", item.sahayog_ticket, "status").then((r) => {
			let ticket_status = (r && r.message && r.message.status) || "";
			sync_resolution_notes_visibility(ticket_status);
		});
	}

	dialog.set_primary_action(__("Save"), function () {
		let values = dialog.get_values();
		if (!values) return;

		let row_values = {
			action_item: (values.action_item || "").trim(),
			responsible: values.responsible || "",
			priority: values.priority || "Medium",
			tat: values.tat || "",
			status: values.status || "Open",
			resolution_notes: typeof values.resolution_notes === "undefined" ? (item.resolution_notes || "") : (values.resolution_notes || ""),
		};

		if (!row_values.action_item) {
			frappe.msgprint(__("Ticket is required"));
			return;
		}

		if (is_admin_template) {
			row_values.stage_2_tat = values.stage_2_tat || "";
			row_values.stage_3_tat = values.stage_3_tat || "";
			row_values.stage_4_tat = values.stage_4_tat || "";
		}

		if (is_add) {
			frm.add_child("action_items", row_values);
		} else {
			Object.keys(row_values).forEach(function (key) {
				frm.doc.action_items[idx][key] = row_values[key];
			});
		}

		frm.refresh_field("action_items");
		frm.dirty();
		dialog.hide();
		render_checklist(frm, frm.doc.template || "");
	});

	if (!$("#bvr-quick-form-style").length) {
		$("head").append(`
			<style id='bvr-quick-form-style'>
				.frappe-control .employee-search-wrapper { position: relative; }
				.frappe-control .employee-search-wrapper .employee-dropdown {
					display: none;
					position: absolute;
					top: 100%;
					left: 0;
					right: 0;
					z-index: 300;
					background: #fff;
					border: 1px solid #e2e8f0;
					border-radius: 8px;
					box-shadow: 0 6px 20px rgba(0,0,0,0.12);
					max-height: 200px;
					overflow-y: auto;
					margin-top: 2px;
				}
				.frappe-control .employee-dropdown .employee-option { padding: 8px 12px; cursor: pointer; font-size: 12px; border-bottom: 1px solid #f5f5f5; }
				.frappe-control .employee-dropdown .employee-option:hover { background: #f0f1ff; color: #5e64ff; }
				.frappe-control .employee-dropdown .employee-no-result { padding: 8px 12px; color: #999; }
			</style>
		`);
	}

	dialog.show();

	let responsible_field = dialog.get_field("responsible");
	let responsible_display_field = dialog.get_field("responsible_display");
	let $emp_wrapper = responsible_display_field
		? responsible_display_field.$wrapper.find(".employee-search-wrapper").first()
		: $();
	let $emp_input = $emp_wrapper.find(".employee-search-input");
	let $emp_dd = $emp_wrapper.find(".employee-dropdown");

	let label_for = function (emp) {
		let display_name = emp.user_name || emp.full_name || emp.employee_name || emp.name;
		return display_name ? display_name + "(" + emp.name + ")" : emp.name;
	};
	let set_responsible = function (value) {
		if (responsible_field) responsible_field.set_value(value || "");
	};

	frappe.call({
		method: "sahayog.branch_visit_review.api.get_employee_list",
		callback: function (r) {
			let employees = r.message || [];
			let current_responsible = responsible_field ? responsible_field.get_value() : "";
			if (current_responsible) {
				let match = employees.find(function (emp) { return emp.name === current_responsible || label_for(emp) === current_responsible; });
				if (match) {
					$emp_input.val(label_for(match));
					set_responsible(match.name);
				} else {
					$emp_input.val(current_responsible);
				}
			}

			$emp_input.on("focus keyup", function () {
				let query = ($(this).val() || "").toLowerCase();
				let filtered = employees.filter(function (emp) {
					return label_for(emp).toLowerCase().indexOf(query) > -1 || (emp.name || "").toLowerCase().indexOf(query) > -1;
				});
				if (filtered.length > 0) {
					let options_html = "";
					filtered.forEach(function (emp) {
						options_html += "<div class='employee-option' style='padding:8px 12px;cursor:pointer;font-size:12px;border-bottom:1px solid #f5f5f5;' data-name='" + bvr_escape(emp.name) + "'>" + bvr_escape(label_for(emp)) + "</div>";
					});
					$emp_dd.html(options_html).show();
				} else {
					$emp_dd.html("<div class='employee-no-result' style='padding:8px 12px;color:#999;'>No results</div>").show();
				}
			});

			$emp_dd.on("click", ".employee-option", function () {
				let name = $(this).attr("data-name");
				$emp_input.val($(this).text());
				set_responsible(name);
				$emp_dd.hide();
			});

			$emp_input.on("blur", function () {
				let val = $(this).val() || "";
				let emp = employees.find(function (e) { return label_for(e) === val || e.name === val; });
				if (emp) {
					set_responsible(emp.name);
				} else {
					let match = val.match(/\(([^()]*)\)\s*$/);
					set_responsible(match ? match[1].trim() : val);
				}
			});
		},
	});

}

function open_action_item_dialog(frm, idx, item, force_edit_title = false) {
	let is_add = idx === null || idx === undefined;
	let has_ticket = !!item.sahayog_ticket;
	$(".bvr-modal-overlay").remove();

	let select_options = function (options, selected) {
		let html = "";
		options.forEach(function (opt) {
			html += "<option value='" + opt + "'" + (selected === opt ? " selected" : "") + ">" + opt + "</option>";
		});
		return html;
	};

	let is_admin_template = !!frm._bvr_is_admin_template;
	let base_default = (frm.doc.creation || "").toString().split(" ")[0] || frappe.datetime.get_today();
	let default_tat = frappe.datetime.add_days(base_default, 15);
	let fmt_disp = function (val) {
		let d = val || "";
		if (d && /^\d{4}-\d{2}-\d{2}$/.test(d)) {
			let p = d.split("-");
			return p[2] + "/" + p[1] + "/" + p[0];
		}
		return d;
	};
	let tat_value = item.tat || "";
	if (is_add && !tat_value) tat_value = default_tat;
	let tat2_value = item.stage_2_tat || "";
	let tat3_value = item.stage_3_tat || "";
	let tat4_value = item.stage_4_tat || "";
	if (is_admin_template && is_add) {
		if (!tat2_value) tat2_value = frappe.datetime.add_days(tat_value, 15);
		if (!tat3_value) tat3_value = frappe.datetime.add_days(tat2_value, 7);
		if (!tat4_value) tat4_value = frappe.datetime.add_days(tat3_value, 7);
	}

	let modal_html = "";
	modal_html += "<div class='bvr-modal-overlay'>";
	modal_html += "<div class='bvr-modal'>";
	modal_html += "<div class='bvr-modal-header'><h5>" + (is_add && !force_edit_title ? "Add Ticket" : "Edit Ticket");
	if (item.sahayog_ticket) {
		let tlink = frappe.utils.get_form_link
			? frappe.utils.get_form_link("Sahayog Ticket", item.sahayog_ticket)
			: "/app/sahayog-ticket/" + encodeURIComponent(item.sahayog_ticket);
		modal_html += " <span style='font-weight:normal; font-size:12px; margin-left:12px;'>Sahayog Ticket: " + bvr_escape(item.sahayog_ticket) + " <a href='" + tlink + "' target='_blank' style='display:inline-block; margin-left:4px; padding:2px 8px; background:#5e64ff; color:#fff; border-radius:4px; text-decoration:none; font-size:11px; font-weight:600;'>view</a></span>";
	}
	modal_html += "</h5><button class='bvr-modal-close' title='Close' type='button'>&times;</button></div>";
	modal_html += "<div class='bvr-modal-body'>";
	modal_html += "<div class='bvr-modal-field'><label>Ticket <span class='bvr-req'>*</span></label><input type='text' class='form-control bvr-modal-input' data-field='action_item' placeholder='Enter ticket' value=\"" + bvr_escape(item.action_item) + "\"></div>";
	modal_html += "<div class='bvr-modal-grid' style='grid-template-columns: repeat(4, 1fr);'>";
	modal_html += "<div class='bvr-modal-field'><label>Responsible</label><div class='employee-search-wrapper bvr-modal-emp' data-value='" + bvr_escape(item.responsible) + "'><input type='text' class='form-control bvr-modal-input employee-search-input' placeholder='Search employee' autocomplete='off' value=''><div class='employee-dropdown' style='display:none;'></div></div></div>";
	modal_html += "<div class='bvr-modal-field'><label>Priority</label><select class='form-control bvr-modal-input' data-field='priority'>" + select_options(["High", "Medium", "Low"], item.priority || "Medium") + "</select></div>";
	if (is_admin_template) {
		modal_html += "<div class='bvr-modal-field'><label>Stage I Admin (Current Stage)</label><input type='text' class='form-control bvr-modal-input' data-field='tat' placeholder='dd/mm/yyyy' value='" + bvr_escape(fmt_disp(tat_value)) + "'></div>";
	} else {
		modal_html += "<div class='bvr-modal-field'><label>Target Date (TAT)</label><input type='text' class='form-control bvr-modal-input' data-field='tat' placeholder='dd/mm/yyyy' value='" + bvr_escape(fmt_disp(tat_value)) + "'></div>";
	}
	modal_html += "<div class='bvr-modal-field'><label>Status</label><div style='position:relative;'><select class='form-control bvr-modal-input' data-field='status' style='appearance:auto; padding-right:28px;'>" + select_options(["Open", "In Progress", "Resolved"], item.status || "Open") + "</select><i class='fa fa-caret-down' style='position:absolute; right:10px; top:50%; transform:translateY(-50%); pointer-events:none; color:#6c757d;'></i></div></div>";
	modal_html += "</div>";
	modal_html += "<div class='bvr-modal-field bvr-resolution-notes-field' style='display:none;'><label>Resolution Notes</label><textarea class='form-control bvr-modal-input' data-field='resolution_notes' rows='3' placeholder='Enter notes'>" + bvr_escape(item.resolution_notes) + "</textarea></div>";
	if (is_admin_template) {
		let today = frappe.datetime.get_today();
		let stage_dates = [tat_value, tat2_value, tat3_value, tat4_value];
		let active_idx = 0;
		for (let i = 0; i < stage_dates.length; i++) {
			let d = stage_dates[i];
			if (d && d < today) {
				active_idx = Math.min(i + 1, stage_dates.length - 1);
			} else {
				active_idx = i;
				break;
			}
		}
		let scls = function (i) { return i === active_idx ? " bvr-stage-active" : ""; };
		modal_html += "<div class='bvr-modal-field'><label>All Stages</label><div class='bvr-modal-grid' style='margin-top:6px; grid-template-columns: repeat(5, 1fr);'>";
		modal_html += "<div class='bvr-modal-field'><label>Created On</label><div class='form-control bvr-ticket-created-on' style='background:#f8f9fb;'>-</div></div>";
		modal_html += "<div class='bvr-modal-field" + scls(0) + "'><label>Stage I Admin</label><div class='form-control' style='background:#f8f9fb;'>" + bvr_escape(fmt_disp(tat_value)) + "</div></div>";
		modal_html += "<div class='bvr-modal-field" + scls(1) + "'><label>Stage 2 Manoj Sir</label><input type='text' class='form-control bvr-modal-input' data-field='stage_2_tat' placeholder='dd/mm/yyyy' value='" + bvr_escape(fmt_disp(tat2_value)) + "'></div>";
		modal_html += "<div class='bvr-modal-field" + scls(2) + "'><label>Stage 3 CBO Sir</label><input type='text' class='form-control bvr-modal-input' data-field='stage_3_tat' placeholder='dd/mm/yyyy' value='" + bvr_escape(fmt_disp(tat3_value)) + "'></div>";
		modal_html += "<div class='bvr-modal-field" + scls(3) + "'><label>Stage - 4 CMD Sir</label><input type='text' class='form-control bvr-modal-input' data-field='stage_4_tat' placeholder='dd/mm/yyyy' value='" + bvr_escape(fmt_disp(tat4_value)) + "'></div>";
		modal_html += "</div></div>";
	}
	modal_html += "</div>";
	modal_html += "<div class='bvr-modal-footer'><button class='bvr-modal-btn bvr-modal-btn-cancel' type='button'>Cancel</button><button class='bvr-modal-btn bvr-modal-btn-save' type='button'>Save</button></div>";
	modal_html += "</div></div>";

	$("body").append(modal_html);

	let $overlay = $(".bvr-modal-overlay");
	if (is_admin_template && item.sahayog_ticket) {
		frappe.db.get_value("Sahayog Ticket", item.sahayog_ticket, "creation").then((r) => {
			let c = r && r.message && r.message.creation;
			if (c) {
				let d = (c || "").toString().split(" ")[0];
				if (/^\d{4}-\d{2}-\d{2}$/.test(d)) {
					let p = d.split("-");
					d = p[2] + "/" + p[1] + "/" + p[0];
				}
				$overlay.find(".bvr-ticket-created-on").text(d);
			}
		});
	}
	let close_modal = function () {
		$overlay.remove();
		$(document).off("keydown.bvr-modal");
	};
	$overlay.on("click", function (e) {
		if ($(e.target).is(".bvr-modal-overlay")) {
			close_modal();
		}
	});
	$overlay.find(".bvr-modal-close, .bvr-modal-btn-cancel").on("click", close_modal);
	$(document).on("keydown.bvr-modal", function (e) {
		if (e.key === "Escape") {
			close_modal();
		}
	});

	let $resolution_notes_field = $overlay.find(".bvr-resolution-notes-field");
	let ticket_status = "";
	let sync_resolution_notes_visibility = function () {
		let status = (ticket_status || "").toString().trim().toLowerCase();
		let show_resolution_notes = has_ticket && (status === "resolved" || status === "closed");
		$resolution_notes_field.toggle(show_resolution_notes);
	};
	sync_resolution_notes_visibility();
	if (has_ticket) {
		frappe.db.get_value("Sahayog Ticket", item.sahayog_ticket, "status").then((r) => {
			ticket_status = (r && r.message && r.message.status) || "";
			sync_resolution_notes_visibility();
		});
	}

	let $emp_wrapper = $overlay.find(".bvr-modal-emp");
	let $emp_input = $emp_wrapper.find(".employee-search-input");
	let $emp_dd = $emp_wrapper.find(".employee-dropdown");

	frappe.call({
		method: "sahayog.branch_visit_review.api.get_employee_list",
		callback: function (r) {
			let employees = r.message || [];
			let label_for = function (emp) {
				return emp.employee_name ? emp.employee_name + "(" + emp.name + ")" : emp.name;
			};
			if (item.responsible) {
				let emp = employees.find(function (e) { return e.name === item.responsible; });
				$emp_input.val(emp ? label_for(emp) : item.responsible);
			}
			$emp_input.on("focus keyup", function () {
				let query = $(this).val().toLowerCase();
				let filtered = employees.filter(function (emp) {
					return label_for(emp).toLowerCase().indexOf(query) > -1;
				});
				if (filtered.length > 0) {
					let options_html = "";
					filtered.forEach(function (emp) {
						options_html += "<div class='employee-option' data-name='" + bvr_escape(emp.name) + "'>" + bvr_escape(label_for(emp)) + "</div>";
					});
					$emp_dd.html(options_html).show();
				} else {
					$emp_dd.html("<div class='employee-no-result'>No results</div>").show();
				}
			});
			$emp_dd.on("click", ".employee-option", function () {
				$emp_input.val($(this).text());
				$emp_wrapper.data("value", $(this).attr("data-name"));
				$emp_dd.hide();
			});
			$emp_input.on("blur", function () {
				let val = $(this).val();
				let emp = employees.find(function (e) { return label_for(e) === val || e.name === val; });
				$emp_wrapper.data("value", emp ? emp.name : val);
			});
		},
	});

	$overlay.find(".bvr-modal-btn-save").on("click", function () {
		let action_item = ($overlay.find("[data-field='action_item']").val() || "").trim();
		if (!action_item) {
			frappe.msgprint(__("Ticket is required"));
			$overlay.find("[data-field='action_item']").focus();
			return;
		}
		let parse_tat = function (v) {
			let s = (v || "").trim();
			let m = s.match(/^(\d{1,2})\/(\d{1,2})\/(\d{4})$/);
			if (m) return m[3] + "-" + ("0" + m[2]).slice(-2) + "-" + ("0" + m[1]).slice(-2);
			return s;
		};
		let is_admin_template = !!frm._bvr_is_admin_template;
		let $resolution_notes = $overlay.find("[data-field='resolution_notes']");
		let row_values = {
			action_item: action_item,
			responsible: $emp_wrapper.data("value") || "",
			priority: $overlay.find("[data-field='priority']").val() || "Medium",
			tat: parse_tat($overlay.find("[data-field='tat']").val() || ""),
			status: $overlay.find("[data-field='status']").val() || "Open",
			resolution_notes: $resolution_notes.length ? ($resolution_notes.val() || "") : (item.resolution_notes || ""),
		};
		if (is_add) {
			if (is_admin_template) {
				row_values.stage_2_tat = parse_tat($overlay.find("[data-field='stage_2_tat']").val() || "");
				row_values.stage_3_tat = parse_tat($overlay.find("[data-field='stage_3_tat']").val() || "");
				row_values.stage_4_tat = parse_tat($overlay.find("[data-field='stage_4_tat']").val() || "");
			}
			frm.add_child("action_items", row_values);
		} else {
			Object.keys(row_values).forEach(function (key) {
				frm.doc.action_items[idx][key] = row_values[key];
			});
		}
		frm.refresh_field("action_items");
		frm.dirty();
		close_modal();
		if (frm.doc.template) {
			render_checklist(frm, frm.doc.template);
		}
	});

	$overlay.find("[data-field='action_item']").focus();
}

function bvr_autogrow(element) {
	if (!element || element.tagName !== "TEXTAREA") return;
	element.style.height = "auto";
	element.style.height = Math.min(element.scrollHeight + 2, 260) + "px";
}

function bvr_checklist_department_name(department) {
	let value = (department || "").toString().trim();
	if (value.toLowerCase() === "administration") return "admin";
	return value;
}

function bvr_get_current_employee(frm) {
	if (frm._bvr_current_employee !== undefined) return Promise.resolve(frm._bvr_current_employee);
	return frappe.db.get_value("Employee", { user_id: frappe.session.user }, "name").then((r) => {
		frm._bvr_current_employee = (r && r.message && r.message.name) || null;
		return frm._bvr_current_employee;
	});
}

function render_checklist(frm, template) {
	const $cw = frm.fields_dict.checklist && frm.fields_dict.checklist.$wrapper;
	if ($cw) $cw.html('<p class="text-muted" style="padding:16px;">Loading checklist...</p>');
	bvr_get_current_employee(frm).then((current_emp) => {
	frm._bvr_can_edit_bm_remark = !!(current_emp && frm.doc.branch_head && current_emp === frm.doc.branch_head) || frappe.session.user === "Administrator";
	frm._bvr_is_visitor_user = !!(current_emp && frm.doc.visited_by && current_emp === frm.doc.visited_by);
	frappe.call({
		method: "sahayog.branch_visit_review.api.get_employee_list",
		callback: async function (emp_r) {
			let employees = emp_r.message || [];
			let employee_options = "";
			employees.forEach(function (emp) {
				let label = emp.employee_name ? emp.employee_name + "(" + emp.name + ")" : emp.name;
				employee_options += "<option value='" + emp.name + "'>" + label + "</option>";
			});

			const render_with_items = async function (all_items, tpl_dept) {
				let is_admin_template = (tpl_dept === "Administration" || tpl_dept === "Admin");
				frm._bvr_is_admin_template = is_admin_template;
				let checklist_html = "";
				let branch_checklist_html = "";
				let show_bm_input = (frm.doc.status || "Draft") !== "Draft";
				// Rows with no observation/remark stay red once the record is
				// more than 7 days old.
				let creation_date = (frm.doc.creation || "").toString().split(" ")[0];
				let days_since_creation = creation_date
					? frappe.datetime.get_diff(frappe.datetime.nowdate(), creation_date)
					: 0;
				let is_overdue_checklist = days_since_creation > 7;
				// Shade gets stronger as the number of overdue days grows
				// (light red after 7 days, deepest red at 35+ days).
				let overdue_shade_style = function (days) {
					let overdue_days = Math.max(days - 7, 0);
					let ratio = Math.min(overdue_days / 28, 1);
					let mix = function (a, b) {
						return Math.round(a + (b - a) * ratio);
					};
					let bg = "rgb(" + mix(254, 253) + "," + mix(243, 162) + "," + mix(242, 155) + ")";
					let fg = "rgb(" + mix(180, 145) + "," + mix(35, 13) + "," + mix(24, 20) + ")";
					return " style='--bvr-overdue-bg: " + bg + "; --bvr-overdue-fg: " + fg + ";'";
				};
				let has_observation_or_remark = function (response_row) {
					if (!response_row) return false;
					return ["observation", "admin_input", "review"].some(function (field) {
						return ((response_row[field] || "") + "").trim() !== "";
					});
				};


					let has_branch_items = all_items.some(function (row) {
						let f = (row.for || "").toString().trim().toLowerCase();
						return f.indexOf("branch") !== -1;
					});
					let show_branch_tab_flag = (frm.doc.branch_is === "Existing" && (frm.doc.visited_by || has_branch_items));

					function raise_ticket_cell_html(parameter_name) {
						let param = (parameter_name || "").toString().trim();
						let linked = param
							? (frm.doc.action_items || []).find(function (a) {
									return a.sahayog_ticket && (a.action_item || "").toString().trim() === param;
								})
							: null;
						if (!linked) {
							return "<span class='raise-ticket' title='Raise ticket' style='cursor:pointer;color:#5e64ff;font-size:12px;white-space:nowrap;'>&#9998; Raise Ticket</span>";
						}
						let tlink = frappe.utils.get_form_link
							? frappe.utils.get_form_link("Sahayog Ticket", linked.sahayog_ticket)
							: "/app/sahayog-ticket/" + encodeURIComponent(linked.sahayog_ticket);
						let status_suffix = linked.status ? " (" + bvr_escape(linked.status) + ")" : "";
						return "<a class='raise-ticket-link' data-ticket='" + bvr_escape(linked.sahayog_ticket) + "' href='" + tlink + "' target='_blank' title='Sahayog Ticket' style='white-space:nowrap;'>" + bvr_escape(linked.sahayog_ticket) + status_suffix + "</a>";
					}

					function build_checklist_section(items_subset, is_branch_tab) {
						let html = "";
						if (!items_subset || items_subset.length === 0) return html;
						let grouped = { "Checklist": items_subset.slice() };
						let sr = 1;
						Object.keys(grouped).forEach(function (cat) {
							let safe_cat = cat.replace(/[^a-zA-Z0-9]/g, "_");
							let category_filled = 0;
							grouped[cat].forEach(function (row) {
								let saved_row = frm.doc.responses
									? frm.doc.responses.find(function (r) { return r.parameter_name === row.parameter_name; })
									: null;
								if (
									saved_row &&
									["response", "observation", "admin_input", "review"].some(function (field) {
										return ((saved_row[field] || "") + "").trim() !== "";
									})
								) {
									category_filled++;
								}
							});
							let category_count_label = category_filled + "/" + grouped[cat].length;
							let category_title = is_branch_tab
								? "BM Checklist <span style='color:#98a2b3;font-weight:600;'>›</span> " + cat
								: cat;
							html += "<div class='category-header'><h5 class='bvr-category-collapse' style='cursor:pointer;display:flex;align-items:center;gap:6px;'><span class='bvr-cat-caret' style='font-size:11px;line-height:1;'>&#9662;</span>" + category_title + " <span class='bvr-category-count' style='font-size:11px;font-weight:700;color:#5e64ff;margin-left:6px;'>(" + category_count_label + ")</span></h5><button class='bvr-btn-add add-category-row' data-category='" + safe_cat + "' title='Add new row'>+</button></div>";
							let checklist_label = (bvr_checklist_department_name(frm.doc.department) ? bvr_checklist_department_name(frm.doc.department) + " Observation" : "Observation");
							let checklist_remark_label = (bvr_checklist_department_name(frm.doc.department) ? bvr_checklist_department_name(frm.doc.department) + " Remark" : "Remark");
							if (is_branch_tab) checklist_remark_label = "Administration Remark";
							let thead = "<thead><tr><th style='width:50px;'>Sr</th><th>Evaluation Parameter / Question</th>";
							if (is_branch_tab) {
								thead += "<th style='width:180px;'>BM Observation</th><th style='width:200px; text-align:center;'>BM Remark</th>";
								// thead += "<th style='width:240px;'>" + bvr_escape(checklist_remark_label) + "</th>"; // Administration Remark column commented out
							} else {
								thead += "<th style='width:240px;'>" + bvr_escape(checklist_label) + "</th><th style='width:240px;'>" + bvr_escape(checklist_remark_label) + "</th>";
								// if (show_bm_input) {
								// 	thead += "<th style='width:180px;'>BM Observation</th>"; // BM Observation column hidden
								// }
								thead += "<th style='width:200px; text-align:center;'>BM Remark</th>";
							}
							thead += "<th style='width:180px; text-align:center;'>Raise Ticket</th><th style='width:36px;'></th></tr></thead>";
							html += "<table class='category-table' data-category='" + safe_cat + "'>" + thead + "<tbody>";
							grouped[cat].forEach(function (row) {
								let i = row._idx;
								let saved = frm.doc.responses ? frm.doc.responses.find(function (r) { return r.parameter_name === row.parameter_name; }) : null;
								let saved_val = saved ? saved.response : "";
								let response_html = "";
								if (row.response_type === "Rating (1 to 5)") {
									response_html = '<span class="rating-stars" data-parameter="' + i + '">';
									for (let s = 1; s <= 5; s++) {
										let color = (saved_val && s <= parseInt(saved_val)) ? "gold" : "gray";
										response_html += '<span class="star" data-value="' + s + '" style="cursor:pointer;font-size:20px;color:' + color + ';">&#9733;</span>';
									}
									response_html += '</span>';
								} else if (row.response_type === "Yes / No") {
									let yes_checked = saved_val === "Yes" ? "checked" : "";
									let no_checked = saved_val === "No" ? "checked" : "";
									response_html = '<span class="yesno-group" data-parameter="' + i + '">';
									response_html += '<label style="margin-right:10px;"><input type="radio" name="yesno_' + i + '" value="Yes" ' + yes_checked + '> Yes</label>';
									response_html += '<label><input type="radio" name="yesno_' + i + '" value="No" ' + no_checked + '> No</label>';
									response_html += '</span>';
								} else if (row.response_type === "Multiple Select") {
									let ms_opts = ["Good", "Excellent", "Average", "Needs Improvement"];
									response_html = '<select class="form-control multiple-select-input" data-parameter="' + i + '">';
									response_html += '<option value="">Select Option</option>';
									ms_opts.forEach(function (opt) {
										let selected = (saved_val && saved_val.toLowerCase() === opt.toLowerCase()) ? "selected" : "";
										response_html += '<option value="' + opt + '" ' + selected + '>' + opt + '</option>';
									});
									response_html += '</select>';
								} else {
									response_html = '<textarea rows="1" class="form-control bvr-comment-box observation-input" data-parameter="' + i + '" placeholder="Enter the text">' + bvr_escape(saved_val || "") + '</textarea>';
								}
								let saved_review = saved ? (saved.review || saved.observation || "") : "";
								let can_edit_bm_remark = !!frm._bvr_can_edit_bm_remark;
								let review_cell_html = "";
								if (can_edit_bm_remark) {
									if (saved_review) {
										review_cell_html = '<textarea rows="1" class="form-control bvr-comment-box review-input" data-parameter="' + i + '" placeholder="Enter review">' + bvr_escape(saved_review) + '</textarea>';
									} else {
										review_cell_html = '<button type="button" class="bvr-btn-add-review" data-parameter="' + i + '" title="Add review">+</button>';
									}
								} else {
									review_cell_html = '<span class="review-readonly">' + bvr_escape(saved_review || "-") + '</span>';
								}
								let is_admin_user = (frappe.session.user === "Administrator") || frappe.user.has_role("System Manager") || is_admin_template;
								let saved_admin_input = saved ? (saved.admin_input || "") : "";
								let admin_input_html = is_admin_user
									? '<textarea rows="1" class="form-control bvr-comment-box admin-input" data-parameter="' + i + '" placeholder="Enter BM input">' + bvr_escape(saved_admin_input) + '</textarea>'
									: '<span class="admin-input-readonly">' + bvr_escape(saved_admin_input || "-") + '</span>';
								let observation_remark_html = '<textarea rows="1" class="form-control bvr-comment-box observation-remark-input" data-parameter="' + i + '" data-parameter-name="' + bvr_escape(row.parameter_name || "") + '" data-category="' + bvr_escape(row.category || "") + '" placeholder="Enter remark">' + bvr_escape(saved ? (saved.observation || "") : "") + '</textarea>';
								let row_overdue = is_overdue_checklist && !has_observation_or_remark(saved);
								html += "<tr" + (row_overdue ? " class='bvr-row-overdue'" + overdue_shade_style(days_since_creation) : "") + "><td>" + sr + "</td><td>" + (row.parameter_name || "") + "</td>";
								if (is_branch_tab) {
									html += "<td>" + admin_input_html + "</td><td class='review-cell' style='text-align:center;width:200px;'>" + review_cell_html + "</td>";
									// html += "<td>" + observation_remark_html + "</td>"; // Administration Remark column commented out
								} else {
									html += "<td>" + response_html + "</td><td>" + observation_remark_html + "</td>";
									// if (show_bm_input) {
									// 	html += "<td>" + admin_input_html + "</td>"; // BM Observation column hidden
									// }
									html += "<td class='review-cell' style='text-align:center;width:200px;'>" + review_cell_html + "</td>";
								}
								html += "<td class='raise-ticket-cell' style='text-align:center;width:180px;white-space:nowrap;'>" + raise_ticket_cell_html(row.parameter_name) + "</td><td style='width:36px;'></td></tr>";
								sr++;
							});
							html += "</tbody></table>";
						});
						return html;
					}

			if (all_items.length > 0) {
				all_items.forEach(function (row, i) { row._idx = i; });

				let visitor_items = all_items.slice();
				let branch_items = [];

				checklist_html = build_checklist_section(visitor_items, false);
				branch_checklist_html = build_checklist_section(branch_items, true);

				if (frm.doc.responses && frm.doc.responses.length > 0) {
					let custom_items = [];
					frm.doc.responses.forEach(function (resp) {
						let exists = all_items.find(function (t) { return t.parameter_name === resp.parameter_name; });
						if (!exists) custom_items.push(resp);
					});
					if (custom_items.length > 0) {
						// append additional/custom items to visitor checklist
						let sr = visitor_items.length + 1;
						checklist_html += "<div class='category-header'><h5>Additional Items</h5></div>";
						let additional_thead = "<table><thead><tr><th style='width:50px;'>Sr</th><th>Evaluation Parameter / Question</th><th style='width:240px;'>" + bvr_escape(bvr_checklist_department_name(frm.doc.department) ? bvr_checklist_department_name(frm.doc.department) + " Observation" : "Observation") + "</th><th style='width:240px;'>" + bvr_escape(bvr_checklist_department_name(frm.doc.department) ? bvr_checklist_department_name(frm.doc.department) + " Remark" : "Remark") + "</th>";
						if (show_bm_input) {
							additional_thead += "<th style='width:180px;'>BM Observation</th>";
						}
						additional_thead += "<th style='width:200px; text-align:center;'>BM Remark</th><th style='width:180px; text-align:center;'>Raise Ticket</th><th style='width:36px;'></th></tr></thead><tbody>";
						checklist_html += additional_thead;
						custom_items.forEach(function (resp) {
							let custom_i = all_items.length;
							let response_html = '<textarea rows="1" class="form-control bvr-comment-box observation-input" data-parameter="' + custom_i + '" placeholder="Enter the text">' + bvr_escape(resp.response || "") + '</textarea>';
							let saved_review = resp.review || resp.observation || "";
							let can_edit_bm_remark = !!frm._bvr_can_edit_bm_remark;
							let review_cell_html = "";
							if (can_edit_bm_remark) {
								if (saved_review) {
									review_cell_html = '<textarea rows="1" class="form-control bvr-comment-box review-input" data-parameter="' + custom_i + '" placeholder="Enter review">' + bvr_escape(saved_review) + '</textarea>';
								} else {
									review_cell_html = '<button type="button" class="bvr-btn-add-review" data-parameter="' + custom_i + '" title="Add review">+</button>';
								}
							} else {
								review_cell_html = '<span class="review-readonly">' + bvr_escape(saved_review || "-") + '</span>';
							}
							let is_admin_user = (frappe.session.user === "Administrator") || frappe.user.has_role("System Manager") || (frm._bvr_is_admin_template);
							let saved_admin_input = resp.admin_input || "";
							let admin_input_html = is_admin_user
								? '<textarea rows="1" class="form-control bvr-comment-box admin-input" data-parameter="' + custom_i + '" placeholder="Enter BM input">' + bvr_escape(saved_admin_input) + '</textarea>'
								: '<span class="admin-input-readonly">' + bvr_escape(saved_admin_input || "-") + '</span>';
							let observation_remark_html = '<textarea rows="1" class="form-control bvr-comment-box observation-remark-input" data-parameter="' + custom_i + '" data-parameter-name="' + bvr_escape(resp.parameter_name || "") + '" data-category="' + bvr_escape(resp.category || "") + '" placeholder="Enter remark">' + bvr_escape(resp.observation || "") + '</textarea>';
							let custom_overdue = is_overdue_checklist && !has_observation_or_remark(resp);
							checklist_html += "<tr" + (custom_overdue ? " class='bvr-row-overdue'" + overdue_shade_style(days_since_creation) : "") + "><td>" + sr + "</td><td>" + (resp.parameter_name || "") + "</td><td>" + response_html + "</td><td>" + observation_remark_html + "</td>";
							if (show_bm_input) {
								checklist_html += "<td>" + admin_input_html + "</td>";
							}
							checklist_html += "<td class='review-cell' style='text-align:center;width:200px;'>" + review_cell_html + "</td><td class='raise-ticket-cell' style='text-align:center;width:180px;white-space:nowrap;'>" + raise_ticket_cell_html(resp.parameter_name) + "</td><td style='width:36px;'></td></tr>";
							sr++;
							all_items.push(resp);
						});
						checklist_html += "</tbody></table>";
					}
				}
			}

			let format_tat = function (val) {
				let d = val || "";
				if (d && /^\d{4}-\d{2}-\d{2}$/.test(d)) {
					let p = d.split("-");
					return p[2] + "/" + p[1] + "/" + p[0];
				}
				return d;
			};

			let action_head = "<table class='action-items-table'><thead><tr><th style='width:40px;'>No.</th><th>Ticket</th><th>Responsible</th><th style='width:100px;'>Priority</th>";
			if (is_admin_template) {
				action_head += "<th style='width:130px;'>TAT Date</th>";
			} else {
				action_head += "<th style='width:130px;'>Target Date</th>";
			}
			action_head += "<th style='width:110px;'>Status</th><th>Resolution Notes</th><th style='width:140px;'>Ticket</th><th style='width:40px;'></th></tr></thead><tbody>";
			let action_html = action_head;
			if (frm.doc.action_items && frm.doc.action_items.length > 0) {
				frm.doc.action_items.forEach(function (item, i) {
					let owner_display = item.responsible || "";
					if (item.responsible) {
						let emp = employees.find(function (e) { return e.name === item.responsible; });
						if (emp && emp.employee_name) owner_display = emp.employee_name + "(" + emp.name + ")";
					}
					let action_display = item.action_item || "<span style='color:#8a93a5;'>Click to add details&hellip;</span>";
					let ticket_display = "";
					if (item.sahayog_ticket) {
						let tlink = frappe.utils.get_form_link
							? frappe.utils.get_form_link("Sahayog Ticket", item.sahayog_ticket)
							: "/app/sahayog-ticket/" + encodeURIComponent(item.sahayog_ticket);
						ticket_display = "<a href='" + tlink + "' target='_blank'>" + bvr_escape(item.sahayog_ticket) + "</a>";
					}
					let tat_cell = item.tat || "";
					if (is_admin_template) {
						let today = frappe.datetime.get_today();
						let stage_dates = [item.tat, item.stage_2_tat, item.stage_3_tat, item.stage_4_tat];
						let active_idx = 0;
						for (let si = 0; si < stage_dates.length; si++) {
							let d = stage_dates[si];
							if (d && d < today) {
								active_idx = Math.min(si + 1, stage_dates.length - 1);
							} else {
								active_idx = si;
								break;
							}
						}
						tat_cell = stage_dates[active_idx] || "";
					}
					action_html += "<tr class='action-row-edit' data-idx='" + i + "' title='Click to edit'><td>" + (i + 1) + "</td><td>" + action_display + "</td><td><div class='employee-search-wrapper' data-value='" + (item.responsible || "") + "'><input type='text' class='form-control employee-search-input' placeholder='Search employee' value='" + owner_display + "'><div class='employee-dropdown' style='display:none;'></div></div></td><td>" + (item.priority || "") + "</td>";
					action_html += "<td>" + bvr_escape(format_tat(tat_cell)) + "</td>";
					action_html += "<td>" + (item.status || "") + "</td><td>" + (item.resolution_notes || "") + "</td><td>" + ticket_display + "</td><td style='text-align:center;'><button class='bvr-btn-remove remove-action-row' title='Remove row'>&times;</button></td></tr>";
				});
			}
			let action_count = (frm.doc.action_items ? frm.doc.action_items.length : 0) + 1;
			let add_colspan = 7;
			action_html += "<tr class='action-row-add' title='Click to add'><td>" + action_count + "</td>";
			action_html += "<td colspan='" + add_colspan + "' style='color:#8a93a5;text-align:center;'>+ Click to add action item</td>";
			action_html += "<td style='text-align:center;'></td>";
			action_html += "</tr>";
			action_html += "</tbody></table>";
			action_html += "<button class='bvr-btn-add bvr-btn-action add-action-row'>+ Add Ticket</button>";

			// Render saved key_strengths as existing rows (only non-empty lines)
			let ks_lines = (frm.doc.key_strengths || "").split("\n").filter(function (l) { return l.trim(); });
			let ks_list_html = "<ol class='ks-numbered-list'>";
			ks_lines.forEach(function (line, ki) {
				let clean_line = line.replace(/^\d+\.\s*/, "").trim();
				ks_list_html += "<li class='ks-list-item'><input type='text' class='form-control ks-item-input' data-index='" + ki + "' placeholder='Enter strength' value='" + bvr_escape(clean_line) + "'><button type='button' class='bvr-btn-remove ks-remove-btn' title='Remove'>&times;</button></li>";
			});
			ks_list_html += "</ol>";
			let leadership_html = "";
			leadership_html += "<div class='leadership-field'>";
			leadership_html += "<div class='category-header'>";
			leadership_html += "<h5>Key Strengths (Top 3)</h5>";
			leadership_html += "<button type='button' class='bvr-btn-add ks-add-btn' title='Add strength' style='font-size:18px;line-height:1;padding:0 8px;height:26px;'>+</button>";
			leadership_html += "</div>";
			leadership_html += "<div class='ks-list-view'>" + ks_list_html + "</div>";
			leadership_html += "</div>";
			leadership_html += "<div class='leadership-field'><div class='category-header'><h5>Areas Requiring Attention (Top 3)</h5></div><textarea class='form-control leadership-input' data-field='areas_requiring_attention' rows='4' placeholder='Enter areas requiring attention'>" + (frm.doc.areas_requiring_attention || "") + "</textarea></div>";
			leadership_html += "<div class='leadership-field'><div class='category-header'><h5>Leadership Remarks</h5></div><textarea class='form-control leadership-input' data-field='leadership_remarks' rows='4' placeholder='Enter leadership remarks'>" + (frm.doc.leadership_remarks || "") + "</textarea></div>";

			let active_tab = "review";
			let $cw = frm.fields_dict.checklist.$wrapper;
			if ($cw.find(".tab-content-action").is(":visible")) {
				active_tab = "action";
			} else if ($cw.find(".tab-content-leadership").is(":visible")) {
				active_tab = "leadership";
			}

			let overall_field = frm.get_field("overall_assessment");
			let overall_options = [];
			if (overall_field && overall_field.df.options) {
				overall_options = overall_field.df.options.split("\n").filter(function (opt) { return opt; });
			}
			if (!overall_options.length) {
				overall_options = ["Excellent", "Good", "Average", "Satisfactory", "Needs Improvement"];
			}
			let overall_display = active_tab === "leadership" ? "inline-flex" : "none";
			let overall_html = "<span class='bvr-overall-badge' style='display:" + overall_display + ";'>Overall Assessment: <select class='bvr-overall-select'>";
			overall_html += "<option value=''" + (frm.doc.overall_assessment ? "" : " selected") + ">&mdash;</option>";
			overall_options.forEach(function (opt) {
				overall_html += "<option value='" + opt + "'" + (frm.doc.overall_assessment === opt ? " selected" : "") + ">" + opt + "</option>";
			});
			overall_html += "</select></span>";

			let li_active = {
				review: active_tab === "review" ? "active" : "",
				action: active_tab === "action" ? "active" : "",
				leadership: active_tab === "leadership" ? "active" : "",
			};

			let checklist_department = (frm.doc.department || "").toString().trim().toLowerCase();
			let is_admin_dept = checklist_department === "admin" || checklist_department === "administration";
			if (is_admin_dept) active_tab = "review";
			let review_tab_label = "Review Checklist";
			let has_branch_checklist = (frm.doc.branch_is === "Existing" && (frm.doc.visited_by || has_branch_items));
			let show_branch_tab = false; // Branch Checklist tab hidden for all checklists.
			if (has_branch_checklist) {
				review_tab_label = "Visiter checklist";
			}
			let review_tab_content = checklist_html;
			if (has_branch_checklist && branch_checklist_html) {
				review_tab_content += branch_checklist_html;
			}

			let tabs_html = "<div class='bvr-tabs" + (is_admin_dept && !show_branch_tab ? " bvr-single-tab" : "") + "'><div class='bvr-tab-bar'><ul class='nav nav-tabs'>";
			tabs_html += "<li class='" + li_active.review + "'><a class='tab-review' style='cursor:pointer;'>" + review_tab_label + "</a></li>";
			if (show_branch_tab) {
				tabs_html += "<li><a class='tab-branch' style='cursor:pointer;'>Branch Checklist</a></li>";
			}
			if (!is_admin_dept) {
				tabs_html += "<li class='" + li_active.action + "'><a class='tab-action' style='cursor:pointer;'>Tickets</a></li>";
				tabs_html += "<li class='" + li_active.leadership + "'><a class='tab-leadership' style='cursor:pointer;'>Leadership Assessment</a></li>";
			}
			tabs_html += "</ul>" + (is_admin_dept ? "" : overall_html) + "</div>";
			tabs_html += "<div class='tab-content-review' style='display:" + (active_tab === "review" ? "block" : "none") + ";'>" + review_tab_content + "</div>";
			if (show_branch_tab) {
				tabs_html += "<div class='tab-content-branch' style='display:none;'>" + (branch_checklist_html || "<div style='padding:12px;color:#6c7680;'>No items</div>") + "</div>";
			}
			if (!is_admin_dept) {
				tabs_html += "<div class='tab-content-action' style='display:" + (active_tab === "action" ? "block" : "none") + ";'>" + action_html + "</div>";
				tabs_html += "<div class='tab-content-leadership' style='display:" + (active_tab === "leadership" ? "block" : "none") + ";'>" + leadership_html + "</div></div>";
			} else {
				tabs_html += "</div>";
			}

			frm.fields_dict.checklist.$wrapper.html(tabs_html);

			// Show actual Sahayog Ticket status in brackets after the ticket ID.
			frm.fields_dict.checklist.$wrapper.find(".raise-ticket-link").each(function () {
				let $link = $(this);
				let ticket_name = $link.attr("data-ticket");
				if (!ticket_name) return;
				frappe.db.get_value("Sahayog Ticket", ticket_name, "status").then((r) => {
					let ticket_status = r && r.message && r.message.status;
					if (ticket_status) {
						$link.text(ticket_name + " (" + ticket_status + ")");
					}
				});
			});

			if (show_branch_tab && frm.doc.visited_by) {
				// verify visited_by has department; if not, revert to default
				frappe.db.get_value("Employee", frm.doc.visited_by, "department").then((d) => {
					const has_dept = d && d.message && d.message.department;
					if (!has_dept) {
						frm.fields_dict.checklist.$wrapper.find(".tab-branch").parent().remove();
						frm.fields_dict.checklist.$wrapper.find(".tab-content-branch").remove();
						frm.fields_dict.checklist.$wrapper.find(".tab-review").text("Review Checklist");
					}
				});
			}

			let style = `<style>
				.bvr-tabs .bvr-tab-bar { display: flex; align-items: center; justify-content: space-between; width: 100%; box-sizing: border-box; border-bottom: 2px solid #e2e8f0; margin-bottom: 16px; background: #f8f9fb; border-radius: 8px 8px 0 0; padding: 4px 8px 0 4px; }
				.bvr-tabs.bvr-single-tab .bvr-tab-bar { display: none !important; }
				.bvr-tabs .bvr-tab-bar .nav-tabs { border-bottom: none; margin-bottom: 0; background: transparent; border-radius: 0; padding: 0; display: inline-flex; gap: 2px; }
				.bvr-tabs .bvr-overall-badge { display: inline-flex; align-items: center; gap: 6px; font-size: 12px; font-weight: 600; color: #4a5568; background: #fff; border: 1px solid #e2e8f0; border-radius: 20px; padding: 5px 14px; white-space: nowrap; box-shadow: 0 1px 2px rgba(0,0,0,0.05); }
				.bvr-tabs .bvr-overall-select { border: none; background: transparent; color: #5e64ff; font-size: 12px; font-weight: 700; cursor: pointer; outline: none; padding: 0; margin: 0; }
				.bvr-tabs .tab-content-review { width: 100%; }
				.bvr-tabs .nav-tabs > li > a { border: none; color: #6c7680; font-weight: 600; padding: 10px 20px; border-radius: 6px 6px 0 0; border-bottom: 2px solid transparent; margin-bottom: -2px; transition: all 0.2s; font-size: 13px; background: transparent; }
				.bvr-tabs .nav-tabs > li.active > a, .bvr-tabs .nav-tabs > li > a:hover { border: none; color: #16181d; border-bottom: 2px solid #5e64ff; background: #fff; border-radius: 6px 6px 0 0; }
				.bvr-tabs .category-header { background: linear-gradient(135deg, #f0f2ff 0%, #e8ebff 100%); padding: 10px 14px; border-radius: 8px; margin: 14px 0 8px 0; display: flex; align-items: center; justify-content: space-between; border-left: 4px solid #5e64ff; box-sizing: border-box; }
				.bvr-tabs .category-header + table, .bvr-tabs .category-header + .category-table { width: 100%; }
				.bvr-tabs .category-header h5 { margin: 0; font-size: 13px; font-weight: 700; color: #16181d; letter-spacing: 0.3px; }
				.bvr-tabs .category-header .bvr-btn-add { background: #5e64ff; color: #fff; border: none; border-radius: 50%; width: 24px; height: 24px; font-size: 16px; line-height: 22px; text-align: center; cursor: pointer; padding: 0; transition: all 0.2s; box-shadow: 0 2px 4px rgba(94,100,255,0.3); flex-shrink: 0; }
				.bvr-tabs .category-header .bvr-btn-add:hover { background: #4c53d0; transform: scale(1.1); box-shadow: 0 3px 8px rgba(94,100,255,0.4); }
				.bvr-tabs .category-header .bvr-btn-add:active { transform: scale(0.95); }
				.bvr-tabs table { width: 100%; border-collapse: separate; border-spacing: 0; border-radius: 8px; border: 1px solid #e2e8f0; margin-bottom: 8px; box-shadow: 0 1px 3px rgba(0,0,0,0.04); }
				.bvr-tabs table thead th:first-child { border-top-left-radius: 7px; }
				.bvr-tabs table thead th:last-child { border-top-right-radius: 7px; }
				.bvr-tabs table tbody tr:last-child td:first-child { border-bottom-left-radius: 7px; }
				.bvr-tabs table tbody tr:last-child td:last-child { border-bottom-right-radius: 7px; }
				.bvr-tabs table thead th { background: #f1f3f9; color: #4a5568; font-weight: 700; font-size: 11px; text-transform: uppercase; letter-spacing: 0.6px; padding: 9px 12px; border-bottom: 2px solid #e2e8f0; white-space: nowrap; }
				.bvr-tabs table tbody td { padding: 8px 12px; border-bottom: 1px solid #edf0f4; vertical-align: middle; font-size: 13px; }
				.bvr-tabs table tbody tr:last-child td { border-bottom: none; }
				.bvr-tabs table tbody tr { transition: background 0.15s; }
				.bvr-tabs table tbody tr:hover { background: #f5f6ff; }
				.bvr-tabs table tbody tr.bvr-row-overdue td { background: var(--bvr-overdue-bg, #fde8e8) !important; color: var(--bvr-overdue-fg, #b42318); }
				.bvr-tabs table tbody tr.bvr-row-overdue td textarea.form-control { border-color: var(--bvr-overdue-fg, #f04438); }
				.bvr-tabs table tbody tr.action-row-edit { cursor: pointer; }
				.bvr-tabs table tbody tr.action-row-edit:hover td { background: #f0f1ff; }
				.bvr-tabs table tbody tr.action-row-add { cursor: pointer; }
				.bvr-tabs table tbody tr.action-row-add:hover td { background: #f0f1ff; }
				.bvr-tabs .rating-stars .star { display: inline-block; font-size: 22px; transition: all 0.15s; margin: 0 1px; }
				.bvr-tabs .rating-stars .star:hover { transform: scale(1.3); }
				.bvr-tabs .yesno-group label { display: inline-flex; align-items: center; gap: 4px; cursor: pointer; padding: 5px 14px; border-radius: 20px; font-size: 12px; font-weight: 600; transition: all 0.2s; margin-right: 6px; border: 1px solid #e2e8f0; background: #fff; }
				.bvr-tabs .yesno-group label:hover { border-color: #5e64ff; background: #f5f6ff; }
				.bvr-tabs .yesno-group input[type='radio'] { accent-color: #5e64ff; }
				.bvr-tabs .employee-search-wrapper { position: relative; min-width: 170px; }
				.bvr-tabs .employee-search-input { width: 100%; }
				.bvr-tabs .employee-dropdown { position: absolute; top: 100%; left: 0; right: 0; z-index: 300; background: #fff; border: 1px solid #e2e8f0; border-radius: 8px; box-shadow: 0 6px 20px rgba(0,0,0,0.12); max-height: 200px; overflow-y: auto; margin-top: 2px; }
				.bvr-tabs .employee-dropdown .employee-option { padding: 8px 12px; cursor: pointer; font-size: 12px; border-bottom: 1px solid #f5f5f5; transition: background 0.15s; }
				.bvr-tabs .employee-dropdown .employee-option:last-child { border-bottom: none; }
				.bvr-tabs .employee-dropdown .employee-option:hover { background: #f0f1ff; color: #5e64ff; }
				.bvr-tabs .bvr-btn-add { background: #5e64ff; color: #fff; border: none; border-radius: 8px; padding: 8px 18px; font-weight: 600; font-size: 12px; cursor: pointer; transition: all 0.2s; box-shadow: 0 2px 6px rgba(94,100,255,0.3); letter-spacing: 0.3px; }
				.bvr-tabs .bvr-btn-add:hover { background: #4c53d0; transform: translateY(-1px); box-shadow: 0 4px 10px rgba(94,100,255,0.4); }
				.bvr-tabs .bvr-btn-add:active { transform: translateY(0); }
				.bvr-tabs .bvr-btn-action { margin-top: 10px; }
				.bvr-tabs .bvr-btn-remove { background: transparent; color: #e74c3c; border: none; border-radius: 50%; width: 24px; height: 24px; font-size: 18px; line-height: 22px; text-align: center; cursor: pointer; padding: 0; transition: all 0.2s; }
				.bvr-tabs .bvr-btn-remove:hover { background: #fdecea; color: #c0392b; transform: scale(1.15); }
				.bvr-tabs .bvr-btn-add-review { background: transparent; color: #5e64ff; border: 1px dashed #5e64ff; border-radius: 50%; width: 26px; height: 26px; font-size: 16px; line-height: 24px; text-align: center; cursor: pointer; padding: 0; transition: all 0.2s; display: inline-block; }
				.bvr-tabs .bvr-btn-add-review:hover { background: #5e64ff; color: #fff; }
				.bvr-tabs .review-input { width: 100%; }
				.bvr-tabs select.form-control, .bvr-tabs input.form-control, .bvr-tabs textarea.form-control { border-radius: 6px; border-color: #e2e8f0; font-size: 12px; padding: 6px 10px; height: auto; transition: border-color 0.2s, box-shadow 0.2s, width 0.15s, height 0.15s; }
				.bvr-tabs textarea.bvr-comment-box { display: block; width: 100%; min-height: 30px; line-height: 1.4; resize: both; overflow: auto; white-space: pre-wrap; }
				.bvr-tabs table tbody td input.form-control.bvr-input-expanded, .bvr-tabs table tbody td textarea.form-control.bvr-input-expanded { position: relative; z-index: 10; width: 340px; max-width: 60vw; background: #fff; border-color: #5e64ff; box-shadow: 0 8px 24px rgba(15, 23, 42, 0.18); }
				.bvr-tabs table tbody td input.form-control.bvr-input-expanded { height: 72px; }
				.bvr-tabs select.form-control:focus, .bvr-tabs input.form-control:focus { border-color: #5e64ff; box-shadow: 0 0 0 3px rgba(94,100,255,0.12); }
				.bvr-tabs .tab-content-action { background: #fff; border: 1px solid #e2e8f0; border-radius: 0 0 8px 8px; padding: 12px; }
				.bvr-tabs .tab-content-leadership { background: #fff; border: 1px solid #e2e8f0; border-radius: 0 0 8px 8px; padding: 4px 0; width: 100%; }
				.bvr-tabs .leadership-field { margin-bottom: 16px; max-width: 760px; }
				.bvr-tabs .leadership-field:last-child { margin-bottom: 0; }
				.bvr-tabs .leadership-field .category-header { margin: 0; border-radius: 8px 8px 0 0; }
				.bvr-tabs .leadership-field textarea { width: 100%; border: 1px solid #e2e8f0; border-top: none; border-radius: 0 0 8px 8px; padding: 10px 12px; font-size: 13px; resize: both; background: #fff; transition: border-color 0.2s, box-shadow 0.2s; box-sizing: border-box; }
				.bvr-tabs .leadership-field textarea:focus { border-color: #5e64ff; box-shadow: 0 0 0 3px rgba(94,100,255,0.12); outline: none; }
				.bvr-tabs .ks-numbered-list { list-style: decimal; padding: 10px 12px 10px 36px; margin: 0; border: 1px solid #e2e8f0; border-top: none; border-radius: 0 0 8px 8px; background: #fff; box-sizing: border-box; }
				.bvr-tabs .ks-numbered-list li { padding: 5px 0; }
				.bvr-tabs .ks-numbered-list li input { width: 100%; }
				.bvr-tabs .ks-list-item { display: flex; align-items: center; gap: 6px; }
				.bvr-tabs .ks-list-item .ks-item-input { flex: 1; }
				.bvr-tabs .ks-remove-btn { background: transparent; color: #e74c3c; border: none; border-radius: 50%; width: 22px; height: 22px; font-size: 16px; line-height: 20px; text-align: center; cursor: pointer; padding: 0; flex-shrink: 0; transition: all 0.2s; }
				.bvr-tabs .ks-remove-btn:hover { background: #fdecea; color: #c0392b; }
				.bvr-tabs .tab-content-review { padding: 4px 0; }
				.bvr-modal-overlay { position: fixed; top: 0; left: 0; right: 0; bottom: 0; background: rgba(15, 23, 42, 0.45); z-index: 2000; display: flex; align-items: flex-start; justify-content: center; padding: 60px 16px 16px; }
				.bvr-modal { background: #fff; border-radius: 12px; width: 1300px; max-width: 100%; box-shadow: 0 20px 60px rgba(0,0,0,0.25); overflow: hidden; }
				.bvr-modal-header { display: flex; align-items: center; justify-content: space-between; background: linear-gradient(135deg, #f0f2ff 0%, #e8ebff 100%); border-left: 4px solid #5e64ff; padding: 12px 16px; }
				.bvr-modal-header h5 { margin: 0; font-size: 14px; font-weight: 700; color: #16181d; }
				.bvr-modal-close { background: transparent; border: none; font-size: 22px; line-height: 1; color: #6c7680; cursor: pointer; padding: 0 4px; }
				.bvr-modal-close:hover { color: #e74c3c; }
				.bvr-modal-body { padding: 16px; }
				.bvr-modal-field { margin-bottom: 14px; }
				.bvr-modal-field label { display: block; font-size: 12px; font-weight: 600; color: #4a5568; margin-bottom: 5px; }
				.bvr-modal-field .bvr-req { color: #e74c3c; }
				.bvr-modal-input { border-radius: 6px; border: 1px solid #e2e8f0; font-size: 13px; padding: 8px 10px; width: 100%; box-sizing: border-box; }
				.bvr-modal-input:focus { border-color: #5e64ff; box-shadow: 0 0 0 3px rgba(94,100,255,0.12); outline: none; }
				.bvr-modal-grid { display: grid; grid-template-columns: 1fr 1fr 1fr; gap: 12px; }
				.bvr-modal .employee-search-wrapper { position: relative; }
				.bvr-modal .employee-dropdown { position: absolute; top: 100%; left: 0; right: 0; z-index: 2100; background: #fff; border: 1px solid #e2e8f0; border-radius: 8px; box-shadow: 0 6px 20px rgba(0,0,0,0.12); max-height: 200px; overflow-y: auto; margin-top: 2px; }
				.bvr-modal .employee-dropdown .employee-option { padding: 8px 12px; cursor: pointer; font-size: 12px; border-bottom: 1px solid #f5f5f5; }
				.bvr-modal .employee-dropdown .employee-option:hover { background: #f0f1ff; color: #5e64ff; }
				.bvr-modal .employee-dropdown .employee-no-result { padding: 8px 12px; color: #999; font-size: 12px; }
				.bvr-modal-footer { display: flex; justify-content: flex-end; gap: 8px; padding: 12px 16px; border-top: 1px solid #edf0f4; background: #f8f9fb; }
				.bvr-modal-btn { border: none; border-radius: 8px; padding: 8px 18px; font-weight: 600; font-size: 12px; cursor: pointer; letter-spacing: 0.3px; transition: all 0.2s; }
				.bvr-modal-btn-cancel { background: #fff; color: #4a5568; border: 1px solid #e2e8f0; }
				.bvr-modal-btn-cancel:hover { background: #f5f6ff; }
				.bvr-modal-btn-save { background: #5e64ff; color: #fff; box-shadow: 0 2px 6px rgba(94,100,255,0.3); }
				.bvr-modal-btn-save:hover { background: #4c53d0; }
				.bvr-stage-active { border: 2px solid #5e64ff; border-radius: 8px; padding: 6px; animation: bvr-stage-blink 1s ease-in-out infinite; }
				@keyframes bvr-stage-blink { 0%, 100% { box-shadow: 0 0 0 0 rgba(94,100,255,0.6); } 50% { box-shadow: 0 0 0 4px rgba(94,100,255,0.15); } }
			</style>`;
			frm.fields_dict.checklist.$wrapper.find("style").remove();
			frm.fields_dict.checklist.$wrapper.prepend(style);

				let template_items = all_items.slice();

			// Clicking a category title collapses/expands its checklist table.
			frm.fields_dict.checklist.$wrapper
				.off("click.bvr-cat-collapse")
				.on("click.bvr-cat-collapse", ".bvr-category-collapse", function () {
					let $header = $(this).closest(".category-header");
					let $table = $header.next("table.category-table");
					if (!$table.length) return;
					// Use the table's own display (not :visible) so a hidden
					// parent tab doesn't flip the collapse state.
					let will_hide = $table.css("display") !== "none";
					$table.toggle(!will_hide);
					$(this).find(".bvr-cat-caret").html(will_hide ? "&#9656;" : "&#9662;");
				});

			let tab_map = {
				".tab-review": ".tab-content-review",
				".tab-branch": ".tab-content-branch",
				".tab-action": ".tab-content-action",
				".tab-leadership": ".tab-content-leadership",
			};
			Object.keys(tab_map).forEach(function (tab_sel) {
				frm.fields_dict.checklist.$wrapper.find(tab_sel).on("click", function () {
					frm.fields_dict.checklist.$wrapper.find(".nav-tabs li").removeClass("active");
					$(this).parent().addClass("active");
					Object.keys(tab_map).forEach(function (sel) {
						frm.fields_dict.checklist.$wrapper.find(tab_map[sel]).hide();
					});
					frm.fields_dict.checklist.$wrapper.find(tab_map[tab_sel]).show();
					if (tab_sel === ".tab-leadership") {
						frm.fields_dict.checklist.$wrapper.find(".bvr-overall-badge").css("display", "inline-flex");
					} else {
						frm.fields_dict.checklist.$wrapper.find(".bvr-overall-badge").css("display", "none");
					}
				});
			});

			// Expand checklist cell inputs on click/focus (width to the right,
			// height at the bottom); collapse again on blur.
			frm.fields_dict.checklist.$wrapper
				.off("focus.bvr-expand blur.bvr-expand")
				.on("focus.bvr-expand", "table tbody td input.form-control, table tbody td textarea.form-control", function () {
					$(this).addClass("bvr-input-expanded");
					if (this.tagName === "TEXTAREA") bvr_autogrow(this);
				})
				.on("blur.bvr-expand", "table tbody td input.form-control, table tbody td textarea.form-control", function () {
					$(this).removeClass("bvr-input-expanded");
				});

			// Comment-box behaviour: wrap text and grow with content.
			frm.fields_dict.checklist.$wrapper
				.off("input.bvr-autogrow")
				.on("input.bvr-autogrow", "textarea.bvr-comment-box", function () {
					bvr_autogrow(this);
				});

			frm.fields_dict.checklist.$wrapper.find(".leadership-input").on("blur change", function () {
				let field = $(this).data("field");
				frm.set_value(field, $(this).val());
			});

			// Key Strengths: "+" adds a new row
			frm.fields_dict.checklist.$wrapper.off("click.ks-toggle").on("click.ks-toggle", ".ks-add-btn", function () {
				let $ol = $(this).closest(".leadership-field").find(".ks-numbered-list");
				let count = $ol.find(".ks-list-item").length;
				let new_li = "<li class='ks-list-item'><input type='text' class='form-control ks-item-input' data-index='" + count + "' placeholder='Enter strength' value=''><button type='button' class='bvr-btn-remove ks-remove-btn' title='Remove'>&times;</button></li>";
				$ol.append(new_li);
				$ol.find(".ks-list-item:last .ks-item-input").focus();
			});

			// Key Strengths: remove a row
			frm.fields_dict.checklist.$wrapper.off("click.ks-remove").on("click.ks-remove", ".ks-remove-btn", function () {
				$(this).closest(".ks-list-item").remove();
				// re-index
				frm.fields_dict.checklist.$wrapper.find(".ks-list-item .ks-item-input").each(function (ki) {
					$(this).attr("data-index", ki);
				});
				// save with numbering
				let items = [];
				frm.fields_dict.checklist.$wrapper.find(".ks-item-input").each(function () {
					let v = $(this).val().trim().replace(/^\d+\.\s*/, "");
					if (v) items.push(v);
				});
				let numbered = items.map(function(item, idx) { return (idx + 1) + ". " + item; }).join("\n");
				frm.set_value("key_strengths", numbered);
			});

			// Key Strengths list inputs: save on blur with numbering
			frm.fields_dict.checklist.$wrapper.off("blur.ks-list", ".ks-item-input").on("blur.ks-list", ".ks-item-input", function () {
				let items = [];
				frm.fields_dict.checklist.$wrapper.find(".ks-item-input").each(function () {
					let v = $(this).val().trim().replace(/^\d+\.\s*/, "");
					if (v) items.push(v);
				});
				let numbered = items.map(function(item, idx) { return (idx + 1) + ". " + item; }).join("\n");
				frm.set_value("key_strengths", numbered);
			});

			frm.fields_dict.checklist.$wrapper.find(".bvr-overall-select").on("change", function () {
				frm.set_value("overall_assessment", $(this).val());
			});

			frm.fields_dict.checklist.$wrapper.off("click.bvr-add").on("click.bvr-add", ".action-row-add, .add-action-row", function () {
				let base = (frm.doc.creation || "").toString().split(" ")[0] || frappe.datetime.get_today();
				let tat = frappe.datetime.add_days(base, 15);
				let row_vals = { priority: "Medium", status: "Open", tat: tat };
				if (is_admin_template) {
					row_vals.stage_2_tat = frappe.datetime.add_days(tat, 4);
					row_vals.stage_3_tat = frappe.datetime.add_days(row_vals.stage_2_tat, 4);
					row_vals.stage_4_tat = frappe.datetime.add_days(row_vals.stage_3_tat, 4);
				}
				frm.add_child("action_items", row_vals);
				frm.refresh_field("action_items");
				render_checklist(frm, frm.doc.template);
			});

			frm.fields_dict.checklist.$wrapper.off("click.bvr-remove").on("click.bvr-remove", ".remove-action-row", function () {
				let $row = $(this).closest("tr");
				let idx = $row.index();
				if (frm.doc.action_items && frm.doc.action_items[idx]) {
					frm.doc.action_items.splice(idx, 1);
					frm.refresh_field("action_items");
				}
				$row.remove();
			});

			frm.fields_dict.checklist.$wrapper.off("click.bvr-raise-ticket").on("click.bvr-raise-ticket", ".raise-ticket", function (e) {
				e.stopPropagation();
				let $this = $(this);
				let $row = $this.closest("tr");
				let parameter = $row.find(".observation-remark-input").attr("data-parameter-name") || "";
				let action_items = frm.doc.action_items || [];
				let match_idx = action_items.findIndex(function (item) {
					return ((item.action_item || "").trim() === (parameter || "").trim()) && (item.action_item || "").trim();
				});
				if (match_idx > -1) {
					open_action_item_quick_form(frm, match_idx, action_items[match_idx]);
				} else {
					open_action_item_quick_form(frm, null, {
						action_item: parameter || "",
						priority: "Medium",
						status: "Open",
					});
				}
			});

			frm.fields_dict.checklist.$wrapper.off("click.bvr-edit").on("click.bvr-edit", ".action-row-edit", function (e) {
				if ($(e.target).closest(".employee-search-wrapper, .bvr-btn-remove, a").length) {
					return;
				}
				let idx = parseInt($(this).attr("data-idx"), 10);
				let item = frm.doc.action_items ? frm.doc.action_items[idx] : null;
				if (!item) {
					return;
				}
				open_action_item_dialog(frm, idx, item);
			});

			frm.fields_dict.checklist.$wrapper.find(".employee-search-input").on("focus keyup", function () {
				let $wrapper = $(this).closest(".employee-search-wrapper");
				let $dropdown = $wrapper.find(".employee-dropdown");
				let query = $(this).val().toLowerCase();
				let filtered = employees.filter(function (emp) {
					let label = (emp.employee_name ? emp.employee_name + "(" + emp.name + ")" : emp.name).toLowerCase();
					return label.indexOf(query) > -1;
				});
				if (filtered.length > 0) {
					let options_html = "";
					filtered.forEach(function (emp) {
						let label = emp.employee_name ? emp.employee_name + "(" + emp.name + ")" : emp.name;
						options_html += "<div class='employee-option' style='padding:5px 10px;cursor:pointer;' data-name='" + emp.name + "'>" + label + "</div>";
					});
					$dropdown.html(options_html).show();
				} else {
					$dropdown.html("<div style='padding:5px 10px;color:#999;'>No results</div>").show();
				}
			});

			frm.fields_dict.checklist.$wrapper.off("click.bvr-emp").on("click.bvr-emp", ".employee-option", function () {
				let $wrapper = $(this).closest(".employee-search-wrapper");
				let $row = $wrapper.closest("tr");
				let name = $(this).data("name");
				let label = $(this).text();
				$wrapper.find(".employee-search-input").val(label);
				$wrapper.data("value", name);
				$wrapper.find(".employee-dropdown").hide();
				let idx = $row.index();
				if (frm.doc.action_items && frm.doc.action_items[idx]) {
					frm.doc.action_items[idx].responsible = name;
					frm.refresh_field("action_items");
				}
			});

			frm.fields_dict.checklist.$wrapper.off("click.bvr-dd").on("click.bvr-dd", function (e) {
				if (!$(e.target).closest(".employee-search-wrapper").length) {
					frm.fields_dict.checklist.$wrapper.find(".employee-dropdown").hide();
				}
			});

			frm.fields_dict.checklist.$wrapper.find(".employee-search-input").on("blur", function () {
				let $wrapper = $(this).closest(".employee-search-wrapper");
				let val = $(this).val();
				let emp = employees.find(function (e) {
					let label = e.employee_name ? e.employee_name + "(" + e.name + ")" : e.name;
					return label === val || e.name === val;
				});
				$wrapper.data("value", emp ? emp.name : val);
			});

			frm.fields_dict.checklist.$wrapper.find(".star").on("click", function () {
				let $this = $(this);
				let val = parseInt($this.data("value"));
				let $container = $this.closest(".rating-stars");
				let param_idx = $container.data("parameter");
				$container.find(".star").each(function () {
					let v = $(this).data("value");
					$(this).css("color", v <= val ? "gold" : "gray");
				});
				let item = template_items[param_idx];
				let existing = frm.doc.responses.find(function (r) { return r.parameter_name === item.parameter_name; });
				if (existing) {
					existing.response = val;
				} else {
					frm.add_child("responses", {
						category: item.category,
						parameter_name: item.parameter_name,
						response: val,
					});
				}
				frm.refresh_field("responses");
			});

			frm.fields_dict.checklist.$wrapper.find(".yesno-group input[type='radio']").on("change", function () {
				let $this = $(this);
				let val = $this.val();
				let $container = $this.closest(".yesno-group");
				let param_idx = $container.data("parameter");
				let item = template_items[param_idx];
				let existing = frm.doc.responses.find(function (r) { return r.parameter_name === item.parameter_name; });
				if (existing) {
					existing.response = val;
				} else {
					frm.add_child("responses", {
						category: item.category,
						parameter_name: item.parameter_name,
						response: val,
					});
				}
				frm.refresh_field("responses");
			});

			frm.fields_dict.checklist.$wrapper.find(".observation-input").on("blur", function () {
				let $this = $(this);
				let param_idx = $this.data("parameter");
				let val = $this.val();
				if (val) {
					let item = template_items[param_idx];
					let existing = frm.doc.responses.find(function (r) { return r.parameter_name === item.parameter_name; });
					if (existing) {
						existing.response = val;
					} else {
						frm.add_child("responses", {
							category: item.category,
							parameter_name: item.parameter_name,
							response: val,
						});
					}
					frm.refresh_field("responses");
				}
			});

			frm.fields_dict.checklist.$wrapper.off("blur.bvr-observation-remark", ".observation-remark-input").on("blur.bvr-observation-remark", ".observation-remark-input", function () {
				let $this = $(this);
				let parameter = $this.attr("data-parameter-name") || $this.data("parameter-name") || "";
				let category = $this.attr("data-category") || $this.data("category") || "";
				let val = $this.val() || "";
				if (!parameter) return;
				let existing = (frm.doc.responses || []).find(function (r) { return r.parameter_name === parameter; });
				if (existing) {
					existing.observation = val;
				} else {
					frm.add_child("responses", {
						category: category,
						parameter_name: parameter,
						observation: val,
					});
				}
				frm.refresh_field("responses");
			});

			frm.fields_dict.checklist.$wrapper.find(".multiple-select-input").on("change", function () {
				let $this = $(this);
				let param_idx = $this.data("parameter");
				let val = $this.val();
				let item = template_items[param_idx];
				let existing = frm.doc.responses.find(function (r) { return r.parameter_name === item.parameter_name; });
				if (existing) {
					existing.response = val;
				} else {
					frm.add_child("responses", {
						category: item.category,
						parameter_name: item.parameter_name,
						response: val,
					});
				}
				frm.refresh_field("responses");
			});

			frm.fields_dict.checklist.$wrapper.off("blur.bvr-qty", ".branch-qty-input").on("blur.bvr-qty", ".branch-qty-input", function () {
				let $this = $(this);
				let param_idx = $this.data("parameter");
				let val = $this.val();
				if (val !== "") {
					val = parseInt(val, 10);
					if (isNaN(val) || val < 0) val = 0;
					$this.val(val);
				}
				let item = template_items[param_idx];
				if (!item) return;
				let existing = frm.doc.responses ? frm.doc.responses.find(function (r) { return r.parameter_name === item.parameter_name; }) : null;
				if (existing) {
					existing.qty = val;
				} else {
					frm.add_child("responses", {
						category: item.category,
						parameter_name: item.parameter_name,
						qty: val,
					});
				}
				frm.refresh_field("responses");
			});

			frm.fields_dict.checklist.$wrapper.off("change.bvr-cond", ".branch-condition-select").on("change.bvr-cond", ".branch-condition-select", function () {
				let $this = $(this);
				let param_idx = $this.data("parameter");
				let val = $this.val();
				let item = template_items[param_idx];
				if (!item) return;
				let existing = frm.doc.responses ? frm.doc.responses.find(function (r) { return r.parameter_name === item.parameter_name; }) : null;
				if (existing) {
					existing.condition = val;
				} else {
					frm.add_child("responses", {
						category: item.category,
						parameter_name: item.parameter_name,
						condition: val,
					});
				}
				frm.refresh_field("responses");
			});

			frm.fields_dict.checklist.$wrapper.off("click.bvr-review").on("click.bvr-review", ".bvr-btn-add-review", function () {
				let $btn = $(this);
				let $cell = $btn.closest(".review-cell");
				let param_idx = $btn.data("parameter");
				let item = template_items[param_idx];
				let saved_review = "";
				if (item && frm.doc.responses) {
					let existing = frm.doc.responses.find(function (r) { return r.parameter_name === item.parameter_name; });
					if (existing) saved_review = existing.review || existing.observation || "";
				}
				$cell.html('<textarea rows="1" class="form-control bvr-comment-box review-input" data-parameter="' + param_idx + '" placeholder="Enter review">' + bvr_escape(saved_review) + '</textarea>');
				$cell.find(".review-input").focus();
			});

			frm.fields_dict.checklist.$wrapper.off("blur.bvr-review", ".review-input").on("blur.bvr-review", ".review-input", function () {
				let $this = $(this);
				let param_idx = $this.data("parameter");
				let val = $this.val();
				let item = template_items[param_idx];
				if (item) {
					let existing = frm.doc.responses ? frm.doc.responses.find(function (r) { return r.parameter_name === item.parameter_name; }) : null;
					if (existing) {
						existing.review = val;
					} else {
						frm.add_child("responses", {
							category: item.category,
							parameter_name: item.parameter_name,
							review: val,
						});
					}
					frm.refresh_field("responses");
					if (!val) {
						$this.closest(".review-cell").html('<button type="button" class="bvr-btn-add-review" data-parameter="' + param_idx + '" title="Add review">+</button>');
					}
				}
			});

			frm.fields_dict.checklist.$wrapper.off("blur.bvr-admin-input", ".admin-input").on("blur.bvr-admin-input", ".admin-input", function () {
				let $this = $(this);
				let param_idx = $this.data("parameter");
				let val = $this.val();
				let item = template_items[param_idx] || all_items[param_idx];
				if (item) {
					let param_name = item.parameter_name || "";
					let existing = frm.doc.responses ? frm.doc.responses.find(function (r) { return r.parameter_name === param_name; }) : null;
					if (existing) {
						existing.admin_input = val;
					} else {
						frm.add_child("responses", {
							category: item.category,
							parameter_name: param_name,
							admin_input: val,
						});
					}
					frm.refresh_field("responses");
				}
			});

			frm.fields_dict.checklist.$wrapper.find(".add-category-row").on("click", function () {
				let cat = $(this).data("category");
				let $table = frm.fields_dict.checklist.$wrapper.find(".category-table[data-category='" + cat + "']");
				let count = $table.find("tbody tr").length + 1;
				let custom_idx = "custom_" + cat + "_" + count;
				let select_html = "<select class='form-control custom-type-select' data-custom='" + custom_idx + "'>";
				select_html += "<option value=''>Select response type</option>";
				select_html += "<option value='Rating (1 to 5)'>Stars</option>";
				select_html += "<option value='Yes / No'>Y/N</option>";
				select_html += "<option value='Multiple Select'>Multiple Select</option>";
				select_html += "<option value='Text'>Text</option>";
				select_html += "</select>";
				let response_html = "<div class='custom-response-area' data-custom='" + custom_idx + "'>" + select_html + "</div>";
				let new_row = "<tr><td>" + count + "</td><td><input type='text' class='form-control custom-parameter' placeholder='Evaluation Parameter / Question'></td><td>" + response_html + "</td><td style='text-align:center;width:40px;'><button class='bvr-btn-remove remove-custom-row' title='Remove row'>&times;</button></td></tr>";
				$table.find("tbody").append(new_row);
				let $newRow = $table.find("tbody tr:last");

				$newRow.find(".remove-custom-row").on("click", function () {
					let $tr = $(this).closest("tr");
					let parameter = $tr.find(".custom-parameter").val();
					if (parameter && frm.doc.responses) {
						let idx = frm.doc.responses.findIndex(function (r) { return r.parameter_name === parameter; });
						if (idx > -1) {
							frm.doc.responses.splice(idx, 1);
							frm.refresh_field("responses");
						}
					}
					$tr.remove();
				});

				$newRow.find(".custom-type-select").on("change", function () {
					let val = $(this).val();
					let $area = $(this).closest(".custom-response-area");
					let cidx = $(this).data("custom");
					if (val === "Rating (1 to 5)") {
						let stars = '<span class="rating-stars" data-custom="' + cidx + '">';
						for (let s = 1; s <= 5; s++) {
							stars += '<span class="star" data-value="' + s + '" style="cursor:pointer;font-size:20px;color:gray;">&#9733;</span>';
						}
						stars += '</span>';
						$area.html(stars);
					} else if (val === "Yes / No") {
						let yn = '<span class="yesno-group" data-custom="' + cidx + '">';
						yn += '<label style="margin-right:10px;"><input type="radio" name="custom_yn_' + cidx + '" value="Yes"> Yes</label>';
						yn += '<label><input type="radio" name="custom_yn_' + cidx + '" value="No"> No</label>';
						yn += '</span>';
						$area.html(yn);
					} else if (val === "Multiple Select") {
						let ms = '<select class="form-control custom-multiple-select" data-custom="' + cidx + '">';
						ms += '<option value="">Select Option</option>';
						ms += '<option value="Good">Good</option>';
						ms += '<option value="Excellent">Excellent</option>';
						ms += '<option value="Average">Average</option>';
						ms += '<option value="Needs Improvement">Needs Improvement</option>';
						ms += '</select>';
						$area.html(ms);
					} else if (val === "Text") {
						$area.html('<input type="text" class="form-control custom-response-input" placeholder="Enter the text">');
					} else {
						$area.html(select_html);
						$area.find(".custom-type-select").data("custom", cidx);
					}
					bindCustomEvents(frm, $newRow, cat, $area);
				});
			});

			};

			if (template) {
				frappe.call({
					method: "sahayog.branch_visit_review.api.get_template_items",
					args: { template: template },
					callback: async function (r) {
						let all_items = r.message || [];
						let tpl_meta = await frappe.db.get_value("Branch Visit Template", template, "department");
						let tpl_dept = tpl_meta && tpl_meta.message && tpl_meta.message.department;
						await render_with_items(all_items, tpl_dept);
					},
				});
			} else {
				let all_items = (frm.doc.responses || []).map(function (resp, i) {
					return {
						_idx: i,
						category: resp.category || "Responses",
						parameter_name: resp.parameter_name || "",
						response_type: "Text",
						for: "",
					};
				});
				await render_with_items(all_items, null);
			}
		},
	});
	});
}
