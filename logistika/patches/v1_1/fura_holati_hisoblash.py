# Copyright (c) 2026, sardorbek qamchibekov and contributors
# For license information, please see license.txt

# Fura darajasidagi holat va Order Detail xulosasi — mavjud hujjatlar uchun bir marta (2026-12-06).

import frappe

from logistika.erp_for_logistics.furalar import refresh_holat


def execute():
	refresh_holat(frappe.get_all("Order Detail", pluck="name"))
