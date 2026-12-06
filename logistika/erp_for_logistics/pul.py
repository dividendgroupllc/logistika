"""Pul ko'rinishi (2026-12-06): pul maydonlari permlevel 1 da (XEH'da 2). Maydonlarni Frappe o'zi
yopadi; pul qaytaradigan API'lar (Order Detail xarajatlari bloki, Mening ishim) shu tekshiruv bilan
summani javobga qo'shmaydi — "Ichki/Tashqi logistika bo'limi" pul ko'rmasin."""

import frappe


def korinadimi(doctype, level=1, user=None):
	"""Foydalanuvchi shu doctype'ning `level` darajasidagi (pul) maydonlarini o'qiy oladimi."""
	return level in frappe.get_meta(doctype).get_permlevel_access("read", user=user or frappe.session.user)
