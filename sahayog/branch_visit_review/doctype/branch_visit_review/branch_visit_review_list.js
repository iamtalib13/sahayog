// Copyright (c) 2026, Developer Team and contributors
// For license information, please see license.txt

frappe.listview_settings = frappe.listview_settings || {};

function make_branch_visit_review_list_sidebar_collapsible(listview) {
	if (!listview || !listview.page || !listview.page.wrapper) return;

	let $page = $(listview.page.wrapper);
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
		if (listview.page && listview.page.update_sidebar_icon) {
			listview.page.update_sidebar_icon();
		}
	});
	if (listview.page && listview.page.update_sidebar_icon) {
		listview.page.update_sidebar_icon();
	}
}

let branch_visit_review_list_settings = frappe.listview_settings["Branch Visit Review"] || {};
let existing_onload = branch_visit_review_list_settings.onload;

frappe.listview_settings["Branch Visit Review"] = Object.assign({}, branch_visit_review_list_settings, {
	onload(listview) {
		if (existing_onload) existing_onload(listview);
		make_branch_visit_review_list_sidebar_collapsible(listview);
	},
});
