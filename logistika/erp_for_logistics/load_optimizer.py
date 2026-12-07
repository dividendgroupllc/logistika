# KZ fura (KZ Ortish Rejasi / KZ Truck Loading / Peregruz) uchun haqiqiy 3D bin-packing — yuklarning
# fura ichida FIZIK qanday joylashishini hisoblaydi (shunchaki hajm/sig'im tekshiruvi emas).
#
# 2026-12-05: joy (karobka / pallet / qop) — asosiy birlik: qatordagi joy soni to'g'ridan-to'g'ri
# quti soni (avvalgi "dona ÷ dona/karobka" taxmini yo'q). Bitta joyning o'lchami va og'irligi —
# qatorning pekin list qatoridan (pekin list izi bo'lsa — shu pekin listdan, bo'lmasa Order
# Detail'ning pekin listlaridan). Sxema ofisda — KZ Ortish Rejasi'da hisoblanadi va keshlanadi;
# omborchi KZ Truck Loading'da shu rejaning sxemasini ko'radi. Fura turi — KZ furaning Truck
# Dispatch'idan (sarlavhada Order shart emas — ko'p mijozli fura).
#
# Koordinatalar konvensiyasi (barcha natijalar shu birlik/o'q tizimida): santimetrda,
# x = uzunlik o'qi (truck orqa eshigidan), y = kenglik o'qi, z = balandlik o'qi (poldan).
# Quti pozitsiyasi — uning minimal burchagi (aylantirilgandan keyingi holatda).

import hashlib

import frappe
from frappe import _
from frappe.utils import cint, flt, now_datetime
from py3dbp import Bin, Item, Packer

from logistika.erp_for_logistics.doctype.internal_logistics_item.internal_logistics_item import dims_to_cm
from logistika.erp_for_logistics.doctype.order_detail.order_detail import vazn_kg

REJA = "KZ Ortish Rejasi"


def resolve_truck_type(kz_truck, truck_dispatch=None):
	"""KZ furaning Truck Type'i: berilgan Truck Dispatch'niki, bo'lmasa shu mashina raqamli eng
	so'nggi (Truck Type'i bor) Truck Dispatch'niki."""
	if truck_dispatch:
		name = frappe.db.get_value("Truck Dispatch", truck_dispatch, "truck_type")
		if name:
			return name
	if not kz_truck:
		return None
	return frappe.db.get_value(
		"Truck Dispatch", {"mashina_raqami": kz_truck, "truck_type": ["is", "set"]}, "truck_type", order_by="creation desc"
	)


def rows_signature(rows, *context):
	"""Reja qatorlari (va fura) imzosi — keshlangan sxema eskirganini bilish uchun."""
	parts = [list(context)] + [
		(r.get("order") or "", r.get("ichki_deklaratsiya") or "", r.get("china_truck") or "", r.get("part_name") or "", flt(r.get("reja_miqdor"), 6))
		for r in rows
	]
	return hashlib.md5(frappe.as_json(parts).encode()).hexdigest()


@frappe.whitelist()
def get_load_plan_for_reja(kz_ortish_rejasi, recompute=0):
	"""Rejaning 3D sxemasi: kesh imzosi mos bo'lsa — keshdan; `recompute` yoki kesh yo'q — hisoblab
	keshlaydi. `stale` — kesh bor, lekin reja qatorlari o'zgargan."""
	doc = frappe.get_doc(REJA, kz_ortish_rejasi)
	doc.check_permission("read")
	signature = rows_signature(doc.yuklar, doc.kz_truck or "", doc.truck_dispatch or "")
	source = {"doctype": REJA, "name": doc.name, "kz_truck": doc.kz_truck, "docstatus": doc.docstatus}
	if doc.yuklash_sxemasi and not cint(recompute):
		result = frappe.parse_json(doc.yuklash_sxemasi)
		result["source"] = source
		result["stale"] = doc.yuklash_sxemasi_imzo != signature
		return result
	truck_type = _truck_type(doc.kz_truck, doc.truck_dispatch)
	boxes, skipped = _expand_rows(doc.yuklar, "reja_miqdor")
	result = _finalize_result(truck_type, boxes, skipped)
	result["source"] = source
	doc.db_set(
		{
			"yuklash_sxemasi": frappe.as_json(result),
			"yuklash_sxemasi_sanasi": now_datetime(),
			"yuklash_sxemasi_imzo": signature,
			"hajm_ishlatilgan": result["summary"]["volume_used_pct"],
		},
		update_modified=False,
	)
	result["stale"] = False
	return result


@frappe.whitelist()
def trim_unfitted(kz_ortish_rejasi):
	"""Qoralama rejadan sig'magan joylarni olib tashlaydi (har qatordan o'zining sig'magan qutilari
	soni); hammasi sig'magan qator o'chadi. Keyin sxema qayta hisoblanadi."""
	doc = frappe.get_doc(REJA, kz_ortish_rejasi)
	doc.check_permission("write")
	if doc.docstatus != 0:
		frappe.throw(_("Faqat qoralama rejadan olib tashlash mumkin"))
	result = get_load_plan_for_reja(doc.name, recompute=1)
	unfitted = {}
	for item in result.get("unfitted") or []:
		row_name = item["id"].rsplit("-", 1)[0]
		unfitted[row_name] = unfitted.get(row_name, 0) + 1
	if not unfitted:
		return result
	keep = []
	for row in doc.yuklar:
		row.reja_miqdor = flt(flt(row.reja_miqdor) - unfitted.get(row.name, 0), 6)
		if row.reja_miqdor > 0:
			keep.append(row)
	doc.yuklar = keep
	for idx, row in enumerate(doc.yuklar, 1):
		row.idx = idx
	doc.save()
	return get_load_plan_for_reja(doc.name, recompute=1)


@frappe.whitelist()
def get_load_plan_for_kz_truck_loading(kz_truck_loading):
	"""Reja bo'yicha ortish — rejaning sxemasi (omborchiga "shunday ort"); rejasiz — ortilgan fakt
	joylar bo'yicha."""
	doc = frappe.get_doc("KZ Truck Loading", kz_truck_loading)
	doc.check_permission("read")
	if doc.ortish_rejasi:
		result = get_load_plan_for_reja(doc.ortish_rejasi)
		result["loading"] = doc.name
		return result
	result = _fakt_plan(doc, "fakt_ortilgan")
	doc.db_set("yuklash_sxemasi", frappe.as_json(result), update_modified=False)
	doc.db_set("yuklash_sxemasi_sanasi", now_datetime(), update_modified=False)
	return result


@frappe.whitelist()
def get_load_plan_for_peregruz(peregruz):
	doc = frappe.get_doc("Peregruz", peregruz)
	doc.check_permission("read")
	result = _fakt_plan(doc, "fakt_transload")
	doc.db_set("yuklash_sxemasi", frappe.as_json(result), update_modified=False)
	doc.db_set("yuklash_sxemasi_sanasi", now_datetime(), update_modified=False)
	return result


def _fakt_plan(doc, qty_fieldname):
	if not doc.kz_truck:
		frappe.throw(_("Avval \"KZ fura\" maydonini to'ldiring va hujjatni saqlang."))
	truck_type = _truck_type(doc.kz_truck)
	boxes, skipped = _expand_rows(doc.yuklar, qty_fieldname)
	result = _finalize_result(truck_type, boxes, skipped)
	result["source"] = {"doctype": doc.doctype, "name": doc.name, "kz_truck": doc.kz_truck, "docstatus": doc.docstatus}
	return result


def _truck_type(kz_truck, truck_dispatch=None):
	truck_type_name = resolve_truck_type(kz_truck, truck_dispatch)
	if not truck_type_name:
		frappe.throw(
			_('"{0}" furasi uchun Truck Dispatch\'da Truck Type belgilanmagan — avval tegishli Truck Dispatch hujjatida Truck Type tanlang.').format(kz_truck)
		)
	truck_type = frappe.get_doc("Truck Type", truck_type_name)
	_validate_bay_dimensions(truck_type)
	return truck_type


def _validate_bay_dimensions(truck_type):
	if not (truck_type.ichki_uzunlik and truck_type.ichki_kenglik and truck_type.ichki_balandlik):
		frappe.throw(
			_('"{0}" (Truck Type) uchun ichki o\'lchamlar to\'ldirilmagan — Load Optimizer ishlashi uchun avval shu Truck Type yozuvida "Ichki o\'lchamlari" bo\'limini to\'ldiring.').format(
				truck_type.name
			)
		)
	if truck_type.get("prisep") and not (truck_type.get("prisep_uzunlik") and truck_type.get("prisep_kenglik") and truck_type.get("prisep_balandlik")):
		frappe.throw(_('"{0}" (Truck Type) uchun prisep o\'lchamlari to\'ldirilmagan — Truck Type yozuvida prisepning ichki uzunligi, eni va balandligini kiriting.').format(truck_type.name))


def _resolve_box_dimensions(part_name, order_detail=None, ichki_deklaratsiya=None):
	"""Mahsulotning bitta joyi o'lchamlari/og'irligi — pekin list qatoridan: pekin list berilsa —
	shu pekin listdan, aks holda Order Detail'ning pekin listlaridan (boshqa mijozning bir xil nomli
	mahsuloti olinmasin). Bir nechta qator bo'lsa — joyi ko'pi (batafsil qadoqlash yozuvi)."""
	conditions = ["part_name = %(part_name)s", "uzunlik > 0", "kenglik > 0", "balandlik > 0", "total_boxes > 0", "parenttype = 'Ichki Deklaratsiya'"]
	values = {"part_name": part_name}
	if ichki_deklaratsiya:
		conditions.append("parent = %(decl)s")
		values["decl"] = ichki_deklaratsiya
	elif order_detail:
		conditions.append("parent in (select name from `tabIchki Deklaratsiya` where order_detail = %(order_detail)s)")
		values["order_detail"] = order_detail
	rows = frappe.db.sql(
		f"""
		select uzunlik, kenglik, balandlik, birlik, total_boxes, quantity, net_weight, gross_weight, bir_dona_ogirlik
		from `tabInternal Logistics Item`
		where {" and ".join(conditions)}
		order by total_boxes desc, modified desc
		limit 1
		""",
		values,
		as_dict=True,
	)
	return rows[0] if rows else None


def _expand_rows(rows, qty_fieldname):
	"""Qatorlarni alohida qutilarga yozadi: joy soni (butunga yaxlitlangan) — quti soni. Paketlanmagan
	qatorlar "skipped"da aniq sabab bilan (jim tashlab yuborilmaydi):
	- "no_matching_product": pekin listda o'lchami yo'q;
	- "fraction": joy 1 dan kam (birlashtirilgan katakdan kelgan kasr qoldiq)."""
	boxes = []
	skipped = []
	for row in rows:
		joy = flt(row.get(qty_fieldname))
		if joy <= 0:
			continue
		info = {"id": row.name, "order": row.order, "part_name": row.part_name, "box_count": 0}
		count = int(round(joy))
		if not count:
			skipped.append({**info, "reason": "fraction"})
			continue
		dims = _resolve_box_dimensions(row.part_name, row.order, row.get("ichki_deklaratsiya"))
		if not dims:
			skipped.append({**info, "reason": "no_matching_product"})
			continue
		uzunlik_cm, kenglik_cm, balandlik_cm = dims_to_cm(dims.uzunlik, dims.kenglik, dims.balandlik, dims.birlik)
		weight_per_box = (vazn_kg(dims) / flt(dims.total_boxes)) or flt(dims.bir_dona_ogirlik)
		for seq in range(count):
			boxes.append(
				{
					"id": f"{row.name}-{seq + 1}",
					"order": row.order,
					"part_name": row.part_name,
					"length_cm": uzunlik_cm,
					"width_cm": kenglik_cm,
					"height_cm": balandlik_cm,
					"weight_kg": weight_per_box,
					# Rang — mijoz yuki (Order Detail) bo'yicha.
					"color_key": row.order or row.part_name,
				}
			)
	return boxes, skipped


# py3dbp Item(w, h, d): bizda w = uzunlik, h = kenglik, d = balandlik. Aylantirilgandan keyin
# get_dimension() dagi qaysi o'q asl "d" (ustun yig'ilgan o'q) — RotationType bo'yicha.
_STACK_AXIS = {0: 2, 1: 2, 2: 1, 3: 0, 4: 0, 5: 1}


def _columns(boxes, bay_height):
	"""Tezlik uchun (2026-12-05: 600 quti — 28 s, 1000 — 200 s): bitta qatorning bir xil qutilari
	fura balandligiga sig'adigan ustunlarga birlashtiriladi; ustun joylangach yana alohida
	qutilarga ajratiladi (qutilar ustun o'qi bo'ylab ketma-ket). {ustun nomi: [qutilar]}."""
	columns = {}
	group, key = [], None
	for box in boxes + [None]:
		box_key = None if box is None else (box["id"].rsplit("-", 1)[0], box["length_cm"], box["width_cm"], box["height_cm"], box["weight_kg"])
		if group and box_key != key:
			per = max(1, int(bay_height // flt(group[0]["height_cm"]))) if flt(group[0]["height_cm"]) else 1
			for i in range(0, len(group), per):
				columns[f"col{len(columns) + 1}"] = group[i : i + per]
			group = []
		if box is not None:
			group.append(box)
			key = box_key
	return columns


def _finalize_result(truck_type, boxes, skipped):
	result = _run_py3dbp(truck_type, boxes)
	result["skipped"] = skipped
	return result


# Prisep (2026-12-07): sxemada asosiy kuzovdan keyin, shu oraliq bilan (x o'qi bo'ylab) chiziladi.
TRAILER_GAP_CM = 80


def _bays(truck_type):
	"""Yuk bo'linmalari: asosiy kuzov ("fura") va prisep bo'lsa — "prisep". (nom, uzunlik, eni,
	balandlik, max og'irlik kg)."""
	bays = [("fura", flt(truck_type.ichki_uzunlik), flt(truck_type.ichki_kenglik), flt(truck_type.ichki_balandlik), flt(truck_type.tonna) * 1000)]
	if truck_type.get("prisep"):
		bays.append(
			("prisep", flt(truck_type.prisep_uzunlik), flt(truck_type.prisep_kenglik), flt(truck_type.prisep_balandlik), flt(truck_type.get("prisep_tonna")) * 1000)
		)
	return bays


def _run_py3dbp(truck_type, boxes):
	bays = _bays(truck_type)
	max_weight_kg = sum(b[4] for b in bays)
	offsets = {"fura": 0, "prisep": bays[0][1] + TRAILER_GAP_CM}

	packer = Packer()
	bins = {}
	for name, length, width, height, weight in bays:
		bins[name] = Bin(name, length, width, height, weight or float("inf"))
		packer.add_bin(bins[name])
	# Ustun (bir xil qutilar to'dasi) eng past bo'linmaga ham sig'sin.
	columns = _columns(boxes, min(b[3] for b in bays))
	for name, group in columns.items():
		first = group[0]
		packer.add_item(Item(name, first["length_cm"], first["width_cm"], first["height_cm"] * len(group), sum(flt(b["weight_kg"]) for b in group)))
	# Bitta quti faqat bitta bo'linmaga: avval kattasi (odatda kuzov), sig'maganlari — keyingisiga.
	packer.pack(bigger_first=True, distribute_items=True, number_of_decimals=2)

	placed = []
	for bay, bin_ in bins.items():
		for item in bin_.items:
			group = columns[item.name]
			dims = [float(v) for v in item.get_dimension()]
			axis = _STACK_AXIS[item.rotation_type]
			step = dims[axis] / len(group)
			dims[axis] = step
			for j, box in enumerate(group):
				position = [float(v) for v in item.position]
				position[axis] += j * step
				placed.append(
					{
						"id": box["id"],
						"order": box["order"],
						"part_name": box["part_name"],
						"bin": bay,
						"x_cm": position[0] + offsets[bay],
						"y_cm": position[1],
						"z_cm": position[2],
						"length_cm": dims[0],
						"width_cm": dims[1],
						"height_cm": dims[2],
						"rotation_type": item.rotation_type,
						"weight_kg": flt(box["weight_kg"]),
						"color_key": box.get("color_key") or box["part_name"],
					}
				)

	placed_names = {item.name for bin_ in bins.values() for item in bin_.items}
	unfitted = []
	for name in (n for n in columns if n not in placed_names):
		for box in columns[name]:
			unfitted.append(
				{
					"id": box["id"],
					"order": box["order"],
					"part_name": box["part_name"],
					"length_cm": box["length_cm"],
					"width_cm": box["width_cm"],
					"height_cm": box["height_cm"],
					"reason": "no_space",
				}
			)

	truck_volume = sum(b[1] * b[2] * b[3] for b in bays)
	trailer = (
		{"length_cm": bays[1][1], "width_cm": bays[1][2], "height_cm": bays[1][3], "max_weight_kg": bays[1][4], "offset_cm": offsets["prisep"]}
		if len(bays) > 1
		else None
	)
	used_volume = sum(p["length_cm"] * p["width_cm"] * p["height_cm"] for p in placed)
	used_weight = sum(p["weight_kg"] for p in placed)

	return {
		"truck": {
			"name": truck_type.name,
			"length_cm": flt(truck_type.ichki_uzunlik),
			"width_cm": flt(truck_type.ichki_kenglik),
			"height_cm": flt(truck_type.ichki_balandlik),
			"max_weight_kg": max_weight_kg,
			"trailer": trailer,
		},
		"summary": {
			"boxes_total": len(boxes),
			"boxes_placed": len(placed),
			"boxes_unfitted": len(unfitted),
			"volume_used_pct": round(used_volume / truck_volume * 100, 1) if truck_volume else 0,
			"weight_used_pct": round(used_weight / max_weight_kg * 100, 1) if max_weight_kg else 0,
		},
		"placed": placed,
		"unfitted": unfitted,
	}
