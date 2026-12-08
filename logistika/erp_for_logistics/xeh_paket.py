# Copyright (c) 2026, sardorbek qamchibekov and contributors
# For license information, please see license.txt

# Xitoy Eksport Paketi (2026-12-03, spec docs/superpowers/specs/2026-12-03-ld-xeh-zavod-qatorlari-design.md):
# Order + KZ fura bo'yicha bitta yig'uvchi hujjat. Har zavod (pekin list) eksport hujjati (XEH) —
# bitta qator; holat XEH'dan ko'chiriladi. Amallar (litsenziya, brokerga, broker hujjati, kim
# to'laydi) — o'sha qatorning XEH'ida, mavjud XEH tekshiruvlari bilan; ommaviy amal belgilangan
# qatorlarga birma-bir (bittasi xato bo'lsa qolganlari bajariladi).

import frappe
from frappe import _

PAKET = "Xitoy Eksport Paketi"
QATOR = "Xitoy Eksport Paketi Qator"
XEH = "Xitoy Eksport Hujjati"


def _xm():
	from logistika.erp_for_logistics.doctype.xitoy_eksport_hujjati import xitoy_eksport_hujjati

	return xitoy_eksport_hujjati


def ensure(order, kz_truck, xeh_name):
	"""Paket (yo'q bo'lsa yaratiladi) va shu XEH qatori; paket nomini qaytaradi."""
	if not (order and kz_truck and xeh_name):
		return None
	name = frappe.db.get_value(PAKET, {"order": order, "kz_truck": kz_truck})
	doc = frappe.get_doc(PAKET, name) if name else frappe.get_doc({"doctype": PAKET, "order": order, "kz_truck": kz_truck})
	if any(r.xitoy_eksport_hujjati == xeh_name for r in doc.get("qatorlar") or []):
		return doc.name
	xeh = frappe.db.get_value(XEH, xeh_name, ["ichki_deklaratsiya", "xitoy_postavshik", "pekin_raqami", "status"], as_dict=True)
	doc.append(
		"qatorlar",
		{"xitoy_eksport_hujjati": xeh_name, "ichki_deklaratsiya": xeh.ichki_deklaratsiya, "zavod": xeh.xitoy_postavshik, "pekin_raqami": xeh.pekin_raqami, "status": xeh.status},
	)
	doc.flags.from_system = True
	doc.flags.ignore_permissions = True
	doc.save()
	return doc.name


def sync_status(xeh):
	"""XEH saqlanganda — paket qatorlaridagi holat, zavod va raqam."""
	frappe.db.sql(
		f"""update `tab{QATOR}` set status = %s, zavod = %s, pekin_raqami = %s where xitoy_eksport_hujjati = %s""",
		(xeh.status, xeh.xitoy_postavshik, xeh.pekin_raqami, xeh.name),
	)


def remove_xeh(xeh_name):
	"""Qoralama XEH o'chirilganda (on_trash, havola tekshiruvidan oldin): paket qatori o'chadi,
	bo'sh qolgan paket ham."""
	parents = frappe.get_all(QATOR, filters={"xitoy_eksport_hujjati": xeh_name, "parenttype": PAKET}, pluck="parent", distinct=True)
	frappe.db.delete(QATOR, {"xitoy_eksport_hujjati": xeh_name, "parenttype": PAKET})
	for parent in parents:
		if not frappe.db.count(QATOR, {"parent": parent, "parenttype": PAKET}):
			frappe.delete_doc(PAKET, parent, ignore_permissions=True, force=True)


def _paket(name, ptype="read"):
	doc = frappe.get_doc(PAKET, name)
	doc.check_permission(ptype)
	return doc


@frappe.whitelist()
def board(name):
	"""Forma jadvali: har qator — XEH holati, litsenziyalar, broker qaytarishi, to'lovchi va
	(Yakunlandi bo'lsa) ichki eksport hujjati. Foydalanuvchi ko'ra olmaydigan XEH maydonlari bo'sh."""
	from logistika.erp_for_logistics import xeh_xabar

	doc = _paket(name)
	chat = xeh_xabar.counts([r.xitoy_eksport_hujjati for r in doc.get("qatorlar") or []], xeh_xabar.my_side())
	result = []
	for r in doc.get("qatorlar") or []:
		if not frappe.db.exists(XEH, r.xitoy_eksport_hujjati):
			continue
		x = frappe.get_doc(XEH, r.xitoy_eksport_hujjati)
		x.apply_fieldlevel_read_permissions()
		last = (x.get("qaytarishlar") or [None])[-1]
		result.append(
			{
				"xeh": x.name,
				"zavod": x.xitoy_postavshik,
				"ichki_deklaratsiya": x.ichki_deklaratsiya,
				"pekin_raqami": x.pekin_raqami,
				"status": x.status,
				"litsenziyalar": len(x.get("litsenziyalar") or []),
				"litsenziya_fayllar": [f.fayl for f in x.get("litsenziyalar") or []],
				"qoshimcha": len(x.get("qoshimcha_hujjatlar") or []),
				"qaytarish": {"sabab": last.sabab, "izoh": last.izoh} if last else None,
				"kim_tolaydi": x.get("kim_tolaydi"),
				"tolovchi": x.get("tolovchi"),
				"natija": x.eksport_hujjat_natija if x.status == _xm().YAKUN else None,
				"hujjatlar": _files(x),
				"xabar": chat.get(x.name, {"jami": 0, "yangi": 0}),
			}
		)
	return result


def _files(x):
	"""Yuklangan litsenziya va qo'shimcha hujjatlar — jadvalda havola bo'lib ko'rinadi (2026-12-08)."""
	pairs = [("Litsenziya", f.fayl) for f in x.get("litsenziyalar") or []] + [("Qo'shimcha hujjat", f.fayl) for f in x.get("qoshimcha_hujjatlar") or []]
	names = {}
	for url, fname in frappe.get_all("File", filters={"file_url": ["in", [u for _t, u in pairs if u] or [""]]}, fields=["file_url", "file_name"], order_by="creation asc", as_list=True):
		names.setdefault(url, fname)  # birinchi yozuv — foydalanuvchi yuklagan asl nom
	return [{"tur": tur, "url": url, "nomi": names.get(url) or url.rsplit("/", 1)[-1]} for tur, url in pairs if url]


def _require_file(fayl, xeh_name):
	"""Fayl shu XEH'ga yoki uni o'z ichiga olgan paketga biriktirilgan bo'lishi kerak."""
	parents = [(XEH, xeh_name)] + [(PAKET, p) for p in frappe.get_all(QATOR, filters={"xitoy_eksport_hujjati": xeh_name}, pluck="parent")]
	for doctype, docname in parents:
		if fayl and frappe.db.exists("File", {"file_url": fayl, "attached_to_doctype": doctype, "attached_to_name": docname}):
			return
	frappe.throw(_("Fayl shu eksport hujjatiga yoki uning paketiga yuklangan bo'lishi kerak"))


def _append_file(xeh_name, fayl, field, statuses):
	xm = _xm()
	doc = xm._load(xeh_name, statuses, xm.LOGISTIKA)
	_require_file(fayl, xeh_name)
	if fayl not in {f.fayl for f in doc.get(field) or []}:
		doc.append(field, {"fayl": fayl})
		doc.flags.ignore_permissions = True
		doc.save()
	return {"ok": True}


@frappe.whitelist()
def add_license(xeh, fayl):
	return _append_file(xeh, fayl, "litsenziyalar", (_xm().QORALAMA,))


@frappe.whitelist()
def add_extra(xeh, fayl):
	return _append_file(xeh, fayl, "qoshimcha_hujjatlar", (_xm().QOSHIMCHA,))


@frappe.whitelist()
def bulk(name, action, xehs, fayl=None, kim_tolaydi=None):
	"""Belgilangan qatorlarga bitta amal: license (bitta fayl), send (brokerga), payer (kim to'laydi)."""
	xm = _xm()
	doc = _paket(name)
	xehs = frappe.parse_json(xehs) if isinstance(xehs, str) else list(xehs or [])
	own = {r.xitoy_eksport_hujjati for r in doc.get("qatorlar") or []}
	if not xehs or any(x not in own for x in xehs):
		frappe.throw(_("Qatorlar shu paketdan tanlanishi kerak"))
	actions = {
		"license": lambda x: add_license(x, fayl),
		"send": lambda x: xm.send_to_broker(x),
		"payer": lambda x: xm.set_payer(x, kim_tolaydi),
	}
	if action not in actions:
		frappe.throw(_("Noma'lum amal"))
	ok, xato = [], []
	for x in xehs:
		frappe.db.savepoint("xeh_bulk")
		try:
			actions[action](x)
			ok.append(x)
		except Exception as e:
			frappe.db.rollback(save_point="xeh_bulk")
			xato.append({"xeh": x, "sabab": frappe.utils.strip_html(str(e)) or _("Xato")})
			frappe.clear_last_message()
	return {"ok": ok, "xato": xato}


@frappe.whitelist()
def paket_of(xeh):
	"""XEH formasidagi "Paket" tugmasi uchun — shu XEH qatori bor paketlar."""
	frappe.get_doc(XEH, xeh).check_permission("read")
	return frappe.get_all(QATOR, filters={"xitoy_eksport_hujjati": xeh, "parenttype": PAKET}, pluck="parent", distinct=True)
