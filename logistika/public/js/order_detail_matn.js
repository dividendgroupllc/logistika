// Order Detail'ning saqlangan o'zbekcha matnlari (2026-12-06): "holat_xulosa" va sarlavhadagi "N fura"
// DB'da o'zbekcha qoladi (qidiruv, filtr), ekranda esa foydalanuvchi tilida ko'rsatiladi.
frappe.provide("logistika.order_detail");

// "3 reja · 0 yo'lda · 2 omborda · 1 KZ'ga ortilgan" (eski yozuvda "reja" bo'lmasligi mumkin)
const OD_HOLAT_RE = /^(?:(\d+) reja · )?(\d+) yo'lda · (\d+) omborda · (\d+) KZ'ga ortilgan$/;
const OD_TITLE_RE = /^(.*) · (\d+) fura$/;

logistika.order_detail.holat_text = function (value) {
	const m = OD_HOLAT_RE.exec((value || "").trim());
	if (!m) return value || "";
	return __("{0} reja · {1} yo'lda · {2} omborda · {3} KZ'ga ortilgan", [m[1] || 0, m[2], m[3], m[4]]);
};

logistika.order_detail.title_text = function (value) {
	const m = OD_TITLE_RE.exec(value || "");
	return m ? `${m[1]} · ${__("{0} fura", [m[2]])}` : value || "";
};
