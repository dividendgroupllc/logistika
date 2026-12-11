# Yuklar kuzatuvi rollari (2026-12-11): endi Custom Role'da (Logistika Settings'dan boshqariladi), sahifaning o'zida
# faqat System Manager. Hozir ko'ra oladiganlar (oldingi qattiq ro'yxat + standart oynadan qo'shilganlar) qoladi.

from logistika.erp_for_logistics import sahifa_ruxsat

ESKI_ROLLAR = ("Ichki logistika bo'limi", "Tashqi logistika bo'limi", "Xitoy Ichki Logistikasi", "Zakaz oluvchi", "Omborchi")


def execute():
	import frappe

	existing = [r for r in (*ESKI_ROLLAR, *sahifa_ruxsat.custom_roles()) if frappe.db.exists("Role", r)]
	sahifa_ruxsat.set_roles(existing)
