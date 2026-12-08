# Xitoy Eksport Hujjati holati "To'lov kutilmoqda" → "To'lovchi tanlanmoqda" (2026-12-08):
# 2026-12-01 dan to'lov cheki va buxgalter tasdig'i yo'q — broker hujjatni yuklagach ichki logistika
# "Kim to'laydi?"ni tanlaydi. Hujjat va eksport paketi qatorlaridagi holat yangilanadi.

import frappe

OLD, NEW = "To'lov kutilmoqda", "To'lovchi tanlanmoqda"


def execute():
	frappe.db.sql("update `tabXitoy Eksport Hujjati` set status = %s where status = %s", (NEW, OLD))
	frappe.db.sql("update `tabXitoy Eksport Paketi Qator` set status = %s where status = %s", (NEW, OLD))
