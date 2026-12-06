# Copyright (c) 2026, sardorbek qamchibekov and contributors
# For license information, please see license.txt

# Mijoz nomi o'zgarsa (2026-12-06) — butun tizim yangi nomga moslashadi:
#   Customer ID ("Customer Name" bo'yicha nomlanadi) → Order "{kliyent}-N" → Order Detail "{order}-N"
#   → Ichki Deklaratsiya "ID-{order_detail}-NN"; kontakt, Order Detail sarlavhasi, KZ ortish/loading'dagi
#   "Order'lar" matni va raqam seriyalari ham. Link maydonlarini frappe.rename_doc o'zi yangilaydi.
# Kontakt nomi o'zgarsa — mijoz nomi ham (ular juft: kontakt mijoz bilan bir nomda yaratiladi).

import re

import frappe
from frappe import _
from frappe.model.naming import getseries
from frappe.utils import cint

METHOD = "logistika.erp_for_logistics.mijoz_nomi.rename_customer"
_SUFFIX = re.compile(r"^(.*)-(\d+)$")


def _rename(doctype, old, new, **kwargs):
	from frappe.model.rename_doc import rename_doc

	return rename_doc(doctype, old, new, **kwargs)


def _named_by_customer_name():
	return frappe.defaults.get_global_default("cust_master_name") == "Customer Name"


# --- Customer / Contact hook'lari -------------------------------------------------


def validate_customer(doc, method=None):
	"""Boshqa mijoz nomiga o'zgartirib bo'lmaydi — ikki mijoz qo'shilib ketmasin."""
	if doc.is_new() or not doc.has_value_changed("customer_name"):
		return
	new = (doc.customer_name or "").strip()
	if new and new != doc.name and frappe.db.exists("Customer", new):
		frappe.throw(_('"{0}" nomli mijoz allaqachon bor').format(new))


def on_customer_update(doc, method=None):
	if doc.flags.get("mijoz_nomi") or not doc.has_value_changed("customer_name") or doc.is_new():
		return
	refresh_titles(doc.name)
	if _named_by_customer_name() and doc.customer_name and doc.customer_name.strip() != doc.name:
		frappe.enqueue(
			METHOD,
			customer=doc.name,
			new_name=doc.customer_name.strip(),
			queue="long",
			enqueue_after_commit=True,
			job_id=f"mijoz_nomi::{doc.name}",
			deduplicate=True,
		)
		frappe.msgprint(
			_("Mijoz nomi o'zgardi — kartasi, Order'lari va hujjatlari yangi nomga o'tkazilmoqda"), alert=True, indicator="blue"
		)


def after_customer_rename(doc, method=None, old=None, new=None, merge=False):
	# Birlashtirish (merge, masalan "Simon" → "Akfalight"): eski mijoz Order'lari ham yangi nomga —
	# keyingi bo'sh raqam bilan; kontaktlarga tegilmaydi (mijozning o'z kontakti bor).
	fix_customer_orders(new)
	if not merge:
		sync_contacts(new, old)
	refresh_titles(new)


def on_contact_update(doc, method=None):
	"""Mijozning asosiy kontakti qayta nomlansa — mijoz nomi ham (mijoz nomi kontaktnikiga teng bo'lsa)."""
	if doc.flags.get("mijoz_nomi"):
		return
	before = doc.get_doc_before_save()
	old_name, new_name = (before.full_name if before else None), (doc.full_name or "").strip()
	if not before or not new_name or old_name == new_name:
		return
	customers = {l.link_name for l in doc.links if l.link_doctype == "Customer"}
	if len(customers) != 1:
		return
	customer = frappe.get_doc("Customer", customers.pop())
	if customer.customer_name != old_name:
		return
	customer.customer_name = new_name
	customer.save(ignore_permissions=True)


# --- Qayta nomlash ---------------------------------------------------------------------


def rename_customer(customer, new_name):
	"""Mijoz kartasini yangi nomga o'tkazadi (fon vazifasi); qolgani after_rename'da."""
	new_name = (new_name or "").strip()
	if not new_name or new_name == customer or not frappe.db.exists("Customer", customer):
		return customer
	if frappe.db.exists("Customer", new_name):
		frappe.throw(_('"{0}" nomli mijoz allaqachon bor').format(new_name))
	_rename("Customer", customer, new_name, force=True, ignore_permissions=True, show_alert=False)
	frappe.publish_realtime(
		"msgprint", _('Mijoz "{0}" → "{1}": Order va hujjatlar yangi nomga o\'tkazildi').format(customer, new_name), user=frappe.session.user
	)
	return new_name


def fix_customer_orders(customer):
	"""Mijoz Order'lari "{mijoz}-N" bo'lsin: boshqa prefiksli (eski nom) Order'lar qayta nomlanadi —
	raqam bo'sh bo'lsa o'sha, band bo'lsa keyingi bo'sh raqam."""
	renamed = []
	for name in frappe.get_all("Order", filters={"kliyent": customer}, pluck="name", order_by="creation asc"):
		m = _SUFFIX.match(name)
		# "{mijoz}-1-1" — amend qilingan Order (Frappe nomi), o'z mijozi nomida — tegilmaydi.
		if not m or name.startswith(f"{customer}-"):
			continue
		new = _free_name("Order", f"{customer}-", m.group(2))
		rename_order(name, new)
		renamed.append((name, new))
	return renamed


def rename_order(old, new):
	_rename("Order", old, new, force=True, ignore_permissions=True, show_alert=False)
	_replace_order_in_text(old, new)
	for od in frappe.get_all("Order Detail", filters={"order": new}, pluck="name", order_by="creation asc"):
		m = _SUFFIX.match(od)
		if not m or od.startswith(f"{new}-"):
			continue
		rename_order_detail(od, _free_name("Order Detail", f"{new}-", m.group(2)))


def rename_order_detail(old, new):
	_rename("Order Detail", old, new, force=True, ignore_permissions=True, show_alert=False)
	prefix = f"ID-{old}-"
	for decl in frappe.get_all("Ichki Deklaratsiya", filters={"order_detail": new}, pluck="name"):
		if decl.startswith(prefix):  # ID seriyasi umumiy ("" kalit) — oxirgi raqam takrorlanmaydi
			_rename("Ichki Deklaratsiya", decl, f"ID-{new}-{decl[len(prefix):]}", force=True, ignore_permissions=True, show_alert=False)
	_set_title(new)


def _free_name(doctype, prefix, suffix):
	"""`prefix + suffix` bo'sh bo'lsa o'sha (seriya shu raqamgacha suriladi), aks holda seriyaning keyingi bo'sh raqami."""
	candidate = f"{prefix}{suffix}"
	if not frappe.db.exists(doctype, candidate):
		_bump_series(prefix, cint(suffix))
		return candidate
	while True:
		# getseries — make_autoname emas: u qo'shtirnoqli mijoz nomini ('"AURUM ..." FE LLC-') seriya
		# sifatida rad etadi (2026-12-06 prod deploy shu yerda yiqildi). Order autoname'i ham shu kalitni oladi.
		candidate = f"{prefix}{getseries(prefix, 1)}"
		if not frappe.db.exists(doctype, candidate):
			return candidate


def _bump_series(prefix, value):
	current = frappe.db.get_value("Series", prefix, "current", order_by="name")
	if current is None:
		frappe.db.sql("insert into `tabSeries` (name, current) values (%s, %s)", (prefix, value))
	elif cint(current) < value:
		frappe.db.sql("update `tabSeries` set current = %s where name = %s", (value, prefix))


def _replace_order_in_text(old, new):
	"""KZ ortish rejasi / KZ Truck Loading "Order'lar" matni ("A-1, B-2") — aniq nom bo'yicha almashtiriladi."""
	for doctype in ("KZ Truck Loading", "KZ Ortish Rejasi"):
		if not frappe.get_meta(doctype).has_field("orderlar"):
			continue
		for name, text in frappe.get_all(doctype, filters={"orderlar": ["like", f"%{old}%"]}, fields=["name", "orderlar"], as_list=True):
			parts = [new if p.strip() == old else p.strip() for p in (text or "").split(",")]
			value = ", ".join(p for p in parts if p)
			if value != text:
				frappe.db.set_value(doctype, name, "orderlar", value, update_modified=False)


def sync_contacts(customer, old=None):
	"""Mijozning (faqat shu mijozga bog'langan) kontakti mijoz nomida bo'lsin: ism va kontakt ID."""
	customer_name = frappe.db.get_value("Customer", customer, "customer_name") or customer
	for name in frappe.get_all("Dynamic Link", filters={"parenttype": "Contact", "link_doctype": "Customer", "link_name": customer}, pluck="parent"):
		contact = frappe.get_doc("Contact", name)
		if len({l.link_name for l in contact.links if l.link_doctype == "Customer"}) != 1:
			continue
		old_full = contact.full_name
		if old_full == customer_name:
			continue
		# Faqat mijozning eski nomidagi kontakti; boshqa ismli kontakt (alohida odam) — tegilmaydi.
		if old_full not in {customer, old} - {None} and not (old and contact.name == f"{old_full}-{old}"):
			continue
		contact.flags.mijoz_nomi = True
		contact.first_name, contact.middle_name, contact.last_name = customer_name, None, None
		contact.save(ignore_permissions=True)
		target, n = f"{customer_name}-{customer}", 1
		while contact.name != target and frappe.db.exists("Contact", target):
			n += 1
			target = f"{customer_name}-{customer}-{n}"
		if contact.name != target:
			_rename("Contact", contact.name, target, force=True, ignore_permissions=True, show_alert=False)
			if frappe.db.get_value("Customer", customer, "customer_primary_contact") == contact.name:
				frappe.db.set_value("Customer", customer, "customer_primary_contact", target, update_modified=False)


def refresh_titles(customer):
	for od in frappe.get_all("Order Detail", filters={"kliyent": customer}, pluck="name"):
		_set_title(od)


def _set_title(order_detail):
	from logistika.erp_for_logistics.doctype.order_detail.order_detail import set_title

	doc = frappe.get_doc("Order Detail", order_detail)
	set_title(doc)
	frappe.db.set_value("Order Detail", order_detail, {"title": doc.title, "fura_raqamlari": doc.fura_raqamlari}, update_modified=False)
