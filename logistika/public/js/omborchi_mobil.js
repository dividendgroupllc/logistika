// Omborchi — telefonda (2026-11-29): faqat Omborchi roli bor foydalanuvchi bosh sahifaga kirsa —
// /app/omborchi-telefon (2026-12-14: v16'da "Omborchi" workspace /desk/omborchi ni egallaydi). Ro'yxat va formalar o'zgarishsiz ochiladi; telefonda qoralama formada va
// ro'yxatda "📱 Telefon rejimi" tugmasi (telefon sahifasida davom ettirish).
frappe.provide("logistika.omborchi");

logistika.omborchi.DOCTYPES = ["Warehouse Intake", "KZ Truck Loading"];

logistika.omborchi.only = function () {
	return frappe.user.has_role("Omborchi") && !frappe.user.has_role("System Manager");
};

logistika.omborchi.phone = function () {
	return window.matchMedia("(max-width: 767px)").matches;
};

// 2026-12-14: rejim telefonda eslab qolinadi — "kompyuter" tanlansa, telefonda ham avtomatik o'tish yo'q.
logistika.omborchi.desktop_mode = function () {
	return localStorage.getItem("omb_rejim") === "kompyuter";
};

logistika.omborchi.set_mode = function (mode) {
	localStorage.setItem("omb_rejim", mode);
};

// Faqat telefonda (va "Kompyuter oynasi" tanlanmagan bo'lsa) — kompyuterda oddiy oynalar ochiladi.
$(document).on("page-change", function () {
	if (!frappe.session || frappe.session.user === "Guest" || !logistika.omborchi.only()) return;
	if (!logistika.omborchi.phone() || logistika.omborchi.desktop_mode()) return;
	const [view, doctype] = frappe.get_route() || [];
	// v15: bosh sahifa [] / ["Workspaces", …]; v16: ilovalar plitkalari ["desktop"], workspace ["Workspaces", …].
	if (!view || view === "desktop" || view === "Workspaces" || (view === "workspace" && !doctype)) {
		frappe.set_route("omborchi-telefon");
		return;
	}
});

// Formada (har kimga, telefonda): qoralama hujjatni telefon sahifasida ochish.
logistika.omborchi.DOCTYPES.forEach((doctype) =>
	frappe.ui.form.on(doctype, {
		refresh(frm) {
			if (!logistika.omborchi.phone() || frm.doc.docstatus !== 0) return;
			frm.add_custom_button(__("📱 Telefon rejimi"), () => {
				logistika.omborchi.set_mode("telefon");
				frm.is_new() ? frappe.set_route("omborchi-telefon") : frappe.set_route("omborchi-telefon", frm.doctype, frm.doc.name);
			}).addClass("btn-primary");
		},
	})
);

// Ro'yxatda (telefonda): telefon sahifasini ochish.
logistika.omborchi.DOCTYPES.forEach((doctype) => {
	frappe.listview_settings[doctype] = frappe.listview_settings[doctype] || {};
	const previous = frappe.listview_settings[doctype].onload;
	frappe.listview_settings[doctype].onload = function (listview) {
		previous && previous(listview);
		if (logistika.omborchi.phone()) listview.page.add_inner_button(__("📱 Telefon rejimi"), () => (logistika.omborchi.set_mode("telefon"), frappe.set_route("omborchi-telefon")));
	};
});

// 2026-12-14: telefonda ro'yxat — mashina raqami filtri ko'rinib turadi (v16 telefonda tepadagi filtrlarni yashiradi),
// omborchiga faqat ishi borlari: Warehouse Intake — yuki hali to'liq ortilmagan, KZ Truck Loading — KZ fura hali
// yo'lga chiqmagan ("Hammasi" bilan qolganlari ham ko'rinadi).
logistika.omborchi.phone_list = function (listview, control) {
	if (!logistika.omborchi.phone()) return;
	let bar = listview.page.page_form.find(".omb-phone-filter");
	if (!bar.length) bar = $(`<div class="omb-phone-filter"></div>`).prependTo(listview.page.page_form);
	if (control) {
		bar.prepend(control.$wrapper);
		// Qator ostida Order emas — sana va mashina raqami (ustun sozlamasida bo'lsa).
		const original = listview.get_mobile_columns.bind(listview);
		listview.get_mobile_columns = function () {
			const pick = (f) => this.columns.find((c) => c.type === "Field" && c.df && c.df.fieldname === f);
			const cols = ["sana", control.df.fieldname].map(pick).filter(Boolean);
			return cols.length === 2 ? cols : original();
		};
	}
	if (!frappe.user.has_role("Omborchi") || listview.omb_pending) return;
	const state = (listview.omb_pending = { on: true, names: null });
	const base = listview.get_filters_for_args.bind(listview);
	listview.get_filters_for_args = function () {
		const filters = base();
		return state.on && state.names ? filters.concat([[listview.doctype, "name", "in", state.names.length ? state.names : ["-"]]]) : filters;
	};
	const btn = $(`<button type="button" class="btn btn-xs btn-default omb-phone-all"></button>`).appendTo(bar);
	const label = () => btn.text(state.on ? __("Hammasi") : __("Faqat ishi borlar"));
	label();
	btn.on("click", () => {
		state.on = !state.on;
		label();
		listview.refresh();
	});
	frappe.xcall("logistika.erp_for_logistics.omborchi.kutilayotgan", { doctype: listview.doctype }).then((names) => {
		state.names = names || [];
		listview.refresh();
	});
};
