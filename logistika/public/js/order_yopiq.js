// Order yopiq (2026-12-08): faqat Ichki logistika bo'limi roli bor xodim (Peregruz danniy xodimi)
// Order ro'yxati yoki formasiga o'tolmaydi — link bosilsa ham oldingi sahifaga qaytadi.
// Bayroq serverda (logistika.erp_for_logistics.rol_cheklov.flags) hisoblanadi.
(function () {
	const yopiq = () => frappe.boot && frappe.boot.logistika_rol && frappe.boot.logistika_rol.order_yopiq;
	const is_order = (route) => ["Form", "List", "Report", "Tree", "Kanban", "Dashboard"].includes(route[0]) && route[1] === "Order";
	let busy = false; // ikki hodisa (app_ready + change) ikki marta orqaga qaytarmasin
	const guard = () => {
		if (busy || !yopiq() || !frappe.get_route) return;
		if (!is_order(frappe.get_route() || [])) return;
		busy = true;
		setTimeout(() => (busy = false), 1000);
		frappe.show_alert({ message: __("Order sizga yopiq"), indicator: "orange" });
		if (window.history.length > 1) window.history.back();
		else frappe.set_route("");
	};
	$(document).on("app_ready", guard); // to'g'ridan-to'g'ri /app/order ochilsa
	frappe.router.on("change", guard);
})();
