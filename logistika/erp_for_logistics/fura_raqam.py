# Copyright (c) 2026, sardorbek qamchibekov and contributors
# For license information, please see license.txt

# Xitoy fura raqamini tuzatish (2026-12-03): raqam ko'p hujjatga nusxa bo'lib yoziladi (kalit).
# Haydovchi kartasida (Supplier) raqam o'zgarsa — xato tuzatish deb, shu haydovchining fura
# qatorlari (eski raqam bilan) va ularning Order Detail'lariga bog'langan hamma hujjatlarda eski
# raqam yangisiga almashtiriladi (dashboard, mini app, kuzatuv shu nusxalardan o'qiydi).

import frappe
from frappe import _

FURA = "Order Detail Fura"


def sync_plate_with_name(doc, method=None):
	"""Haydovchi nomi — mashina raqami: nom o'zgarsa va raqam eski nomga teng bo'lsa — raqam ham."""
	before = doc.get_doc_before_save()
	if not before or before.supplier_name == doc.supplier_name:
		return
	if (doc.xitoy_mashina_nomeri or "") == (before.supplier_name or "") and doc.supplier_name:
		doc.xitoy_mashina_nomeri = doc.supplier_name


def normalize_supplier_plate(doc, method=None):
	"""Haydovchi kartasi — Xitoy mashina kartasi (2026-12-06): raqam tozalanadi (`furalar.normalize_plate`)
	va haydovchilar orasida takrorlanmaydi. Nom raqamga teng bo'lsa — u ham tozalanadi."""
	group = frappe.db.get_single_value("Logistika Settings", "haydovchi_supplier_group")
	if not group or doc.supplier_group != group or not doc.xitoy_mashina_nomeri:
		return
	from logistika.erp_for_logistics.furalar import normalize_plate

	raw = doc.xitoy_mashina_nomeri
	plate = normalize_plate(raw)[0]
	if (doc.supplier_name or "").strip() == raw.strip():
		doc.supplier_name = plate
	doc.xitoy_mashina_nomeri = plate
	before = doc.get_doc_before_save()
	if before and before.xitoy_mashina_nomeri == plate:
		return  # raqam o'zgarmadi — eski takror karta boshqa maydon uchun saqlanaversin (patch hisobotida)
	other = frappe.db.get_value(
		"Supplier", {"supplier_group": group, "xitoy_mashina_nomeri": plate, "name": ["!=", doc.name or ""]}, "name"
	)
	if other:
		frappe.throw(_('"{0}" raqamli mashina allaqachon bor: {1}').format(plate, other))


def on_supplier_update(doc, method=None):
	before = doc.get_doc_before_save()
	for field, rename in (("xitoy_mashina_nomeri", rename_plate), ("kz_mashina_raqami", rename_kz_plate)):
		old = ((before.get(field) if before else "") or "").strip()
		new = (doc.get(field) or "").strip()
		if old and new and old != new:
			rename(doc.name, old, new)


def on_supplier_rename(doc, method=None, old=None, new=None, merge=False):
	"""Karta qayta nomlansa yoki boshqa kartaga birlashtirilsa (2026-12-12, prod: 鲁H155E5 → 鲁H166E5 merge):
	Frappe bog'lanishlarni (haydovchi) yangi kartaga o'tkazadi, lekin hujjatlardagi raqam nusxalari eskicha
	qoladi. Xitoy kartasi — bitta mashina: unga bog'langan, raqami boshqa fura qatorlari kartadagi raqamga almashadi.
	KZ kartasi — haydovchi (mashinasi o'zgargan bo'lishi mumkin): faqat birlashtirilgan eski kartaning KZ raqami
	(merge'da eski karta after_rename'dan keyin o'chiriladi — hali o'qiladi)."""
	align_plates(doc.name)
	kz = (doc.get("kz_mashina_raqami") or "").strip()
	old_kz = (frappe.db.get_value("Supplier", old, "kz_mashina_raqami") or "").strip() if merge and old else ""
	if kz and old_kz and old_kz != kz:
		rename_kz_plate(doc.name, old_kz, kz)


def align_plates(driver):
	"""Xitoy haydovchi kartasiga bog'langan fura qatorlarida raqam kartadagidan farq qilsa — kartadagiga almashtiradi."""
	plate = (frappe.db.get_value("Supplier", driver, "xitoy_mashina_nomeri") or "").strip()
	if not plate:
		return
	rows = frappe.get_all(
		FURA, filters={"parenttype": "Order Detail", "xitoy_haydovchi": driver, "xitoy_mashina_nomeri": ["!=", plate]}, pluck="xitoy_mashina_nomeri"
	)
	for old_plate in dict.fromkeys(r for r in rows if r):
		rename_plate(driver, old_plate, plate)


def rename_kz_plate(driver, old, new):
	"""KZ fura raqami tuzatildi (KZ haydovchi kartasi): shu haydovchili Truck Dispatch'lar Order'lari
	bo'yicha hamma KZ fura nusxasi — Truck Dispatch, KZ ortish rejasi, KZ ortish, Peregruz, LD, KZ
	Transit, Xitoy eksport (fura qatori, paket) va tannarx yozuvlari."""
	orders = list(dict.fromkeys(frappe.get_all("Truck Dispatch", filters={"haydovchi_ismi": driver, "mashina_raqami": old}, pluck="order")))
	orders = [o for o in orders if o]
	if not orders:
		return 0
	ods = frappe.get_all("Order Detail", filters={"order": ["in", orders]}, pluck="name") or [""]
	p = {"old": old, "new": new, "orders": tuple(orders), "ods": tuple(ods)}
	sql = frappe.db.sql
	sql("update `tabTruck Dispatch` set mashina_raqami = %(new)s where mashina_raqami = %(old)s and `order` in %(orders)s", p)
	for parent, item in (("KZ Truck Loading", "KZ Load Item"), ("Peregruz", "Peregruz Item"), ("KZ Ortish Rejasi", "KZ Ortish Rejasi Item")):
		sql(
			f"""update `tab{parent}` p set p.kz_truck = %(new)s where p.kz_truck = %(old)s and (p.`order` in %(orders)s
			or exists (select 1 from `tab{item}` i where i.parent = p.name and i.`order` in %(ods)s))""",
			p,
		)
	for doctype in ("Logistic Documentation", "KZ Transit", "Xitoy Eksport Paketi"):
		sql(f"update `tab{doctype}` set kz_truck = %(new)s where kz_truck = %(old)s and `order` in %(orders)s", p)
	sql(
		"""update `tabXitoy Eksport Fura` f inner join `tabXitoy Eksport Hujjati` x on x.name = f.parent
		set f.fura = %(new)s where f.fura = %(old)s and x.`order` in %(orders)s""",
		p,
	)
	sql("update `tabTannarx Harakati` set kz_fura = %(new)s where kz_fura = %(old)s and order_detail in %(ods)s", p)
	frappe.msgprint(_("KZ fura raqami {0} → {1}: {2} ta Order hujjatlarida almashtirildi").format(old, new, len(orders)), alert=True, indicator="green")
	return len(orders)


def rename_plate(driver, old, new):
	ods = frappe.get_all(FURA, filters={"parenttype": "Order Detail", "xitoy_haydovchi": driver, "xitoy_mashina_nomeri": old}, pluck="parent")
	ods = list(dict.fromkeys(ods))
	if not ods:
		_warn_linked_elsewhere(driver, old, new)
		return 0
	rename_in_order_details(ods, old, new)
	frappe.msgprint(_("Mashina raqami {0} → {1}: {2} ta Order Detail hujjatlarida almashtirildi").format(old, new, len(ods)), alert=True, indicator="green")
	return len(ods)


def rename_in_order_details(ods, old, new):
	"""Shu Order Detail'lar fura qatorlari va ularga bog'langan hamma hujjatlarda raqam old → new."""
	# Jadval collation'i katta-kichik harfni farqlamaydi: "As1011" → "AS1011" o'zi bilan to'qnashmasin.
	clash = frappe.db.sql_list(
		f"""select parent from `tab{FURA}` where parenttype = 'Order Detail' and parent in %(ods)s
		and binary xitoy_mashina_nomeri = %(new)s and binary xitoy_mashina_nomeri != %(old)s""",
		{"ods": tuple(ods), "new": new, "old": old},
	)
	if clash:
		frappe.throw(_('"{0}" raqami {1} da allaqachon bor — boshqa raqam tanlang').format(new, ", ".join(sorted(set(clash)))))
	p = {"old": old, "new": new, "ods": tuple(ods)}
	sql = frappe.db.sql
	sql("update `tabOrder Detail Fura` set xitoy_mashina_nomeri = %(new)s where parenttype = 'Order Detail' and parent in %(ods)s and xitoy_mashina_nomeri = %(old)s", p)
	sql("update `tabInternal Logistics Tracking` set fura = %(new)s where parenttype = 'Order Detail' and parent in %(ods)s and fura = %(old)s", p)
	sql("update `tabIchki Deklaratsiya` set xitoy_mashina_nomeri = %(new)s where order_detail in %(ods)s and xitoy_mashina_nomeri = %(old)s", p)
	sql("update `tabOrder Item Status Log` set fura = %(new)s where `order` in %(ods)s and fura = %(old)s", p)
	sql("update `tabOmbor Harakati` set fura = %(new)s where `order` in %(ods)s and fura = %(old)s", p)
	for item, parent, field in (
		("KZ Load Item", "KZ Truck Loading", "manba_china_truck"),
		("Peregruz Item", "Peregruz", "manba_china_truck"),
		("KZ Ortish Rejasi Item", None, None),
	):
		parents = frappe.db.sql_list(f"select distinct parent from `tab{item}` where `order` in %(ods)s and china_truck = %(old)s", p)
		sql(f"update `tab{item}` set china_truck = %(new)s where `order` in %(ods)s and china_truck = %(old)s", p)
		if parent and parents:
			sql(f"update `tab{parent}` set {field} = %(new)s where name in %(names)s and {field} = %(old)s", {**p, "names": tuple(parents)})
	wis = frappe.db.sql_list("select distinct parent from `tabWarehouse Intake Item` where `order` in %(ods)s", p)
	if wis:
		sql("update `tabWarehouse Intake` set fura = %(new)s where name in %(names)s and fura = %(old)s", {**p, "names": tuple(wis)})
	tds = frappe.db.sql_list("select distinct parent from `tabTruck Dispatch Fura` where order_detail in %(ods)s and china_truck = %(old)s", p)
	if tds:
		sql("update `tabTruck Dispatch Fura` set china_truck = %(new)s where parent in %(names)s and china_truck = %(old)s", {**p, "names": tuple(tds)})
		for td in tds:  # sarlavhadagi ro'yxat ("A, B")
			plates = frappe.get_all("Truck Dispatch Fura", filters={"parent": td}, pluck="china_truck", order_by="idx asc")
			frappe.db.set_value("Truck Dispatch", td, "china_truck", ", ".join(p for p in plates if p), update_modified=False)
	from logistika.erp_for_logistics.doctype.order_detail.order_detail import set_title

	for name in ods:  # sarlavha va qidiruv uchun raqamlar
		doc = frappe.get_doc("Order Detail", name)
		set_title(doc)
		frappe.db.set_value("Order Detail", name, {"title": doc.title, "fura_raqamlari": doc.fura_raqamlari}, update_modified=False)


def _warn_linked_elsewhere(driver, old, new):
	"""Raqam shu kartada o'zgardi, lekin eski raqamli fura qatorlari boshqa kartaga bog'langan (2026-12-12, prod:
	ikki kartada bir xil raqam) — qatorlar o'sha kartadan olinadi, shuning uchun o'zgarmaydi; qayerda tuzatish aytiladi."""
	cards = sorted(
		set(
			frappe.get_all(
				FURA, filters={"parenttype": "Order Detail", "xitoy_mashina_nomeri": old, "xitoy_haydovchi": ["not in", [driver]]}, pluck="xitoy_haydovchi"
			)
		)
		- {None, ""}
	)
	if cards:
		frappe.msgprint(
			_("{0} raqamli fura hujjatlarda bu kartaga emas, {1} kartasiga bog'langan — hujjatlardagi raqam o'zgarmadi. Raqamni o'sha kartada {2} ga tuzating (avval bu kartadagi raqamni o'chiring, raqam ikki kartada bo'lmaydi).").format(
				old, ", ".join(cards), new
			),
			indicator="orange",
			title=_("Raqam hujjatlarda o'zgarmadi"),
		)
