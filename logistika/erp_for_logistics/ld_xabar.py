# Copyright (c) 2026, sardorbek qamchibekov and contributors
# For license information, please see license.txt

# LD yozishmasi (2026-12-10, Xitoy eksport hujjatidagi kabi): LD tashqi brokerga yuborilgandan keyin
# broker va bizning xodimlar (peregruz, ED/CMR xodimlari, LD'ni ko'ra oladiganlar) izoh yozadi va
# fayl biriktiradi. Fayl shu LD'ga yuklangan bo'lishi kerak. Tomon: LD'ning brokeri (yoki faqat
# "Tashqi broker" roli) — Broker; qolganlar — Bizning xodim.
# 2026-12-11: "o'qildi" har odamga alohida (LD Xabar Oqish — kim qaysi xabargacha ko'rgan); kim yozsa —
# LD'da ishlaydigan qolgan hammaga (broker, peregruz, ED/CMR, summa xodimi, shu LD'da yozganlar) qo'ng'iroqcha.

import frappe
from frappe import _
from frappe.utils import get_fullname

from logistika.erp_for_logistics import ld_order, ld_ruxsat, topshiriq

DOCTYPE = "LD Xabar"
READ = "LD Xabar Oqish"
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


def _step_people():
	from logistika.erp_for_logistics.doctype.logistic_documentation import logistic_documentation as m

	return [u for u in m._step_users("peregruz", "ed_cmr", "summa") if u]


def participants(doc):
	"""Shu LD'da ishlaydiganlar: broker, peregruz / ED-CMR / summa xodimlari va yozishmada yozganlar."""
	writers = frappe.get_all(DOCTYPE, filters={"logistic_documentation": doc.name}, pluck="kim", order_by="creation asc")
	return [u for u in dict.fromkeys([doc.broker, *_step_people(), *writers]) if u and u != "Guest"]


def _read_upto(ld, user):
	return frappe.db.get_value(READ, {"logistic_documentation": ld, "user": user}, "oqilgan")


def _mark_read(ld, user, upto):
	"""Foydalanuvchi shu xabargacha (yaratilgan vaqti) ko'rdi."""
	if not upto:
		return
	name = frappe.db.get_value(READ, {"logistic_documentation": ld, "user": user})
	if name:
		frappe.db.set_value(READ, name, "oqilgan", upto, update_modified=False)
	else:
		frappe.get_doc({"doctype": READ, "logistic_documentation": ld, "user": user, "oqilgan": upto}).insert(ignore_permissions=True)


def _new_filters(ld, user):
	filters = {"logistic_documentation": ld, "kim": ["!=", user]}
	upto = _read_upto(ld, user)
	if upto:
		filters["creation"] = [">", upto]
	return filters


@frappe.whitelist()
def messages(name):
	"""Yozishma (eskisi tepada); ochgan odam uchun hammasi o'qildi (boshqalarda yangi bo'lib turaveradi)."""
	doc = _ld(name)
	me = side(doc)
	rows = frappe.get_all(DOCTYPE, filters={"logistic_documentation": doc.name}, fields=["name", "tomon", "kim", "matn", "fayl", "creation", "oqildi"], order_by="creation asc")
	if rows:
		_mark_read(doc.name, frappe.session.user, rows[-1].creation)
	unread = [r.name for r in rows if r.tomon != me and not r.oqildi]  # "qarshi tomondan kimdir ochdi" (eski belgi)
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
	return frappe.db.count(DOCTYPE, _new_filters(doc.name, frappe.session.user))


def unread_for(user):
	""""Mening ishim" uchun: foydalanuvchi qatnashadigan LD'lardagi o'qilmagan xabarlar —
	{ld: {"soni", "since" (eng eskisi), "oxirgi" (matn), "kim" (oxirgi yozgan)}}."""
	rows = frappe.get_all(DOCTYPE, filters={"kim": ["!=", user]}, fields=["logistic_documentation", "kim", "matn", "fayl", "creation"], order_by="creation asc")
	if not rows:
		return {}
	lds = list({r.logistic_documentation for r in rows})
	upto = dict(frappe.get_all(READ, filters={"user": user, "logistic_documentation": ["in", lds]}, fields=["logistic_documentation", "oqilgan"], as_list=True))
	step = user in _step_people() and not ld_ruxsat._only_broker(user)
	wrote = set(frappe.get_all(DOCTYPE, filters={"kim": user, "logistic_documentation": ["in", lds]}, pluck="logistic_documentation"))
	mine = {d.name for d in frappe.get_all(LD, filters={"name": ["in", lds]}, fields=["name", "broker"]) if d.broker == user or step or d.name in wrote}
	out = {}
	for r in rows:
		ld = r.logistic_documentation
		if ld not in mine or (upto.get(ld) and r.creation <= upto[ld]):
			continue
		item = out.setdefault(ld, {"soni": 0, "since": r.creation})
		item["soni"] += 1
		item["oxirgi"] = (r.matn or "")[:80] or "📎 " + (r.fayl or "").rsplit("/", 1)[-1]
		item["kim"] = r.kim
	return out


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
	to = [u for u in participants(doc) if u != frappe.session.user]
	topshiriq.notify_users(LD, doc.name, to, f"💬 {doc.name} ({ld_order.label(doc)}, {doc.kz_truck}) — {get_fullname(frappe.session.user)}: {text}")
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
