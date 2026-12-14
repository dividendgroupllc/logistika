# Copyright (c) 2026, sardorbek qamchibekov and contributors
# For license information, please see license.txt

# Omborchi telefon sahifasi (/app/omborchi-telefon) API'si (2026-11-29, spec
# docs/superpowers/specs/2026-11-29-omborchi-mobil-design.md). Har qadam darhol qoralama
# hujjatga yoziladi (Warehouse Intake / KZ Truck Loading); tasdiqlash — mavjud submit.

from collections import defaultdict

import frappe
from frappe import _
from frappe.utils import cint, flt, now_datetime

from logistika.erp_for_logistics import ombor_tarozi

ROLES = ("Omborchi", "System Manager")
WI, KZL = "Warehouse Intake", "KZ Truck Loading"
TEXT_FIELDS = ("gps_device_id",)  # raqam emas — matn sifatida saqlanadi
# hujjat → (o'zgartiriladigan maydonlar, qatorlar jadvali, qator fakt maydoni)
EDIT = {
	WI: (("kirish_vazni", "chiqish_vazni", "paddon_soni"), "items", "fakt_qty"),  # paddon soni — 2026-12-12
	KZL: (("bosh_vazn", "chiqish_vazn", "gps_device_id"), "yuklar", "fakt_ortilgan"),
}
# 2026-12-13: tushirish / ortish paytida olingan ko'p rasm — bir yo'la (galereyadan ham), majburiy emas.
YUK_RASMI = "Yuk rasmi"
YUK_RASMI_MAX = 30
BOSQICHLAR = {
	WI: ("Kirish", "Yuk kelgan", "Tushirilgan", YUK_RASMI, "Chiqish tarozi"),
	# 2026-12-12: KZ fura kirishida 1 ta old (车头) va 1 ta orqa (车尾) rasm — eski "Bo'sh tarozi" o'rniga.
	KZL: ("Fura oldi", "Fura orqasi", "Ortish", YUK_RASMI, "Chiqish tarozi"),
}


def _require_role():
	if not set(ROLES) & set(frappe.get_roles()):
		raise frappe.PermissionError(_("Bu sahifa omborchilar uchun"))


def _load(doctype, name, ptype="write"):
	_require_role()
	if doctype not in EDIT:
		frappe.throw(_("Noto'g'ri hujjat turi"))
	doc = frappe.get_doc(doctype, name)
	doc.check_permission(ptype)
	return doc


def _draft(doc):
	if doc.docstatus != 0:
		frappe.throw(_("Hujjat allaqachon tasdiqlangan"))


@frappe.whitelist()
def home():
	_require_role()
	from logistika.erp_for_logistics.api import china_plates_on_road

	drafts = [
		{"doctype": WI, "name": d.name, "title": d.fura, "sana": d.sana}
		for d in frappe.get_list(WI, filters={"docstatus": 0}, fields=["name", "fura", "sana"], order_by="modified desc", limit=20)
	] + [
		{"doctype": KZL, "name": d.name, "title": f"{d.kz_truck} · {d.orderlar or d.order or ''}", "sana": d.sana}
		for d in frappe.get_list(KZL, filters={"docstatus": 0}, fields=["name", "kz_truck", "order", "orderlar", "sana"], order_by="modified desc", limit=20)
	]
	# 2026-12-14: telefon bosh sahifasi — kelayotgan furalar, KZ ortish, bugun qilinganlar.
	from logistika.erp_for_logistics import furalar
	from logistika.erp_for_logistics.ish_stoli import my_ombors

	wi_draft = {d["title"]: d["name"] for d in reversed(drafts) if d["doctype"] == WI}
	arriving = [dict(r, draft=wi_draft.get(r["fura"])) for r in furalar.arriving_for_warehouse()]
	bugun = frappe.utils.today()
	return {
		"drafts": drafts,
		"trucks": china_plates_on_road(),
		"arriving": arriving,
		"kz": kz_options(),
		"today": {
			"intake": frappe.db.count(WI, {"docstatus": 1, "sana": bugun}),
			"loading": frappe.db.count(KZL, {"docstatus": 1, "sana": bugun}),
		},
		"user": frappe.utils.get_fullname(frappe.session.user),
		# filtr: omborchiga biriktirilgan omborlar ("Mening ishim"dagidek), biriktirilmagan — hammasi.
		"omborlar": sorted(my_ombors()) or frappe.get_all("Ombor", filters={"faol": 1}, pluck="name", order_by="name asc"),
	}


@frappe.whitelist(methods=["POST"])
def start_intake(fura):
	"""Xitoy fura tanlandi — shu fura uchun qoralama (bo'lsa o'sha), yuklar pekin list'dan."""
	_require_role()
	from logistika.erp_for_logistics.ombor_ledger import pull_for_warehouse_intake

	existing = frappe.db.get_value(WI, {"fura": fura, "docstatus": 0}, "name")
	if existing:
		return existing
	doc = frappe.get_doc({"doctype": WI, "fura": fura, "sana": frappe.utils.today(), "items": pull_for_warehouse_intake(fura)})
	doc.insert()
	return doc.name


@frappe.whitelist()
def factory_orders():
	"""Zavod omborgacha o'zi yetkazadigan Order'lar (2026-12-09) — "Zavod olib kelgan yuk" uchun."""
	_require_role()
	return [
		{"order": o.name, "kliyent": o.kliyent, "mahsulot": o.mahsulot_nomi}
		for o in frappe.get_all(
			"Order", filters={"zavod_yetkazadi": 1, "docstatus": 1}, fields=["name", "kliyent", "mahsulot_nomi"], order_by="modified desc", limit=100
		)
	]


@frappe.whitelist()
def omborlar():
	_require_role()
	return frappe.get_all("Ombor", pluck="name", order_by="name asc")


@frappe.whitelist(methods=["POST"])
def start_factory_intake(order, fura, ombor=None):
	"""Zavod olib kelgan yuk (2026-12-09): Order Detail (yo'q bo'lsa — ochiladi) ga shu fura qatori
	qo'shiladi va qabul qoralamasi beriladi. Pekin list yo'q — bitta qator: Order mahsuloti, joy
	omborchi kiritadi, tonna tarozidan (Warehouse Intake.fill_factory_rows)."""
	_require_role()
	from logistika.erp_for_logistics import furalar

	fura = (fura or "").strip()
	if not fura:
		frappe.throw(_("Fura raqamini yozing"))
	o = frappe.db.get_value("Order", order, ["name", "zavod_yetkazadi", "docstatus", "mahsulot_nomi"], as_dict=True)
	if not o or not o.zavod_yetkazadi or o.docstatus != 1:
		frappe.throw(_("Bu Order'da \"Zavod omborgacha o'zi yetkazadi\" belgisi yo'q"))
	existing = frappe.db.get_value(WI, {"fura": fura, "docstatus": 0}, "name")
	if existing:
		return existing
	od_name = frappe.db.get_value("Order Detail", {"order": order}, "name", order_by="creation asc")
	od = frappe.get_doc("Order Detail", od_name) if od_name else None
	if not od:
		if not ombor:
			frappe.throw(_("Omborni tanlang"))
		od = frappe.get_doc({"doctype": "Order Detail", "order": order, "ombor": ombor, "furalar": []})
	today = frappe.utils.today()
	if not (od_name and furalar.find_row(od.name, fura)):
		od.append("furalar", {"xitoy_mashina_nomeri": fura, "omborga_korinsin": 1, "zavoddan_chiqish_sanasi": today, "fakt_chiqish_sanasi": today, "mahsulot_nomi": o.mahsulot_nomi})
	od.flags.ignore_permissions = True
	od.save()
	doc = frappe.get_doc(
		{"doctype": WI, "fura": fura, "sana": today, "items": [{"order": od.name, "part_name": o.mahsulot_nomi or order, "quantity": 0, "fakt_qty": 0}]}
	)
	doc.insert()
	return doc.name


# ---------------------------------------------------------------- Telefon ro'yxati (2026-12-14) ----
# Omborchi telefonda faqat ishi borini ko'radi: Warehouse Intake — yuki hali to'liq KZ furaga ortilmagan; KZ Truck
# Loading — KZ furasi hali yo'lga chiqmagan. Qoralamalar har doim.
KETDI = ("Yo'lda", "Yakunlangan")


def _departed_loadings():
	"""Tasdiqlangan KZ Truck Loading'lardan KZ furasi yo'lga chiqqanlari (shu furaning Order'laridan biri uchun
	KZ Transit "Yo'lda"/"Yakunlangan" yoki chiqqan vaqti yozilgan)."""
	return set(
		frappe.db.sql_list(
			"""select l.name from `tabKZ Truck Loading` l
			where l.docstatus = 1 and exists (
				select 1 from `tabKZ Transit` t
				where t.docstatus < 2 and t.kz_truck = l.kz_truck
					and (t.holati in %(ketdi)s or t.yolga_chiqqan_vaqt is not null)
					and (t.`order` = l.`order` or t.`order` in (
						select od.`order` from `tabKZ Load Item` i inner join `tabOrder Detail` od on od.name = i.`order`
						where i.parent = l.name and i.parenttype = 'KZ Truck Loading')))""",
			{"ketdi": KETDI},
		)
	)


@frappe.whitelist()
def kutilayotgan(doctype):
	_require_role()
	if doctype == KZL:
		ketgan = _departed_loadings()
		return [n for n in frappe.get_list(KZL, filters={"docstatus": ["<", 2]}, pluck="name", limit_page_length=0) if n not in ketgan]
	if doctype != WI:
		frappe.throw(_("Faqat Warehouse Intake yoki KZ Truck Loading"))
	ortilgan = defaultdict(float)
	for r in frappe.db.sql(
		"""select i.`order` as od, i.china_truck, sum(i.fakt_ortilgan) as soni from `tabKZ Load Item` i
		inner join `tabKZ Truck Loading` l on l.name = i.parent and i.parenttype = 'KZ Truck Loading'
		where l.docstatus = 1 group by i.`order`, i.china_truck
		union all
		select i.`order`, i.china_truck, sum(i.fakt_transload) from `tabPeregruz Item` i
		inner join `tabPeregruz` p on p.name = i.parent and i.parenttype = 'Peregruz'
		where p.docstatus = 1 group by i.`order`, i.china_truck""",
		as_dict=True,
	):
		ortilgan[(r.od, r.china_truck)] += flt(r.soni)
	keldi = defaultdict(lambda: defaultdict(float))  # {WI: {Order Detail: fakt soni}}
	wis = frappe.get_list(WI, filters={"docstatus": ["<", 2]}, fields=["name", "docstatus", "fura"], limit_page_length=0)
	for r in frappe.get_all(
		"Warehouse Intake Item", filters={"parenttype": WI, "parent": ["in", [w.name for w in wis] or [""]]}, fields=["parent", "order", "fakt_qty"]
	):
		keldi[r.parent][r.order] += flt(r.fakt_qty)
	out = []
	for w in wis:
		qator = keldi.get(w.name) or {}
		if w.docstatus == 0 or not qator or any(ortilgan.get((od, w.fura), 0) + 0.001 < soni for od, soni in qator.items()):
			out.append(w.name)
	return out


@frappe.whitelist()
def kz_options():
	"""Ortishga tayyor KZ furalar: Truck Dispatch'da qo'yilgan, hali ortilmagan; yonida shu
	furaga qo'yilgan mijozlar (2026-12-01: bitta KZ furada bir nechta mijoz)."""
	_require_role()
	from logistika.erp_for_logistics.api import open_kz_trucks

	trucks = open_kz_trucks()
	# 2026-12-14: KZ fura yuki qaysi omborda — shu Order'larning Order Detail'laridagi ombor.
	orders = {o["order"] for t in trucks for o in t["orders"]}
	ombor_of = {}
	for r in frappe.get_all("Order Detail", filters={"order": ["in", list(orders) or [""]], "ombor": ["is", "set"]}, fields=["order", "ombor"]):
		ombor_of.setdefault(r.order, set()).add(r.ombor)
	return [
		{
			"kz_truck": t["kz_truck"],
			"order": ", ".join(o["order"] for o in t["orders"]),
			"client": ", ".join(o["client"] or o["order"] for o in t["orders"]),
			"omborlar": sorted(set().union(*(ombor_of.get(o["order"], set()) for o in t["orders"]))),
		}
		for t in trucks
	]


@frappe.whitelist(methods=["POST"])
def start_loading(order=None, kz_truck=None):
	_require_role()
	from logistika.erp_for_logistics import kz_fura
	from logistika.erp_for_logistics.ombor_ledger import pull_for_kz_loading

	for name in frappe.get_all(KZL, filters={"kz_truck": kz_truck, "docstatus": 0}, pluck="name", order_by="creation desc"):
		return name  # shu KZ furaning qoralamasi
	if not kz_fura.active_orders(kz_truck):
		frappe.throw(_("{0} KZ furasiga ortiladigan yuk yo'q").format(kz_truck))
	doc = frappe.get_doc({"doctype": KZL, "kz_truck": kz_truck, "sana": frappe.utils.today(), "yuklar": pull_for_kz_loading(order, kz_truck)})
	doc.insert()
	return doc.name


@frappe.whitelist()
def get_doc(doctype, name):
	doc = _load(doctype, name, "read")
	fields, table, qty = EDIT[doctype]
	return {
		"doctype": doctype,
		"name": doc.name,
		"docstatus": doc.docstatus,
		"fura": doc.get("fura"),
		"order": doc.get("order"),
		"kz_truck": doc.get("kz_truck"),
		"orderlar": doc.get("orderlar"),
		"ombor": doc.ombor,
		"tarozi_farq_tonna": doc.get("tarozi_farq_tonna"),
		**{f: doc.get(f) for f in fields},
		"tarozi_yuk_vazni": doc.get("tarozi_yuk_vazni"),
		"tarozi_farq": doc.get("tarozi_farq"),
		"hisob_tonna": flt(ombor_tarozi.loaded_tonnage(doc) if doctype == KZL else ombor_tarozi.intake_tonnage(doc), 3),
		"rows": [
			{
				"name": r.name,
				"order": r.order,
				"china_truck": r.get("china_truck"),
				"part_name": r.part_name,
				"quantity": flt(r.get("ombor_fakt") if doctype == KZL else r.quantity),
				"fakt": flt(r.get(qty)),
				"reja": flt(r.get("reja")) if doctype == KZL else 0,  # KZ Ortish Rejasi (2026-11-30)
				"tonna": flt(r.get("tonna"), 3) if doctype == KZL else 0,
				"birlik_tonna": flt(flt(r.get("net_weight")) / 1000 / flt(r.quantity), 6) if doctype == KZL and flt(r.quantity) else 0,
			}
			for r in doc.get(table)
		],
		"rasmlar": [{"bosqich": r.bosqich, "rasm": r.rasm, "vaqt": str(r.vaqt or "")} for r in doc.get("rasmlar") or []],
		"bosqichlar": BOSQICHLAR[doctype],
		**(_td_info(doc) if doctype == KZL else {}),
		"majburiy": cint(frappe.db.get_single_value("Logistika Settings", "ombor_tarozi_majburiy")),
	}


@frappe.whitelist(methods=["POST"])
def save_values(doctype, name, values):
	"""values: {"fields": {vazn maydonlari}, "rows": {qator: fakt}} — faqat ruxsat etilganlari."""
	doc = _load(doctype, name)
	_draft(doc)
	values = frappe.parse_json(values) if isinstance(values, str) else values or {}
	fields, table, qty = EDIT[doctype]
	for field, value in (values.get("fields") or {}).items():
		if field in fields:
			doc.set(field, str(value or "").strip() if field in TEXT_FIELDS else flt(value))
	rows = values.get("rows") or {}
	for row in doc.get(table):
		if row.name in rows:
			row.set(qty, flt(rows[row.name]))
	doc.save()
	return get_doc(doctype, name)


@frappe.whitelist(methods=["POST"])
def add_photo(doctype, name, bosqich, file_url, lat=None, lng=None):
	doc = _load(doctype, name)
	_draft(doc)
	if bosqich not in BOSQICHLAR[doctype]:
		frappe.throw(_("Noma'lum bosqich: {0}").format(bosqich))
	if not frappe.db.exists("File", {"file_url": file_url, "attached_to_doctype": doctype, "attached_to_name": name}):
		frappe.throw(_("Rasm shu hujjatga yuklanmagan"))
	doc.append("rasmlar", {"bosqich": bosqich, "rasm": file_url, "vaqt": now_datetime(), "lat": flt(lat) or None, "lng": flt(lng) or None})
	doc.save()
	return get_doc(doctype, name)


@frappe.whitelist(methods=["POST"])
def add_photos(doctype, name, bosqich, files):
	"""Bir nechta rasm bir yo'la (2026-12-13, "Yuk rasmi"): files — [{"url", "lat", "lng"}]; hujjat bir marta
	saqlanadi (har rasmga alohida saqlash parallel yuklashda to'qnashardi)."""
	doc = _load(doctype, name)
	_draft(doc)
	if bosqich not in BOSQICHLAR[doctype]:
		frappe.throw(_("Noma'lum bosqich: {0}").format(bosqich))
	files = frappe.parse_json(files) if isinstance(files, str) else files or []
	if bosqich == YUK_RASMI:
		have = sum(1 for r in doc.get("rasmlar") or [] if r.bosqich == YUK_RASMI)
		if have + len(files) > YUK_RASMI_MAX:
			frappe.throw(_("Yuk rasmi {0} tagacha: hozir {1} ta bor, yana {2} ta qo'shib bo'ladi").format(YUK_RASMI_MAX, have, max(0, YUK_RASMI_MAX - have)))
	now = now_datetime()
	for f in files:
		url = (f or {}).get("url")
		if not url or not frappe.db.exists("File", {"file_url": url, "attached_to_doctype": doctype, "attached_to_name": name}):
			frappe.throw(_("Rasm shu hujjatga yuklanmagan"))
		doc.append("rasmlar", {"bosqich": bosqich, "rasm": url, "vaqt": now, "lat": flt(f.get("lat")) or None, "lng": flt(f.get("lng")) or None})
	doc.save()
	return get_doc(doctype, name)


TD = "Truck Dispatch"


def _kzl_tds(doc):
	"""KZ ortishning Truck Dispatch'lari — har Order'ga bittadan (shu KZ fura); birinchisi — rasm qo'shiladigani."""
	from logistika.erp_for_logistics.kz_reja import dispatch_name
	from logistika.erp_for_logistics.ld_order import orders_of

	return [td for td in dict.fromkeys(dispatch_name(o, doc.kz_truck) for o in orders_of(doc)) if td]


def _td_info(doc):
	"""2026-12-14: haydovchi hujjatlari (pasport, skat) rasmlari — Truck Dispatch "Hujjat rasmlari" (10 tagacha)."""
	from logistika.erp_for_logistics.doctype.truck_dispatch.truck_dispatch import MAX_RASM

	tds = _kzl_tds(doc)
	rasmlar = frappe.get_all(
		"Truck Dispatch Rasm", filters={"parenttype": TD, "parent": tds[0], "rasm": ["is", "set"]}, pluck="rasm", order_by="idx asc"
	) if tds else []
	return {"td": tds[0] if tds else None, "td_rasmlar": rasmlar, "td_max": MAX_RASM}


@frappe.whitelist(methods=["POST"])
def add_td_photos(name, files):
	"""Omborchi telefonda yuklagan haydovchi hujjati rasmlari (2026-12-14): KZ ortishga yuklangan fayl Truck
	Dispatch'ga ko'chadi va "Hujjat rasmlari" qatoriga yoziladi. Omborchida TD'ni yozish huquqi yo'q — qator
	to'g'ridan yoziladi (TD to'liq tekshiruvidan o'tmaydi), ruxsat — shu KZ ortishni yozish huquqi."""
	from logistika.erp_for_logistics.doctype.truck_dispatch.truck_dispatch import MAX_RASM

	doc = _load(KZL, name)
	if doc.docstatus == 2:
		frappe.throw(_("Hujjat bekor qilingan"))
	tds = _kzl_tds(doc)
	if not tds:
		frappe.throw(_("{0} KZ furasining Truck Dispatch'i topilmadi").format(doc.kz_truck))
	td = tds[0]
	files = frappe.parse_json(files) if isinstance(files, str) else files or []
	have = frappe.db.count("Truck Dispatch Rasm", {"parenttype": TD, "parent": td, "parentfield": "hujjat_rasmlari"})
	if have + len(files) > MAX_RASM:
		frappe.throw(_("Hujjat rasmlari {0} tagacha: hozir {1} ta bor, yana {2} ta qo'shib bo'ladi").format(MAX_RASM, have, max(0, MAX_RASM - have)))
	for i, f in enumerate(files, start=have + 1):
		url = (f or {}).get("url")
		file_name = url and frappe.db.get_value("File", {"file_url": url, "attached_to_doctype": KZL, "attached_to_name": name})
		if not file_name:
			frappe.throw(_("Rasm shu hujjatga yuklanmagan"))
		frappe.db.set_value("File", file_name, {"attached_to_doctype": TD, "attached_to_name": td, "attached_to_field": "hujjat_rasmlari"})
		frappe.get_doc({"doctype": "Truck Dispatch Rasm", "parent": td, "parenttype": TD, "parentfield": "hujjat_rasmlari", "idx": i, "rasm": url}).db_insert()
	# ochiq TD formasi eski jadval bilan saqlab, yangi rasmlarni o'chirib yubormasin
	frappe.db.set_value(TD, td, "modified", now_datetime())
	return get_doc(KZL, name)


@frappe.whitelist(methods=["POST"])
def submit(doctype, name):
	doc = _load(doctype, name, "submit")
	_draft(doc)
	doc.submit()
	return {"name": doc.name, "docstatus": doc.docstatus}


@frappe.whitelist(methods=["POST"])
def mark_dosmotr(name):
	"""Ortilgan KZ fura bojxonada dosmotrga tushdi (2026-12-01) — vaqt va kim belgilagani."""
	doc = _load(KZL, name, "read")
	if doc.docstatus != 1:
		frappe.throw(_("Avval ortishni tasdiqlang"))
	if doc.dosmotr_vaqti:
		frappe.throw(_("Allaqachon belgilangan: {0}").format(frappe.utils.format_datetime(doc.dosmotr_vaqti)))
	doc.db_set({"dosmotr_vaqti": now_datetime(), "dosmotr_belgiladi": frappe.session.user})
	doc.add_comment("Info", _("Dosmotrga tushdi"))
	return {"name": doc.name, "dosmotr_vaqti": str(doc.dosmotr_vaqti)}
