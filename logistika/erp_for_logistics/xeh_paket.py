# Copyright (c) 2026, sardorbek qamchibekov and contributors
# For license information, please see license.txt

# Xitoy Eksport Paketi (2026-12-03, spec docs/superpowers/specs/2026-12-03-ld-xeh-zavod-qatorlari-design.md):
# Order + KZ fura bo'yicha bitta yig'uvchi hujjat. Har zavod (pekin list) eksport hujjati (XEH) —
# bitta qator; holat XEH'dan ko'chiriladi. Amallar (litsenziya, brokerga, broker hujjati, kim
# to'laydi) — o'sha qatorning XEH'ida, mavjud XEH tekshiruvlari bilan; ommaviy amal belgilangan
# qatorlarga birma-bir (bittasi xato bo'lsa qolganlari bajariladi).
#
# Hujjatlar (2026-12-09): paketga bir nechta turdagi hujjat yuklanadi (turlar — Logistika Settings);
# bitta fayl tanlangan bir nechta zavod qatoriga biriktiriladi. Zip yuklansa — ichidagi har fayl
# alohida hujjat bo'ladi. Fayl almashtirilsa yoki olib tashlansa — u biriktirilgan hamma qatorlarda.

import frappe
from frappe import _

PAKET = "Xitoy Eksport Paketi"
QATOR = "Xitoy Eksport Paketi Qator"
XEH = "Xitoy Eksport Hujjati"
FAYL = "Xitoy Eksport Fayl"
DOC_FIELDS = ("litsenziyalar", "qoshimcha_hujjatlar")
DEFAULT_DOC_TYPES = ("Litsenziya", "Invoys", "Shartnoma", "Packing list", "Sertifikat", "Boshqa")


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
	refresh_holat(doc.name)
	return doc.name


# Paket holati (2026-12-12): zavodlar (XEH) holatidan eng shoshilinchi — sarlavhada va ro'yxatda ko'rinadi.
HOLAT_TARTIBI = ("Qo'shimcha hujjat kerak", "Qoralama", "To'lovchi tanlanmoqda", "Brokerda", "Yakunlandi", "Biz qilmaymiz")


def paket_holat(statuses):
	present = set(statuses)
	return next((s for s in HOLAT_TARTIBI if s in present), None)


def refresh_holat(paket):
	statuses = frappe.get_all(QATOR, filters={"parent": paket, "parenttype": PAKET}, pluck="status")
	holat = paket_holat(statuses)
	if frappe.db.get_value(PAKET, paket, "holat") != holat:
		frappe.db.set_value(PAKET, paket, "holat", holat, update_modified=False)


def sync_status(xeh):
	"""XEH saqlanganda — paket qatorlaridagi holat, zavod va raqam."""
	frappe.db.sql(
		f"""update `tab{QATOR}` set status = %s, zavod = %s, pekin_raqami = %s where xitoy_eksport_hujjati = %s""",
		(xeh.status, xeh.xitoy_postavshik, xeh.pekin_raqami, xeh.name),
	)
	for paket in frappe.get_all(QATOR, filters={"xitoy_eksport_hujjati": xeh.name, "parenttype": PAKET}, pluck="parent", distinct=True):
		refresh_holat(paket)


def remove_xeh(xeh_name):
	"""Qoralama XEH o'chirilganda (on_trash, havola tekshiruvidan oldin): paket qatori o'chadi,
	bo'sh qolgan paket ham."""
	parents = frappe.get_all(QATOR, filters={"xitoy_eksport_hujjati": xeh_name, "parenttype": PAKET}, pluck="parent", distinct=True)
	frappe.db.delete(QATOR, {"xitoy_eksport_hujjati": xeh_name, "parenttype": PAKET})
	for parent in parents:
		if not frappe.db.count(QATOR, {"parent": parent, "parenttype": PAKET}):
			frappe.delete_doc(PAKET, parent, ignore_permissions=True, force=True)
		else:
			refresh_holat(parent)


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
				"qilinmaydi_izoh": x.get("qilinmaydi_izoh"),
				"ed": _ed_for_broker(x),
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


def _ed_for_broker(x):
	"""Broker yuklagan ED (yopiq saqlovdagi fayl) — faqat brokerga (ichki logistikaga Yakunlandi'gacha yopiq)."""
	if not set(frappe.get_roles()) & {"Broker", "System Manager"}:
		return None
	return frappe.db.get_value(_xm().HOLDER, {"hujjat": x.name}, "fayl")


def _file_names(urls):
	names = {}
	for url, fname in frappe.get_all("File", filters={"file_url": ["in", list(urls) or [""]]}, fields=["file_url", "file_name"], order_by="creation asc", as_list=True):
		names.setdefault(url, fname)  # birinchi yozuv — foydalanuvchi yuklagan asl nom
	return names


def _files(x):
	"""Yuklangan hujjatlar — jadvalda havola bo'lib ko'rinadi (2026-12-08); turi bilan (2026-12-09)."""
	pairs = [(f.get("turi") or "Litsenziya", f.fayl) for f in x.get("litsenziyalar") or []] + [
		(f.get("turi") or "Qo'shimcha hujjat", f.fayl) for f in x.get("qoshimcha_hujjatlar") or []
	]
	names = _file_names({u for _t, u in pairs if u})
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


def _own_rows(doc, xehs):
	xehs = frappe.parse_json(xehs) if isinstance(xehs, str) else list(xehs or [])
	own = {r.xitoy_eksport_hujjati for r in doc.get("qatorlar") or []}
	if not xehs or any(x not in own for x in xehs):
		frappe.throw(_("Qatorlar shu paketdan tanlanishi kerak"))
	return xehs


def _each(xehs, fn):
	"""Har qatorga alohida (savepoint): bittasi xato bo'lsa — qolganlari bajariladi."""
	ok, xato = [], []
	for x in xehs:
		frappe.db.savepoint("xeh_bulk")
		try:
			fn(x)
			ok.append(x)
		except Exception as e:
			frappe.db.rollback(save_point="xeh_bulk")
			xato.append({"xeh": x, "sabab": frappe.utils.strip_html(str(e)) or _("Xato")})
			frappe.clear_last_message()
	return {"ok": ok, "xato": xato}


@frappe.whitelist()
def bulk(name, action, xehs, fayl=None, kim_tolaydi=None, izoh=None, zavod_summa=None, mijoz_summa=None, valyuta=None):
	"""Belgilangan qatorlarga bitta amal: license (bitta fayl), send (brokerga), payer (kim to'laydi —
	har qatorga shu summalar), skip ("Biz qilmaymiz" — izoh bilan), ed_ready (broker: "ED tayyor")."""
	xm = _xm()
	xehs = _own_rows(_paket(name), xehs)
	actions = {
		"license": lambda x: add_license(x, fayl),
		"send": lambda x: xm.send_to_broker(x),
		"payer": lambda x: xm.set_payer(x, kim_tolaydi, zavod_summa, mijoz_summa, valyuta),
		"skip": lambda x: xm.skip(x, izoh),
		"ed_ready": lambda x: xm.ed_ready(x),
	}
	if action not in actions:
		frappe.throw(_("Noma'lum amal"))
	if action == "skip" and not (izoh or "").strip():
		frappe.throw(_("Nega qilmasligimiz izohini yozing"))
	return _each(xehs, actions[action])


@frappe.whitelist(methods=["POST"])
def upload_ed(name, fayl, xehs):
	"""Broker bitta ED faylini belgilangan zavod qatorlariga birdan yuklaydi (2026-12-09). Fayl
	qatorlardan birining yopiq saqlovida bo'lishi kerak (paketga emas — paket ichki logistikaga ochiq);
	qolganlarining yopiq saqloviga nusxasi biriktiriladi. Holat o'zgarmaydi — "ED tayyor" alohida."""
	from logistika.erp_for_logistics import topshiriq

	xm = _xm()
	xm._require_role(xm.BROKER)
	xehs = _own_rows(_paket(name), xehs)
	holders = dict(frappe.get_all(xm.HOLDER, filters={"hujjat": ["in", xehs]}, fields=["hujjat", "name"], as_list=True))
	if not (fayl and frappe.db.exists("File", {"file_url": fayl, "attached_to_doctype": xm.HOLDER, "attached_to_name": ["in", list(holders.values()) or [""]], "is_private": 1})):
		frappe.throw(_("ED faylini \"ED yuklash\" oynasi orqali yopiq (private) holda yuklang"))

	def attach(x):
		holder = xm.prepare_export_upload(x)
		if not frappe.db.exists("File", {"file_url": fayl, "attached_to_doctype": xm.HOLDER, "attached_to_name": holder}):
			topshiriq.release_file(fayl, xm.HOLDER, xm.HOLDER, holder, "fayl")
		xm.upload_export_document(x, fayl)

	return _each(xehs, attach)


# ---------------------------------------------------------------- hujjatlar (2026-12-09) ----------


@frappe.whitelist()
def doc_types():
	"""Eksport hujjat turlari — Logistika Settings (har qatorda bittasi); bo'sh bo'lsa standart ro'yxat."""
	raw = frappe.db.get_single_value("Logistika Settings", "eksport_hujjat_turlari") or ""
	types = list(dict.fromkeys(t.strip() for t in raw.splitlines() if t.strip()))
	return types or list(DEFAULT_DOC_TYPES)


def _require_logistics():
	xm = _xm()
	xm._require_role(xm.LOGISTIKA)


def _paket_file(name, fayl):
	if not (fayl and frappe.db.exists("File", {"file_url": fayl, "attached_to_doctype": PAKET, "attached_to_name": name})):
		frappe.throw(_("Faylni shu paketning o'ziga yuklang"))
	return frappe.get_doc("File", {"file_url": fayl, "attached_to_doctype": PAKET, "attached_to_name": name})


def _unpack(file):
	"""Zip — ichidagi har fayl alohida (paketga biriktiriladi, zip o'chadi); boshqasi — o'zi."""
	if not (file.file_url or "").lower().endswith(".zip"):
		return [file.file_url]
	from logistika.erp_for_logistics import topshiriq

	with topshiriq.as_system():
		children = file.unzip()
	if not children:
		frappe.throw(_("Zip ichida fayl yo'q"))
	return [c.file_url for c in children]


@frappe.whitelist(methods=["POST"])
def add_documents(name, fayl, turi, xehs):
	"""Paketga yuklangan faylni (zip bo'lsa — ichidagi har faylni) tanlangan zavod qatorlariga turi bilan
	biriktiradi: qoralamada — litsenziyalar, broker so'raganda — qo'shimcha hujjatlar."""
	xm = _xm()
	_require_logistics()
	doc = _paket(name)
	xehs = _own_rows(doc, xehs)
	if turi not in doc_types():
		frappe.throw(_("Hujjat turini ro'yxatdan tanlang"))
	urls = _unpack(_paket_file(name, fayl))

	def attach(x):
		status = frappe.db.get_value(XEH, x, "status")
		field = {xm.QORALAMA: "litsenziyalar", xm.QOSHIMCHA: "qoshimcha_hujjatlar"}.get(status)
		if not field:
			frappe.throw(_('Hujjat "{0}" holatida — hujjat qo\'shib bo\'lmaydi').format(_(status)))
		x_doc = xm._load(x, (status,), xm.LOGISTIKA)
		have = {f.fayl for f in x_doc.get(field) or []}
		for url in urls:
			if url not in have:
				x_doc.append(field, {"fayl": url, "turi": turi})
		x_doc.flags.ignore_permissions = True
		x_doc.save()

	return {**_each(xehs, attach), "fayllar": urls}


@frappe.whitelist()
def package_documents(name):
	"""Paketdagi hujjatlar — fayl bo'yicha: turi, qaysi zavod qatorlarida."""
	doc = _paket(name)
	rows = [r.xitoy_eksport_hujjati for r in doc.get("qatorlar") or []]
	items = frappe.get_all(
		FAYL,
		filters={"parenttype": XEH, "parent": ["in", rows or [""]], "parentfield": ["in", DOC_FIELDS]},
		fields=["parent", "parentfield", "fayl", "turi"],
		order_by="creation asc, idx asc",
	)
	zavod = dict(frappe.get_all(XEH, filters={"name": ["in", rows or [""]]}, fields=["name", "xitoy_postavshik"], as_list=True))
	names = _file_names({i.fayl for i in items if i.fayl})
	out = {}
	for i in items:
		if not i.fayl:
			continue
		d = out.setdefault(
			i.fayl,
			{"url": i.fayl, "nomi": names.get(i.fayl) or i.fayl.rsplit("/", 1)[-1], "turi": i.turi or ("Litsenziya" if i.parentfield == "litsenziyalar" else "Qo'shimcha hujjat"), "xehs": [], "zavodlar": []},
		)
		if i.parent not in d["xehs"]:
			d["xehs"].append(i.parent)
			d["zavodlar"].append(zavod.get(i.parent) or i.parent)
	return list(out.values())


def _rows_with(name, url):
	doc = _paket(name)
	rows = [r.xitoy_eksport_hujjati for r in doc.get("qatorlar") or []]
	return frappe.get_all(
		FAYL,
		filters={"parenttype": XEH, "parent": ["in", rows or [""]], "parentfield": ["in", DOC_FIELDS], "fayl": url},
		fields=["name", "parent", "parentfield"],
	)


@frappe.whitelist(methods=["POST"])
def replace_document(name, old_url, new_url):
	"""Hujjatni almashtirish — u biriktirilgan hamma zavod qatorlarida (broker ko'rib chiqayotgan
	bo'lsa ham; brokerga xabar boradi). To'lov bosqichiga o'tgan qatorlar o'zgarmaydi."""
	xm = _xm()
	_require_logistics()
	_paket_file(name, new_url)
	if new_url.lower().endswith(".zip"):
		frappe.throw(_("Almashtirish uchun bitta fayl tanlang (zip emas)"))
	rows = _rows_with(name, old_url)
	if not rows:
		frappe.throw(_("Bu hujjat paket qatorlarida topilmadi"))
	allowed = (xm.QORALAMA, xm.QOSHIMCHA, xm.BROKERDA)
	changed, skipped = [], []
	for r in rows:
		x = frappe.get_doc(XEH, r.parent)
		if x.status not in allowed:
			skipped.append(r.parent)
			continue
		frappe.db.set_value(FAYL, r.name, "fayl", new_url)
		x.add_comment("Info", _("Hujjat almashtirildi: {0} → {1}").format(old_url.rsplit("/", 1)[-1], new_url.rsplit("/", 1)[-1]))
		if x.status == xm.BROKERDA:
			xm.notify(x, xm.BROKER, _("ichki logistika hujjatni almashtirdi"))
		changed.append(r.parent)
	if not changed:
		frappe.throw(_("Hujjat biriktirilgan qatorlar to'lov bosqichida — almashtirib bo'lmaydi"))
	return {"ok": changed, "skipped": skipped}


@frappe.whitelist(methods=["POST"])
def remove_document(name, url):
	"""Hujjatni olib tashlash — qoralama (litsenziyalar) va broker so'ragan (qo'shimcha) qatorlardan."""
	xm = _xm()
	_require_logistics()
	editable = {"litsenziyalar": xm.QORALAMA, "qoshimcha_hujjatlar": xm.QOSHIMCHA}
	by_xeh = {}
	for r in _rows_with(name, url):
		by_xeh.setdefault(r.parent, set()).add(r.parentfield)

	def drop(x):
		x_doc = frappe.get_doc(XEH, x)
		fields = [f for f in by_xeh[x] if editable[f] == x_doc.status]
		if not fields:
			frappe.throw(_('Hujjat "{0}" holatida — olib tashlab bo\'lmaydi').format(_(x_doc.status)))
		for f in fields:
			x_doc.set(f, [row for row in x_doc.get(f) if row.fayl != url])
		x_doc.flags.ignore_permissions = True
		x_doc.save()

	return _each(sorted(by_xeh), drop)


@frappe.whitelist()
def paket_of(xeh):
	"""XEH formasidagi "Paket" tugmasi uchun — shu XEH qatori bor paketlar."""
	frappe.get_doc(XEH, xeh).check_permission("read")
	return frappe.get_all(QATOR, filters={"xitoy_eksport_hujjati": xeh, "parenttype": PAKET}, pluck="parent", distinct=True)
