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

// All upload dialogs: only "My Device", always public, no private toggle.
// Frappe replaces frappe.ui.FileUploader when file_uploader.bundle.js loads,
// so wrap every assignment via a setter.
(function () {
	if (!window.frappe || !frappe.ui) return;

	const OPTIONS = {
		disable_file_browser: true,
		allow_web_link: false,
		allow_take_photo: false,
		allow_google_drive: false,
		make_attachments_public: true,
		is_private: 0,
	};

	const wrap = (Base) => {
		if (!Base || Base.__only_my_device) return Base;
		const Wrapped = class extends Base {
			constructor(opts) {
				super(Object.assign({}, opts || {}, OPTIONS));

				if (!this.dialog || !this.dialog.$wrapper) return;

				const make_public = () => {
					try {
						const $wrapper = this.dialog.$wrapper;

						$wrapper.find(".btn-modal-secondary").hide();

						// hide the "file is public ... Mark it private" warning
						$wrapper.find("*").filter(function () {
							return $(this).children().length === 0 && /Mark it private/i.test($(this).text());
						}).each(function () {
							let $el = $(this);
							while ($el.parent().length && !$el.parent().is($wrapper) && $el.parent().text().trim() === $el.text().trim()) {
								$el = $el.parent();
							}
							$el.hide();
						});

						$wrapper.find(".alert, .text-warning, .file-preview-outline div").each(function () {
							if ($(this).children().length === 0 && $(this).text().includes("Mark it private")) {
								$(this).hide();
							}
						});

						$wrapper.find("label.frappe-checkbox").each(function () {
							if ($(this).text().trim().toLowerCase() === "private") {
								$(this).hide();
							}
						});

						if (this.uploader && this.uploader.files) {
							this.uploader.files.forEach((f) => {
								if (f.private) f.private = false;
							});
						}
					} catch (e) {
						/* ignore */
					}
				};

				const observer = new MutationObserver(make_public);
				observer.observe(this.dialog.$wrapper[0], { childList: true, subtree: true });
				make_public();

				const original_onhide = this.dialog.onhide;
				this.dialog.onhide = () => {
					observer.disconnect();
					if (original_onhide) original_onhide();
				};
			}
		};
		Wrapped.__only_my_device = true;
		return Wrapped;
	};

	let current = wrap(frappe.ui.FileUploader);
	Object.defineProperty(frappe.ui, "FileUploader", {
		configurable: true,
		get() {
			return current;
		},
		set(value) {
			current = wrap(value);
		},
	});
})();

// Hide the "This file is public ... Mark it private" warning in upload dialogs
(function () {
	const hide_warning = () => {
		document.querySelectorAll(".modal-dialog *").forEach((el) => {
			if (el.style.display === "none") return;
			for (const node of el.childNodes) {
				if (node.nodeType === 3 && /Mark it private/i.test(node.nodeValue)) {
					el.style.display = "none";
					return;
				}
			}
		});
	};
	new MutationObserver(hide_warning).observe(document.body, { childList: true, subtree: true });
})();

// Upload dialogs (incl. Attach fields): hide Private toggle, force public
(function () {
	const fix = () => {
		document.querySelectorAll(".modal-dialog").forEach((modal) => {
			if (!modal.querySelector(".file-upload-area, .file-preview-outline")) return;

			modal.querySelectorAll("label.frappe-checkbox, label.checkbox").forEach((label) => {
				if (label.textContent.trim().toLowerCase() !== "private") return;
				const input = label.querySelector("input");
				if (input && input.checked) {
					input.checked = false;
					input.dispatchEvent(new Event("change", { bubbles: true }));
				}
				label.style.display = "none";
			});

			modal.querySelectorAll("button").forEach((btn) => {
				if (/set all (private|public)/i.test(btn.textContent)) btn.style.display = "none";
			});
		});
	};
	new MutationObserver(fix).observe(document.body, { childList: true, subtree: true });
})();

// hide-public-warning: remove "This file is public ... Mark it private" notice
(function () {
	const hide_notice = () => {
		const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
		let node;
		while ((node = walker.nextNode())) {
			if (!/Mark it private to limit access/i.test(node.nodeValue)) continue;
			let el = node.parentElement;
			if (!el || !el.closest(".modal-dialog")) continue;
			const text = el.textContent.trim();
			while (
				el.parentElement &&
				!el.parentElement.classList.contains("modal-body") &&
				!el.parentElement.classList.contains("file-preview") &&
				!el.parentElement.classList.contains("file-preview-outline") &&
				el.parentElement.textContent.trim() === text
			) {
				el = el.parentElement;
			}
			el.style.display = "none";
		}
	};
	new MutationObserver(hide_notice).observe(document.body, { childList: true, subtree: true });
})();
