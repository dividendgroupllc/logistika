# Copyright (c) 2026, sardorbek qamchibekov and contributors
# For license information, please see license.txt

# Pekin list bitta oynada (2026-12-02): Order Detail'dagi "📦 Pekin list yuklash" — fura va zavod
# tanlanadi, fayl Kimi orqali o'qiladi (pekin_list_import), shu yerda saqlanadi: shu fura + zavod
# uchun Ichki Deklaratsiya o'zi yaratiladi (bor bo'lsa — so'rab, qatorlari almashtiriladi). Zavod
# Order'da bo'lmasa Order'ga qo'shiladi; Order Detail'dagi "Zavodlar" pekin listlardan to'ladi.

import frappe
from frappe import _
from frappe.utils import cint, flt

from logistika.erp_for_logistics import furalar, zavodlar
from logistika.erp_for_logistics.pekin_list_import import FIELDS, NUMERIC_FIELDS, QADOQ_TURLARI

ID = "Ichki Deklaratsiya"
ITEM = "Internal Logistics Item"


def _clean(rows):
	rows = frappe.parse_json(rows) if isinstance(rows, str) else rows
	result = []
	for raw in rows or []:
		if not isinstance(raw, dict) or not str(raw.get("part_name") or "").strip():
			continue
		row = {"part_name": str(raw["part_name"]).strip()}
		for field in NUMERIC_FIELDS:
			if raw.get(field) not in (None, ""):
				row[field] = flt(raw[field])
		if raw.get("birlik"):
			row["birlik"] = raw["birlik"]
		if raw.get("qadoq_turi") in QADOQ_TURLARI:
			row["qadoq_turi"] = raw["qadoq_turi"]
		result.append(row)
	return result


def _check_zavod(zavod):
	if not zavod or not frappe.db.exists("Customer", zavod):
		frappe.throw(_("Zavodni tanlang"))
	group = frappe.db.get_single_value("Logistika Settings", "postavshik_customer_group")
	if group and frappe.db.get_value("Customer", zavod, "customer_group") != group:
		frappe.throw(_('Zavod "{0}" "{1}" guruhidan bo\'lishi kerak').format(zavod, group))


def _row_count(name):
	return frappe.db.count(ITEM, {"parent": name, "parenttype": ID})


@frappe.whitelist()
def save(order_detail, fura, zavod, rows, replace=0, raqam=None, file_url=None):
	"""Pekin list qatorlarini (Kimi o'qigan) fura + zavod + pekin list raqami (ixtiyoriy) bo'yicha
	saqlash (bitta zavodning bir nechta pekin listi bo'lishi mumkin). Shu raqamli pekin list bor va
	`replace` berilmagan bo'lsa — hech narsa o'zgarmaydi, {"exists": nom, "qatorlar": soni}
	qaytadi (brauzer "almashtirilsinmi?" deb so'raydi)."""
	frappe.has_permission("Order Detail", "read", doc=order_detail, throw=True)
	raqam = (raqam or "").strip()  # ixtiyoriy (2026-12-05): Kimi fayldan o'qiydi, bo'lmasa bo'sh
	clean = _clean(rows)
	if not clean:
		frappe.throw(_("Pekin list bo'sh — faylda mahsulot qatori topilmadi"))
	_check_zavod(zavod)
	_check_fura(order_detail, fura)
	existing = _existing(order_detail, fura, zavod, raqam)
	if existing and not cint(replace):
		return {"exists": existing, "qatorlar": _row_count(existing)}
	zavodlar.add_to_order(frappe.db.get_value("Order Detail", order_detail, "order"), zavod)
	return _store(order_detail, fura, zavod, raqam, clean, existing, file_url)


def _check_fura(order_detail, fura):
	if not fura or fura not in furalar.plates_of(order_detail):
		frappe.throw(_('"{0}" Order Detail\'ning Furalar jadvalida "{1}" furasi yo\'q').format(order_detail, fura or "-"))


def _existing(order_detail, fura, zavod, raqam):
	return frappe.db.get_value(
		ID,
		{"order_detail": order_detail, "xitoy_mashina_nomeri": fura, "xitoy_postavshik": zavod, "pekin_raqami": raqam or ["is", "not set"]},
	)


def _store(order_detail, fura, zavod, raqam, clean, existing=None, file_url=None):
	"""Pekin listni yaratish yoki (bor bo'lsa) qatorlarini almashtirish; file_url — Kimi o'qigan asl fayl (2026-12-12)."""
	if existing:
		doc = frappe.get_doc(ID, existing)
		doc.check_permission("write")
		doc.set("pekin_list", [])
	else:
		frappe.has_permission(ID, "create", throw=True)
		doc = frappe.get_doc({"doctype": ID, "order_detail": order_detail, "xitoy_mashina_nomeri": fura, "xitoy_postavshik": zavod, "pekin_raqami": raqam or None})
	for row in clean:
		doc.append("pekin_list", row)
	if file_url:
		doc.pekin_fayl = file_url
	doc.flags.from_upload = True  # mix zakazda ham ruxsat (formadan emas — oynadan)
	doc.save()
	return {"name": doc.name, "zavod": zavod, "raqam": raqam or "", "qatorlar": len(doc.pekin_list), "jami_tonna": flt(doc.jami_tonna, 3), "jami_kub": flt(doc.jami_kub, 3)}


def _order_of(order_detail):
	return frappe.db.get_value("Order Detail", order_detail, "order")


@frappe.whitelist()
def mix_info(order_detail):
	"""Oyna uchun: Order mix zakazmi va uning zavodlari (har qator tanlovi shulardan)."""
	frappe.has_permission("Order Detail", "read", doc=order_detail, throw=True)
	order = _order_of(order_detail)
	return {"mix": cint(frappe.db.get_value("Order", order, "mix_zakaz")), "zavodlar": zavodlar.order_zavodlar(order)}


@frappe.whitelist()
def save_mix(order_detail, fura, rows, replace=0, file_url=None, qoshish=0):
	"""Mix zakaz (2026-12-02): jadval — shu furaning BUTUN Loading List'i; har qatorda zavod va pekin
	list raqami (ixtiyoriy). Qatorlar (zavod, raqam) bo'yicha pekin listlarga saqlanadi: bor (zavod,
	raqam) pekin listi qatorlari almashtiriladi (nomi saqlanadi), yangisi yaratiladi, jadvalda qatori
	qolmagan pekin list o'chadi — saqlangandan keyin zavodni o'zgartirish shu. Furada pekin list bor
	va `replace` berilmagan bo'lsa — hech narsa o'zgarmaydi, {"exists": [...]} qaytadi (brauzer
	so'raydi). Zavod Order'da bo'lmasa (Xitoy zavodlari guruhidan bo'lsa) — Order'ga qo'shiladi.
	Bitta qatorda xato bo'lsa — hech biri saqlanmaydi.
	`qoshish` (2026-12-13, yangi fayl): jadval — furaning bir qismi; faqat jadvaldagi (zavod, raqam)
	pekin listlari yaratiladi yoki almashtiriladi, boshqalari o'zgarmaydi va so'ralmaydi."""
	frappe.has_permission("Order Detail", "read", doc=order_detail, throw=True)
	order = _order_of(order_detail)
	if not cint(frappe.db.get_value("Order", order, "mix_zakaz")):
		frappe.throw(_('"{0}" Order\'i mix zakaz emas').format(order))
	_check_fura(order_detail, fura)
	allowed = set(zavodlar.order_zavodlar(order))
	groups, yangi = {}, {}
	for i, raw in enumerate(frappe.parse_json(rows) if isinstance(rows, str) else rows or [], 1):
		clean = _clean([raw])
		if not clean:
			continue
		zavod = " ".join(str(raw.get("zavod") or "").split())[:140]
		if not zavod:
			frappe.throw(_("{0}-qator ({1}): zavodni tanlang").format(i, clean[0]["part_name"]))
		if zavod not in allowed:
			# 2026-12-02: zavod nomi fayldan — bor karta (katta-kichik harfsiz) yoki yangi (saqlanganda ochiladi).
			customer, xato = _find_zavod(zavod)
			if xato:
				frappe.throw(_("{0}-qator: {1}").format(i, xato))
			zavod = customer or yangi.setdefault(zavod.lower(), zavod)
		groups.setdefault((zavod, str(raw.get("raqam") or "").strip()), []).extend(clean)
	if not groups:
		frappe.throw(_("Pekin list bo'sh — faylda mahsulot qatori topilmadi"))
	current = {(d.xitoy_postavshik, d.pekin_raqami or ""): d.name for d in _fura_lists(order_detail, fura)}
	if cint(qoshish):
		current = {key: name for key, name in current.items() if key in groups}
	if current and not cint(replace):
		return {"exists": [{"zavod": z, "raqam": r, "qatorlar": _row_count(name)} for (z, r), name in current.items()]}
	_check_not_received(list(current.values()))
	created = {name: _create_zavod(name) for name in yangi.values()}
	if created:
		groups = {(created.get(z, z), r): rows for (z, r), rows in groups.items()}
	for zavod, _raqam in groups:
		zavodlar.add_to_order(order, zavod)
	for key, name in current.items():
		if key not in groups:
			frappe.delete_doc(ID, name)
	return {"saved": [_store(order_detail, fura, z, r, clean, current.get((z, r)), file_url) for (z, r), clean in groups.items()]}


def _find_zavod(name):
	"""Shu nomli mijoz kartasi (nomi yoki customer_name, katta-kichik harfsiz): (karta, xato) —
	karta Xitoy zavodlari guruhida bo'lmasa xato."""
	found = frappe.db.get_value("Customer", {"name": name}, ["name", "customer_group"], as_dict=True) or frappe.db.get_value(
		"Customer", {"customer_name": name}, ["name", "customer_group"], as_dict=True
	)
	if not found:
		return None, None
	group = frappe.db.get_single_value("Logistika Settings", "postavshik_customer_group")
	if group and found.customer_group != group:
		return found.name, _('"{0}" nomli mijoz bor, lekin u "{1}" guruhida emas — boshqa nom yozing').format(found.name, group)
	return found.name, None


def _create_zavod(name):
	"""Fayldagi yangi zavod — Customer ("Xitoy postavshik" guruhi)."""
	frappe.has_permission(ID, "create", throw=True)
	group = frappe.db.get_single_value("Logistika Settings", "postavshik_customer_group")
	if not group:
		frappe.throw(_('Logistika Settings\'da "Xitoy postavshik" mijoz guruhi tanlanmagan'))
	doc = frappe.get_doc({"doctype": "Customer", "customer_name": name, "customer_type": "Company", "customer_group": group})
	doc.insert(ignore_permissions=True)
	return doc.name


@frappe.whitelist()
def match_zavodlar(names):
	"""Mix oynasi: fayldagi supplier nomlari → {nom: {"zavod": karta yoki shu nom, "yangi": 1 — karta
	saqlanganda ochiladi, "xato": guruhi boshqa bo'lsa}}."""
	frappe.has_permission(ID, "create", throw=True)
	out = {}
	for name in frappe.parse_json(names) if isinstance(names, str) else names or []:
		clean = " ".join(str(name or "").split())[:140]
		if not clean:
			continue
		customer, xato = _find_zavod(clean)
		out[name] = {"zavod": customer or clean, "yangi": 0 if customer else 1, "xato": xato}
	return out


def _fura_lists(order_detail, fura):
	return frappe.get_all(
		ID, filters={"order_detail": order_detail, "xitoy_mashina_nomeri": fura}, fields=["name", "xitoy_postavshik", "pekin_raqami"], order_by="creation asc"
	)


def _check_not_received(names):
	"""Yuk omborga qabul qilingan bo'lsa — qatorlar pekin listlar orasida ko'chirilmaydi (ombor
	harakati pekin list bo'yicha yozilgan)."""
	if not names:
		return
	wi = frappe.db.sql(
		"""select distinct i.parent from `tabWarehouse Intake Item` i inner join `tabWarehouse Intake` w on w.name = i.parent
		where i.ichki_deklaratsiya in %(names)s and w.docstatus < 2""",
		{"names": tuple(names)},
	)
	if wi:
		frappe.throw(
			_("Bu furadagi yuk omborga qabul qilingan ({0}) — pekin listlarni qayta bo'lish uchun avval qabulni bekor qiling").format(
				", ".join(r[0] for r in wi)
			)
		)


@frappe.whitelist()
def mix_rows(order_detail, fura):
	"""Shu furaga saqlangan pekin list qatorlari — zavodi va raqami bilan (mix oynasida tahrirlash uchun)."""
	frappe.has_permission("Order Detail", "read", doc=order_detail, throw=True)
	out = []
	for d in _fura_lists(order_detail, fura):
		for row in frappe.get_all(ITEM, filters={"parent": d.name, "parenttype": ID}, fields=[*FIELDS, "birlik", "qadoq_turi"], order_by="idx asc"):
			out.append({**row, "zavod": d.xitoy_postavshik, "raqam": d.pekin_raqami or ""})
	return out


@frappe.whitelist()
def uploaded(order_detail):
	"""Order Detail'ga yuklangan pekin listlar: fura, zavod, raqam, qatorlar, tonna, kub."""
	frappe.has_permission("Order Detail", "read", doc=order_detail, throw=True)
	docs = frappe.get_all(
		ID,
		filters={"order_detail": order_detail},
		fields=["name", "xitoy_mashina_nomeri as fura", "xitoy_postavshik as zavod", "pekin_raqami", "jami_tonna", "jami_kub"],
		order_by="creation asc",
	)
	holat = dict(
		frappe.get_all(furalar.CHILD, filters={"parent": order_detail, "parenttype": "Order Detail"}, fields=["xitoy_mashina_nomeri", "fura_holati"], as_list=True)
	)
	for d in docs:
		d["qatorlar"] = _row_count(d.name)
		d["jami_tonna"], d["jami_kub"] = flt(d.jami_tonna, 3), flt(d.jami_kub, 3)
		joy, dona = frappe.db.sql(
			f"select sum(total_boxes), sum(quantity) from `tab{ITEM}` where parent = %s and parenttype = %s", (d.name, ID)
		)[0]
		d["joy"], d["dona"], d["holat"] = flt(joy), flt(dona), holat.get(d.fura)  # 2026-12-06: Pekin list tabi
	return docs


@frappe.whitelist()
@frappe.validate_and_sanitize_search_inputs
def zavod_search(doctype, txt, searchfield, start, page_len, filters):
	"""Zavod tanlovi: Xitoy zavodlari guruhidagi istalgan mijoz kartasi, Order'dagilari birinchi
	(bitta zavodning bir nechta pekin listi bo'lishi mumkin — yuklangan zavod ham chiqadi)."""
	filters = frappe.parse_json(filters) if isinstance(filters, str) else filters or {}
	txt = (txt or "").strip()
	group = frappe.db.get_single_value("Logistika Settings", "postavshik_customer_group")
	conditions = {"disabled": 0}
	if group:
		conditions["customer_group"] = group
	or_filters = {"name": ["like", f"%{txt}%"], "customer_name": ["like", f"%{txt}%"]} if txt else None
	found = frappe.get_all("Customer", filters=conditions, or_filters=or_filters, fields=["name", "customer_name"], order_by="name asc", limit=500)
	first = zavodlar.order_zavodlar(filters.get("order"))
	found.sort(key=lambda c: (first.index(c.name) if c.name in first else len(first), c.name))
	start, page_len = int(start or 0), int(page_len or 20)
	return [(c.name, c.customer_name) for c in found[start : start + page_len]]
