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
		renamed = mijoz_nomi.fix_customer_orders(customer)
		for old, new in renamed:
			done.append(f"Order {old} -> {new}")
		# Order eski mijoz nomida bo'lgan ("Bagdan-1"): o'sha nomdagi kontakt mijozniki bo'ladi — faqat
		# mijozning o'z nomidagi kontakti hali yo'q bo'lsa (qo'shib yuborilgan mijozda — "Simon" → "Akfalight" — tegilmaydi).
		if renamed and not _has_own_contact(customer):
			for prefix in dict.fromkeys(old.rsplit("-", 1)[0] for old, _new in renamed):
				mijoz_nomi.sync_contacts(customer, prefix)
		mijoz_nomi.refresh_titles(customer)
	for line in done:
		log.info(f"mijoz_nomlari_moslash: {line}")
		print(f"mijoz_nomlari_moslash: {line}")


def _has_own_contact(customer):
	customer_name = frappe.db.get_value("Customer", customer, "customer_name") or customer
	contacts = frappe.get_all("Dynamic Link", filters={"parenttype": "Contact", "link_doctype": "Customer", "link_name": customer}, pluck="parent")
	return bool(contacts) and frappe.db.exists("Contact", {"name": ["in", contacts], "full_name": customer_name})
