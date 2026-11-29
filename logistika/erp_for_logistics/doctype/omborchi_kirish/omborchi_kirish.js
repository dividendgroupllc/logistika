// Copyright (c) 2026, sardorbek qamchibekov and contributors
// For license information, please see license.txt

frappe.ui.form.on("Omborchi Kirish", {
	refresh(frm) {
		if (frm.doc.lat && frm.doc.lng) {
			frm.add_custom_button(__("Xaritada ko'rish"), () =>
				window.open(`https://www.openstreetmap.org/?mlat=${frm.doc.lat}&mlon=${frm.doc.lng}#map=17/${frm.doc.lat}/${frm.doc.lng}`, "_blank")
			);
		}
	},
});
