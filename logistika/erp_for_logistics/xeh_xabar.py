# Copyright (c) 2026, sardorbek qamchibekov and contributors
# For license information, please see license.txt

# Eksport hujjati yozishmasi (2026-12-08, WeChat o'rniga): Xitoy Eksport Paketi jadvalidagi har zavod
# qatori (XEH) bo'yicha broker va ichki logistika izoh yozadi, fayl biriktiradi. Fayl XEH'ga yoki
# uning paketiga yuklangan bo'lishi kerak. Qarshi tomon ochguncha xabar "yangi"; yangi xabar —
# qarshi tomon rolidagilarga qo'ng'iroqcha va "Mening ishim"da ro'yxat.

import frappe
from frappe import _
from frappe.utils import get_fullname

from logistika.erp_for_logistics import topshiriq

DOCTYPE = "Xitoy Eksport Xabar"
XEH = "Xitoy Eksport Hujjati"
PAKET, QATOR = "Xitoy Eksport Paketi", "Xitoy Eksport Paketi Qator"
BROKER_SIDE, LOG_SIDE = "Broker", "Ichki logistika"
BROKER_ROLE, LOG_ROLE = "Broker", "Ichki logistika bo'limi"
REALTIME_EVENT = "xeh_xabar"


def my_side():
	"""Joriy foydalanuvchi qaysi tomonda: faqat Broker roli — broker; ichki logistika yoki System
	Manager — ichki logistika; boshqalar — yozishmada yo'q (None)."""
	roles = set(frappe.get_roles())
	if roles & {LOG_ROLE, "System Manager"}:
		return LOG_SIDE
	if BROKER_ROLE in roles:
		return BROKER_SIDE
	return None


def _side_for(xeh):
	side = my_side()
	if not side:
		raise frappe.PermissionError(_("Yozishma faqat broker va ichki logistika uchun"))
	if not frappe.db.exists(XEH, xeh):
		frappe.throw(_("Eksport hujjati topilmadi"))
	return side


def paket_of(xeh):
	return frappe.db.get_value(QATOR, {"xitoy_eksport_hujjati": xeh, "parenttype": PAKET}, "parent")


def _file_names(urls):
	names = {}
	for url, fname in frappe.get_all("File", filters={"file_url": ["in", list(urls) or [""]]}, fields=["file_url", "file_name"], order_by="creation asc", as_list=True):
		names.setdefault(url, fname)
	return names


@frappe.whitelist()
def messages(xeh):
	"""Yozishma (eskisi tepada); qarshi tomonning xabarlari o'qildi deb belgilanadi."""
	side = _side_for(xeh)
	rows = frappe.get_all(DOCTYPE, filters={"xitoy_eksport_hujjati": xeh}, fields=["name", "tomon", "kim", "matn", "fayl", "creation", "oqildi"], order_by="creation asc")
	unread = [r.name for r in rows if r.tomon != side and not r.oqildi]
	if unread:
		frappe.db.set_value(DOCTYPE, {"name": ["in", unread]}, "oqildi", 1, update_modified=False)
	names = _file_names({r.fayl for r in rows if r.fayl})
	return [
		{
			"name": r.name,
			"tomon": r.tomon,
			"meniki": r.tomon == side,
			"kim_nomi": get_fullname(r.kim),
			"matn": r.matn,
			"fayl": r.fayl,
			"fayl_nomi": names.get(r.fayl) or (r.fayl or "").rsplit("/", 1)[-1],
			"vaqt": r.creation,
		}
		for r in rows
	]


@frappe.whitelist(methods=["POST"])
def send(xeh, matn=None, fayl=None):
	side = _side_for(xeh)
	matn = (matn or "").strip()
	if not matn and not fayl:
		frappe.throw(_("Izoh yozing yoki fayl biriktiring"))
	if fayl:
		from logistika.erp_for_logistics.xeh_paket import _require_file

		_require_file(fayl, xeh)
	doc = frappe.get_doc({"doctype": DOCTYPE, "xitoy_eksport_hujjati": xeh, "tomon": side, "kim": frappe.session.user, "matn": matn, "fayl": fayl})
	doc.insert(ignore_permissions=True)

	x = frappe.db.get_value(XEH, xeh, ["order", "xitoy_postavshik"], as_dict=True)
	paket = paket_of(xeh)
	text = matn[:80] if matn else "📎 " + _file_names([fayl]).get(fayl, fayl.rsplit("/", 1)[-1])
	other_role = LOG_ROLE if side == BROKER_SIDE else BROKER_ROLE
	topshiriq.notify_users(
		PAKET if paket else XEH, paket or xeh, topshiriq.role_users(other_role), f"💬 {x.xitoy_postavshik or xeh} ({x.order}): {text}"
	)
	if paket:
		frappe.publish_realtime(REALTIME_EVENT, {"xeh": xeh}, doctype=PAKET, docname=paket, after_commit=True)
	return {"name": doc.name}


def counts(xehs, side):
	"""{xeh: {"jami": n, "yangi": qarshi tomondan o'qilmagan}}."""
	if not xehs:
		return {}
	rows = frappe.db.sql(
		f"""select xitoy_eksport_hujjati, count(*), sum(tomon != %s and oqildi = 0) from `tab{DOCTYPE}`
		where xitoy_eksport_hujjati in %s group by xitoy_eksport_hujjati""",
		(side or "", tuple(xehs)),
	)
	return {x: {"jami": int(n), "yangi": int(new or 0) if side else 0} for x, n, new in rows}


def unread(side):
	"""Qarshi tomondan kelgan o'qilmagan xabarlar — XEH bo'yicha: soni, oxirgi xabar, eng eski vaqt."""
	rows = frappe.get_all(
		DOCTYPE, filters={"tomon": ["!=", side], "oqildi": 0}, fields=["xitoy_eksport_hujjati", "matn", "fayl", "creation"], order_by="creation asc"
	)
	out = {}
	for r in rows:
		item = out.setdefault(r.xitoy_eksport_hujjati, {"soni": 0, "since": r.creation, "oxirgi": ""})
		item["soni"] += 1
		item["oxirgi"] = r.matn or "📎 " + (r.fayl or "").rsplit("/", 1)[-1]
	return out


@frappe.whitelist()
def paket_counts(pakets):
	"""Paketlar ro'yxatidagi 💬 belgisi (2026-12-09): {paket: {"jami", "yangi"}} — paket ichidagi hamma
	zavod qatorlari yozishmasi; "yangi" — qarshi tomondan, hali ochilmagan."""
	side = my_side()
	if not side:
		raise frappe.PermissionError(_("Yozishma faqat broker va ichki logistika uchun"))
	pakets = frappe.parse_json(pakets) if isinstance(pakets, str) else list(pakets or [])
	rows = frappe.get_all(QATOR, filters={"parenttype": PAKET, "parent": ["in", pakets or [""]]}, fields=["parent", "xitoy_eksport_hujjati"])
	per_xeh = counts([r.xitoy_eksport_hujjati for r in rows], side)
	out = {p: {"jami": 0, "yangi": 0} for p in pakets}
	for r in rows:
		c = per_xeh.get(r.xitoy_eksport_hujjati)
		if c:
			out[r.parent]["jami"] += c["jami"]
			out[r.parent]["yangi"] += c["yangi"]
	return out
