// Copyright (c) 2026, sardorbek qamchibekov and contributors
// For license information, please see license.txt

// Yangi telefon — admin selfi va joylashuvni (Omborchi Kirish) ko'rib tasdiqlaydi.
frappe.ui.form.on("Omborchi Passkey", {
	refresh(frm) {
		frm.add_custom_button(__("Kirishlar (selfi, joylashuv)"), () => frappe.set_route("List", "Omborchi Kirish", { user: frm.doc.user }));
		if (frm.doc.holat !== "Tasdiqlangan" && frappe.user.has_role("System Manager")) {
			frm.add_custom_button(__("Telefonni tasdiqlash"), () =>
				frappe.confirm(__("Bu telefon {0} niki ekanini tekshirdingizmi (selfi, joylashuv)?", [frm.doc.user]), () =>
					frappe.call("logistika.erp_for_logistics.ombor_kirish.approve_passkey", { name: frm.doc.name }).then(() => frm.reload_doc())
				)
			).addClass("btn-primary");
		}
	},
});
