# Copyright (c) 2026, sardorbek qamchibekov and contributors
# For license information, please see license.txt

# LD holat nomlari (2026-12-10): ish nima bo'layotganini aytadigan nomlar —
#   Qoralama → Peregruz qilinyapti; Invoice kutilmoqda → Mijozdan invoice va pekin list kutilyapti;
#   Hujjatlar tayyorlanmoqda → ED va CMR qilinyapti; Brokerda → Tranzitniy oformleniya qilinyapti.
# Qayta ishga tushirish xavfsiz (faqat eski nomlar yangilanadi).

import frappe

from logistika.erp_for_logistics.doctype.logistic_documentation.logistic_documentation import ESKI_NOMLAR


def execute():
	frappe.reload_doc("erp_for_logistics", "doctype", "logistic_documentation")
	for old, new in ESKI_NOMLAR.items():
		frappe.db.sql("update `tabLogistic Documentation` set status = %s where status = %s", (new, old))
