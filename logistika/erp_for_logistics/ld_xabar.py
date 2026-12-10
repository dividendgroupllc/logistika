# Copyright (c) 2026, sardorbek qamchibekov and contributors
# For license information, please see license.txt

# LD yozishmasi (2026-12-10, Xitoy eksport hujjatidagi kabi): LD tashqi brokerga yuborilgandan keyin
# broker va bizning xodimlar (peregruz, ED/CMR xodimlari, LD'ni ko'ra oladiganlar) izoh yozadi va
# fayl biriktiradi. Fayl shu LD'ga yuklangan bo'lishi kerak. Qarshi tomon ochguncha xabar "yangi";
# yangi xabar — qarshi tomonga qo'ng'iroqcha. Tomon: LD'ning brokeri (yoki faqat "Tashqi broker"
# roli) — Broker; qolganlar — Bizning xodim.

import frappe
from frappe import _
from frappe.utils import get_fullname

from logistika.erp_for_logistics import ld_ruxsat, topshiriq

DOCTYPE = "LD Xabar"
LD = "Logistic Documentation"
BROKER_SIDE, OUR_SIDE = "Broker", "Bizning xodim"
REALTIME_EVENT = "ld_xabar"


def _ld(name):
	doc = frappe.get_doc(LD, name)
	doc.check_permission("read")
	if not doc.broker:
		frappe.throw(_("Yozishma LD tashqi brokerga yuborilgandan keyin ochiladi"))
	return doc


def side(doc):
	user = frappe.session.user
	return BROKER_SIDE if user == doc.broker or ld_ruxsat._only_broker(user) else OUR_SIDE


def _file_names(urls):
	names = {}
	for url, fname in frappe.get_all("File", filters={"file_url": ["in", list(urls) or [""]]}, fields=["file_url", "file_name"], order_by="creation asc", as_list=True):
		names.setdefault(url, fname)
	return names


@frappe.whitelist()
def messages(name):
	"""Yozishma (eskisi tepada); qarshi tomonning xabarlari o'qildi deb belgilanadi."""
	doc = _ld(name)
	me = side(doc)
	rows = frappe.get_all(DOCTYPE, filters={"logistic_documentation": doc.name}, fields=["name", "tomon", "kim", "matn", "fayl", "creation", "oqildi"], order_by="creation asc")
	unread = [r.name for r in rows if r.tomon != me and not r.oqildi]
	if unread:
		frappe.db.set_value(DOCTYPE, {"name": ["in", unread]}, "oqildi", 1, update_modified=False)
	names = _file_names({r.fayl for r in rows if r.fayl})
	return [
		{
			"name": r.name,
			"tomon": r.tomon,
			"meniki": r.tomon == me,
			"kim_nomi": get_fullname(r.kim),
			"matn": r.matn,
			"fayl": r.fayl,
			"fayl_nomi": names.get(r.fayl) or (r.fayl or "").rsplit("/", 1)[-1],
			"vaqt": r.creation,
		}
		for r in rows
	]


@frappe.whitelist()
def unread_count(name):
	doc = _ld(name)
	return frappe.db.count(DOCTYPE, {"logistic_documentation": doc.name, "tomon": ["!=", side(doc)], "oqildi": 0})


def _our_users(doc):
	from logistika.erp_for_logistics.doctype.logistic_documentation import logistic_documentation as m

	return [u for u in m._step_users("peregruz", "ed_cmr") if u and u != doc.broker]


@frappe.whitelist(methods=["POST"])
def send(name, matn=None, fayl=None):
	doc = _ld(name)
	me = side(doc)
	matn = (matn or "").strip()
	if not matn and not fayl:
		frappe.throw(_("Izoh yozing yoki fayl biriktiring"))
	if fayl and not frappe.db.exists("File", {"file_url": fayl, "attached_to_doctype": LD, "attached_to_name": doc.name}):
		frappe.throw(_("Fayl shu hujjatga yuklanmagan"))
	msg = frappe.get_doc({"doctype": DOCTYPE, "logistic_documentation": doc.name, "order": doc.order, "tomon": me, "kim": frappe.session.user, "matn": matn, "fayl": fayl})
	msg.insert(ignore_permissions=True)

	text = matn[:80] if matn else "📎 " + _file_names([fayl]).get(fayl, fayl.rsplit("/", 1)[-1])
	to = _our_users(doc) if me == BROKER_SIDE else [doc.broker]
	topshiriq.notify_users(LD, doc.name, [u for u in to if u and u != frappe.session.user], f"💬 {doc.name} ({doc.order}, {doc.kz_truck}): {text}")
	frappe.publish_realtime(REALTIME_EVENT, {"ld": doc.name}, doctype=LD, docname=doc.name, after_commit=True)
	return {"name": msg.name}


def save_file(name, filename, content):
	"""Yozishma fayli — LD'ga yopiq biriktiriladi. Tashqi brokerda LD'ga yozish huquqi yo'q, shuning
	uchun oddiy upload_file emas: LD'ni o'qiy olsa va LD brokerga yuborilgan bo'lsa yetarli."""
	doc = _ld(name)
	f = frappe.get_doc({"doctype": "File", "file_name": filename, "content": content, "attached_to_doctype": LD, "attached_to_name": doc.name, "is_private": 1})
	f.insert(ignore_permissions=True)
	return f.file_url


@frappe.whitelist(methods=["POST"])
def upload(name):
	f = (frappe.request.files or {}).get("file") if frappe.request else None
	if not f:
		frappe.throw(_("Fayl tanlanmagan"))
	return {"file_url": save_file(name, f.filename, f.stream.read())}


def chat_files(ld_name):
	"""Yozishmadagi fayllar — broker ularni ocha oladi (ld_ruxsat.file_permission)."""
	return set(frappe.get_all(DOCTYPE, filters={"logistic_documentation": ld_name, "fayl": ["is", "set"]}, pluck="fayl"))
