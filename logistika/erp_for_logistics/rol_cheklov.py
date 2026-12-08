# Copyright (c) 2026, sardorbek qamchibekov and contributors
# For license information, please see license.txt

# Rol bo'yicha desk cheklovlari (2026-12-08) — boot orqali brauzerga (frappe.boot.logistika_rol):
# - order_yopiq: faqat Ichki logistika bo'limi roli bor xodim (Peregruz danniy xodimi) Order'ga o'tolmaydi —
#   ro'yxat ham, forma ham (link bosilsa ham), public/js/order_yopiq.js qaytaradi. Server API'lari
#   (eksport hujjati, chat) Order'ni o'qishda davom etadi — ruxsat olib tashlanmagan.
# - od_faqat_umumiy: shu xodim Order Detail'da faqat "Umumiy"ni ko'radi (+ "Pekin list yuklash").
# - pekin_yuklash: "Pekin list yuklash" tugmasi — Ichki logistikada; Order Detail kirituvchida
#   (Xitoy Ichki Logistikasi) chiqmaydi.

import frappe

ILB, XIL, SM = "Ichki logistika bo'limi", "Xitoy Ichki Logistikasi", "System Manager"
# Order bilan ishlaydigan boshqa rollar — ulardan biri bo'lsa Order yopilmaydi.
ORDER_ROLES = {SM, XIL, "Zakaz oluvchi", "Buxgalter yordamchisi", "Broker", "Tashqi logistika bo'limi", "Omborchi"}


def flags(user=None):
	roles = set(frappe.get_roles(user or frappe.session.user))
	faqat_ilb = ILB in roles and not roles & ORDER_ROLES
	return {
		"order_yopiq": faqat_ilb,
		"od_faqat_umumiy": faqat_ilb,
		"pekin_yuklash": ILB in roles or (SM in roles and XIL not in roles),
	}
