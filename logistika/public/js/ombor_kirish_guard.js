// Omborchi kirish himoyasi (2026-11-29): sessiya hali tasdiqlanmagan bo'lsa (joylashuv + selfi +
// Face ID) desk ochilmaydi — /ombor-kirish sahifasiga o'tiladi. Server ham API'ni rad etadi.
// Himoya desk ochiq turgan paytda yoqilsa (eski sessiya) — server so'rovni 403 bilan rad etadi
// ("ombor-kirish" xabari); shunda ham sahifa "Yuklanmoqda..."da qotmasin, tasdiqlashga o'tilsin.
(function () {
	const PAGE = "/ombor-kirish";
	const go = () => window.location.pathname !== PAGE && window.location.replace(PAGE);
	if (frappe.boot && frappe.boot.ombor_kirish_kerak) go();
	$(document).ajaxComplete(function (event, xhr) {
		if (xhr && xhr.status === 403 && (xhr.responseText || "").indexOf(PAGE) !== -1) go();
	});
})();
