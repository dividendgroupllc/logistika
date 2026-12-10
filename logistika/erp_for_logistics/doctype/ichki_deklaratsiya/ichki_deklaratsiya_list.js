// Pekin listlar (2026-12-10): Order Detail bo'yicha guruhlangan ko'rinish — "Pekin listlar" sahifasi.
frappe.listview_settings["Ichki Deklaratsiya"] = frappe.listview_settings["Ichki Deklaratsiya"] || {};
(function (s) {
	const prev = s.onload;
	s.onload = function (listview) {
		prev && prev(listview);
		listview.page.add_inner_button(__("📂 Order Detail bo'yicha"), () => frappe.set_route("pekin-listlar"));
	};
})(frappe.listview_settings["Ichki Deklaratsiya"]);
