# Copyright (c) 2026, sardorbek qamchibekov and contributors
# For license information, please see license.txt

# Order Detail sarlavhasi va fura raqamlari (qidiruv uchun) mavjud hujjatlarga (2026-12-06).

import frappe

from logistika.erp_for_logistics.doctype.order_detail.order_detail import set_title


def execute():
	for name in frappe.get_all("Order Detail", pluck="name"):
		doc = frappe.get_doc("Order Detail", name)
		set_title(doc)
		frappe.db.set_value("Order Detail", name, {"title": doc.title, "fura_raqamlari": doc.fura_raqamlari}, update_modified=False)
