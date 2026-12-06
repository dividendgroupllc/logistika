# 2026-12-06: mijoz nomi o'zgargan, lekin kartasi ID / Order / Order Detail / Ichki Deklaratsiya nomlari
# eskicha qolganlar (masalan "Bagdan-1" — mijozi "Ulugbek Jihozvent"; "Hojiakbar" — nomi "Hojiakbar/Speed way")
# yangi nomga moslanadi (logistika.erp_for_logistics.mijoz_nomi).

import frappe


def execute():
	from logistika.erp_for_logistics import mijoz_nomi

	log = frappe.logger("logistika")
	done = []
	if mijoz_nomi._named_by_customer_name():
		for name, customer_name in frappe.db.sql("select name, customer_name from `tabCustomer` where ifnull(customer_name, '') != ''"):
			new = customer_name.strip()
			if new and new != name and not frappe.db.exists("Customer", new):
				mijoz_nomi.rename_customer(name, new)
				done.append(f"Customer {name} -> {new}")
	for customer in frappe.get_all("Order", pluck="kliyent", distinct=True):
		if not customer or not frappe.db.exists("Customer", customer):
			continue
		for old, new in mijoz_nomi.fix_customer_orders(customer):
			done.append(f"Order {old} -> {new}")
		mijoz_nomi.sync_contacts(customer)
		mijoz_nomi.refresh_titles(customer)
	for line in done:
		log.info(f"mijoz_nomlari_moslash: {line}")
		print(f"mijoz_nomlari_moslash: {line}")
