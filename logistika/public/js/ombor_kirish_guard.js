// Omborchi kirish himoyasi (2026-11-29): sessiya hali tasdiqlanmagan bo'lsa (joylashuv + selfi +
// Face ID) desk ochilmaydi — /ombor-kirish sahifasiga o'tiladi. Server ham API'ni rad etadi.
(function () {
	const target = frappe.boot && frappe.boot.ombor_kirish_kerak;
	if (target && window.location.pathname !== target) window.location.replace(target);
})();
