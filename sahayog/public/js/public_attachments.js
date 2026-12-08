(function () {
	if (!window.frappe || !frappe.ui || !frappe.ui.FileUploader || frappe.ui.OriginalFileUploader) {
		return;
	}

	frappe.ui.OriginalFileUploader = frappe.ui.FileUploader;

	frappe.ui.FileUploader = class PublicFileUploader extends frappe.ui.OriginalFileUploader {
		constructor(opts) {
			opts = opts || {};
			opts.make_attachments_public = true;
			opts.is_private = 0;

			super(opts);

			if (!this.dialog || !this.dialog.$wrapper) {
				return;
			}

			const hide_private_ui = () => {
				const $wrapper = this.dialog.$wrapper;

				$wrapper.find(".btn-modal-secondary").each(function () {
					if ($(this).text().toLowerCase().includes("private")) {
						$(this).hide();
					}
				});

				$wrapper.find("label.frappe-checkbox").each(function () {
					if ($(this).text().trim().toLowerCase() === "private") {
						const $input = $(this).find("input");
						if ($input.length && $input.is(":checked")) {
							$input.prop("checked", false);
							$input[0].dispatchEvent(new Event("change"));
						}
						$(this).hide();
					}
				});
			};

			const observer = new MutationObserver(hide_private_ui);
			observer.observe(this.dialog.$wrapper[0], { childList: true, subtree: true });
			hide_private_ui();

			const original_onhide = this.dialog.onhide;
			this.dialog.onhide = () => {
				observer.disconnect();
				if (original_onhide) original_onhide();
			};
		}
	};
})();
