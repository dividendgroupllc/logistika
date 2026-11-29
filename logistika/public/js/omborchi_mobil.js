// Omborchi — telefonda (2026-11-29): faqat Omborchi roli bor foydalanuvchi bosh sahifaga kirsa —
// /app/omborchi; telefonda Warehouse Intake / KZ Truck Loading ro'yxati yoki formasi ochilsa —
// telefon sahifasi (qoralama hujjat o'z qadamida). Boshqalarga formada "📱 Telefon rejimi" tugmasi.
frappe.provide("logistika.omborchi");

logistika.omborchi.DOCTYPES = ["Warehouse Intake", "KZ Truck Loading"];

logistika.omborchi.only = function () {
	return frappe.user.has_role("Omborchi") && !frappe.user.has_role("System Manager");
};

logistika.omborchi.phone = function () {
	return window.matchMedia("(max-width: 767px)").matches;
};

$(document).on("page-change", function () {
	if (!frappe.session || frappe.session.user === "Guest" || !logistika.omborchi.only()) return;
	const route = frappe.get_route() || [];
	const [view, doctype, name] = route;
	if (!view || view === "Workspaces" || (view === "workspace" && !doctype)) {
		frappe.set_route("omborchi");
		return;
	}
	if (!logistika.omborchi.phone() || !logistika.omborchi.DOCTYPES.includes(doctype)) return;
	if (view === "List" || (view === "Form" && (!name || name.startsWith("new-")))) {
		frappe.set_route("omborchi");
	} else if (view === "Form") {
		frappe.db.get_value(doctype, name, "docstatus").then((r) => {
			if (r.message && r.message.docstatus === 0) frappe.set_route("omborchi", doctype, name);
		});
	}
});

// Formada (har kimga, telefonda): qoralama hujjatni telefon sahifasida ochish.
logistika.omborchi.DOCTYPES.forEach((doctype) =>
	frappe.ui.form.on(doctype, {
		refresh(frm) {
			if (!logistika.omborchi.phone() || frm.doc.docstatus !== 0) return;
			frm.add_custom_button(__("📱 Telefon rejimi"), () =>
				frm.is_new() ? frappe.set_route("omborchi") : frappe.set_route("omborchi", frm.doctype, frm.doc.name)
			).addClass("btn-primary");
		},
	})
);
