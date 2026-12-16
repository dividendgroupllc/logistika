# Copyright (c) 2026, sardorbek qamchibekov and contributors
# For license information, please see license.txt

# "Yuklar kuzatuvi" sahifasi (2026-11-26): barcha zakazlar bitta jadvalda. Har qator — Order
# Detail'ning bitta Xitoy furasidagi yuki:
#   Order | Xitoy fura | qayerda (zavodda / Xitoyda yo'lda — oxirgi joy / omborda — qaysi ombor) |
#   yuk va miqdori | KZ fura + omborga kirishi (Truck Dispatch) | ichki deklaratsiya | ED (Xitoy
#   Eksport Hujjati) | tashqi hujjat (Logistic Documentation) | KZ yo'lga chiqqani | KZ oxirgi joyi |
#   yetib borish (fakt yoki reja).
# Ma'lumot har hujjatdan bitta so'rov bilan olinadi (N+1 yo'q).

from collections import defaultdict

import frappe
from frappe import _
from frappe.utils import add_days, flt, get_fullname, getdate, today

from logistika.erp_for_logistics import ld_order, traccar_client
from logistika.erp_for_logistics.doctype.truck_dispatch.truck_dispatch import kz_trucks_for_plate
from logistika.mini_app import xarita

BOSQICHLAR = ("zavodda", "xitoy_yolda", "omborda", "ortildi", "kz_yolda", "yetkazildi")
# Order belgilari — sahifada Order yonida ko'rinib turadi (2026-12-11).
BELGILAR = ("xavfli_yuk", "zavod_yetkazadi", "sborniy_zakaz")


def _require_role():
	# 2026-12-11: rollar Logistika Settings'dan (Custom Role) — sahifa ochiladigan har kim ma'lumotni ham oladi.
	from logistika.erp_for_logistics import sahifa_ruxsat

	if not sahifa_ruxsat.ruxsat_bor():
		raise frappe.PermissionError(_("Bu sahifa logistika xodimlari uchun"))


def _last_by(rows, key):
	"""Har kalit bo'yicha birinchi uchragan qator (rows — eng yangisi birinchi tartibda)."""
	out = {}
	for r in rows:
		out.setdefault(key(r), r)
	return out


@frappe.whitelist()
def rows(include_delivered=1):
	_require_role()
	orders = {
		o.name: o
		for o in frappe.get_all("Order", filters={"docstatus": ["<", 2]}, fields=["name", "kliyent", "yetkazish_sanasi", "yetkazish_manzili", "creation", "xitoy_eksport_bizda", "ed_cmr_bizda",
			"xitoy_postavshik", "yuklash_joyi", *BELGILAR])
	}
	details = frappe.get_all(
		"Order Detail", filters={"order": ["in", list(orders) or [""]]}, fields=["name", "order", "kliyent", "ombor", "xitoy_postavshik"], order_by="name desc"
	)
	if not details:
		return {"rows": [], "today": today()}
	od_names = [d.name for d in details]
	trucks = frappe.get_all(
		"Order Detail Fura",
		filters={"parenttype": "Order Detail", "parent": ["in", od_names]},
		fields=[
			"parent", "idx", "xitoy_mashina_nomeri", "zavoddan_chiqish_sanasi", "kelish_sanasi", "fakt_chiqish_sanasi",
			"fakt_kelish_sanasi", "taxminiy_tonna", "taxminiy_kub", "fakt_tonna", "fakt_kub", "ichki_deklaratsiya",
		],
		order_by="parent asc, idx asc",
	)
	china_track = _last_by(
		frappe.get_all(
			"Internal Logistics Tracking",
			filters={"parenttype": "Order Detail", "parent": ["in", od_names]},
			fields=["parent", "fura", "sana", "qayerdaligi"],
			order_by="sana desc, vaqt desc, idx desc",
		),
		lambda r: (r.parent, r.fura or ""),
	)
	cargo = defaultdict(list)
	# Yuk qaysi zavoddan (2026-12-11): fura pekin listlarining zavodi; pekin list yo'q bo'lsa — Order Detail / Order zavodi.
	zavodlar = defaultdict(list)
	for r in frappe.db.sql(
		"""select d.order_detail, d.xitoy_mashina_nomeri as plate, d.xitoy_postavshik, i.part_name, i.quantity
		from `tabInternal Logistics Item` i inner join `tabIchki Deklaratsiya` d on d.name = i.parent
		where i.parenttype = 'Ichki Deklaratsiya' and d.order_detail in %(ods)s order by d.name, i.idx""",
		{"ods": tuple(od_names)},
		as_dict=True,
	):
		cargo[(r.order_detail, r.plate)].append({"nomi": r.part_name, "soni": flt(r.quantity, 3)})
		if r.xitoy_postavshik and r.xitoy_postavshik not in zavodlar[(r.order_detail, r.plate)]:
			zavodlar[(r.order_detail, r.plate)].append(r.xitoy_postavshik)
	od_zavodlar = defaultdict(list)
	for r in frappe.get_all(
		"Order Detail Zavod", filters={"parenttype": "Order Detail", "parent": ["in", od_names]}, fields=["parent", "zavod"], order_by="parent asc, idx asc"
	):
		if r.zavod:
			od_zavodlar[r.parent].append(r.zavod)
	intake = {
		(r.order, r.fura): r
		for r in frappe.db.sql(
			"""select distinct it.`order`, w.name, w.fura, w.ombor, w.sana, w.tarozi_farq, w.kirish_vazni, w.chiqish_vazni, w.tarozi_yuk_vazni,
			ifnull(w.foydalanuvchi, w.owner) as kim
			from `tabWarehouse Intake Item` it
			inner join `tabWarehouse Intake` w on w.name = it.parent
			where w.docstatus = 1 and it.`order` in %(ods)s""",
			{"ods": tuple(od_names)},
			as_dict=True,
		)
	}
	# Tushirish rasmlari (2026-12-16: 卸货重量及照片 — kuzatuvda ham ko'rinsin).
	wi_photos = defaultdict(list)
	if intake:
		for r in frappe.get_all(
			"Ombor Rasm",
			filters={"parenttype": "Warehouse Intake", "parent": ["in", list({w.name for w in intake.values()})], "rasm": ["is", "set"]},
			fields=["parent", "bosqich", "rasm"],
			order_by="parent asc, idx asc",
		):
			wi_photos[r.parent].append({"bosqich": r.bosqich, "rasm": r.rasm})
	for w in intake.values():
		w.rasmlar = wi_photos.get(w.name, [])
	loaded = defaultdict(list)
	# Qaysi hujjat bilan ortildi (2026-12-11, sahifadan ochish uchun): {(Order Detail, Xitoy fura, KZ fura): [{doctype, name}]}.
	loaded_by = defaultdict(list)
	loaded_on = {}
	for r in frappe.db.sql(
		"""select 'KZ Truck Loading' as dt, l.name, li.`order` as od, li.china_truck, l.kz_truck, l.sana from `tabKZ Load Item` li
		inner join `tabKZ Truck Loading` l on l.name = li.parent
		where l.docstatus = 1 and li.`order` in %(ods)s
		union
		select 'Peregruz' as dt, p.name, pi.`order` as od, pi.china_truck, p.kz_truck, p.sana from `tabPeregruz Item` pi
		inner join `tabPeregruz` p on p.name = pi.parent
		where p.docstatus = 1 and pi.`order` in %(ods)s and pi.fakt_transload > 0
		order by name""",
		{"ods": tuple(od_names)},
		as_dict=True,
	):
		# Necha kundan beri ortilgan (2026-12-14) — eng birinchi ortish sanasi.
		if r.sana and (not loaded_on.get((r.od, r.china_truck)) or getdate(r.sana) < loaded_on[(r.od, r.china_truck)]):
			loaded_on[(r.od, r.china_truck)] = getdate(r.sana)
		if r.kz_truck and r.kz_truck not in loaded[(r.od, r.china_truck)]:
			loaded[(r.od, r.china_truck)].append(r.kz_truck)
		ref = {"doctype": r.dt, "name": r.name}
		if r.kz_truck and ref not in loaded_by[(r.od, r.china_truck, r.kz_truck)]:
			loaded_by[(r.od, r.china_truck, r.kz_truck)].append(ref)

	order_names = list({d.order for d in details})
	dispatch = defaultdict(dict)
	devices = {}
	# 2026-11-30: KZ fura aniq Xitoy furalarga biriktirilishi mumkin (Truck Dispatch Fura) —
	# {Order: {KZ fura: [Xitoy furalar] yoki None (umumiy)}}; to'lish foizi.
	assigned = defaultdict(dict)
	fill = {}
	td_rows = frappe.get_all(
		"Truck Dispatch",
		filters={"order": ["in", order_names]},
		fields=["name", "order", "mashina_raqami", "omborga_kirish_sanasi", "gps_device_id", "toldirish_foiz", "ortish_rejasi"],
		order_by="creation asc",
	)
	td_plates = defaultdict(list)
	td_doc = {}
	for r in frappe.get_all(
		"Truck Dispatch Fura",
		filters={"parenttype": "Truck Dispatch", "parent": ["in", [t.name for t in td_rows] or [""]]},
		fields=["parent", "china_truck"],
		order_by="parent asc, idx asc",
	):
		td_plates[r.parent].append(r.china_truck)
	for r in td_rows:
		if r.mashina_raqami and r.gps_device_id:
			devices[(r.order, r.mashina_raqami)] = r.gps_device_id.strip()
		if r.mashina_raqami:
			td_doc[(r.order, r.mashina_raqami)] = r
			dispatch[r.order][r.mashina_raqami] = r.omborga_kirish_sanasi
			assigned[r.order][r.mashina_raqami] = td_plates.get(r.name) or None
			fill[(r.order, r.mashina_raqami)] = flt(r.toldirish_foiz, 1) if td_plates.get(r.name) else None
	xeh, xeh_name = {}, {}
	for r in frappe.db.sql(
		"""select h.name, h.`order`, f.fura, h.status from `tabXitoy Eksport Fura` f
		inner join `tabXitoy Eksport Hujjati` h on h.name = f.parent
		where h.docstatus < 2 and h.`order` in %(orders)s order by h.creation""",
		{"orders": tuple(order_names)},
		as_dict=True,
	):
		xeh[(r.order, r.fura)] = r.status
		xeh_name[(r.order, r.fura)] = r.name
	# Xitoy eksport paketi (2026-12-12): ish paketda (Order + KZ fura) yuradi — holati paketdan (zavodlarning eng
	# shoshilinchisi); paket bo'lmagan eski yozuvda XEH holati qoladi.
	xep_name = {}
	for r in frappe.get_all("Xitoy Eksport Paketi", filters={"order": ["in", order_names]}, fields=["name", "order", "kz_truck", "holat"], order_by="creation asc"):
		xep_name[(r.order, r.kz_truck)] = r.name
		if r.holat:
			xeh[(r.order, r.kz_truck)] = r.holat
	# 2026-12-12: bitta mijoz + bitta KZ fura = bitta LD — ikkinchi Order `orderlar`da (vergulli ro'yxat).
	ld = {
		(o, r.kz_truck): r
		for o, r in ld_order.expand(
			frappe.get_all(
				"Logistic Documentation",
				filters={"docstatus": ["<", 2]},
				or_filters={"order": ["in", order_names], "orderlar": ["like", "%,%"]},
				fields=["name", "order", "orderlar", "kz_truck", "status", "ed_cmr_tayyor", "ed_tayyor"],
				order_by="creation asc",
			)
		)
		if o in order_names
	}
	transits = {
		(r.order, r.kz_truck): r
		for r in frappe.get_all(
			"KZ Transit",
			filters={"order": ["in", order_names], "docstatus": ["<", 2]},
			fields=["name", "order", "kz_truck", "holati", "yolga_chiqqan_vaqt", "fakt_yetib_borgan"],
			order_by="creation asc",
		)
	}
	kz_track = _last_by(
		frappe.get_all(
			"KZ Route Point",
			filters={"parenttype": "KZ Transit", "parent": ["in", [t.name for t in transits.values()] or [""]]},
			fields=["parent", "sana", "joylashuv"],
			order_by="sana desc, vaqt desc, idx desc",
		),
		lambda r: r.parent,
	)

	# KZ ortish tarozisi farqi (2026-11-29) — (Order, KZ fura) bo'yicha oxirgi submit qilingan.
	kz_scale, loader = {}, {}
	# Bitta KZ furada bir nechta mijoz (2026-12-01) — Order qatorlardan (Order Detail orqali).
	for r in frappe.db.sql(
		"""select distinct od.`order`, l.kz_truck, l.tarozi_farq, l.foydalanuvchi, l.owner, l.creation
		from `tabKZ Truck Loading` l
		inner join `tabKZ Load Item` i on i.parent = l.name and i.parenttype = 'KZ Truck Loading'
		inner join `tabOrder Detail` od on od.name = i.`order`
		where l.docstatus = 1 and od.`order` in %(orders)s
		order by l.creation asc""",
		{"orders": tuple(order_names) or ("",)},
		as_dict=True,
	):
		kz_scale[(r.order, r.kz_truck)] = r.tarozi_farq
		loader[(r.order, r.kz_truck)] = get_fullname(r.foydalanuvchi or r.owner)
	# KZ ortish rejalari (2026-12-12, Order qatorida "Ortish plani" ustuni) — (Order Detail, Xitoy fura) bo'yicha.
	plans = defaultdict(list)
	for r in frappe.db.sql(
		"""select distinct i.`order` as od, i.china_truck, p.name, p.holat, p.creation from `tabKZ Ortish Rejasi Item` i
		inner join `tabKZ Ortish Rejasi` p on p.name = i.parent
		where i.parenttype = 'KZ Ortish Rejasi' and p.docstatus < 2 and i.`order` in %(ods)s order by p.creation""",
		{"ods": tuple(od_names)},
		as_dict=True,
	):
		ref = {"name": r.name, "holat": r.holat}
		if ref not in plans[(r.od, r.china_truck or "")]:
			plans[(r.od, r.china_truck or "")].append(ref)
	od_of = {d.name: d for d in details}
	telegram_clients = _telegram_clients({o.kliyent for o in orders.values() if o.kliyent})
	on_road = [t for t in transits.values() if t.holati == "Yo'lda" and not t.fakt_yetib_borgan]
	fixes = _last_fixes() if on_road else None
	settings = frappe.get_single("Logistika Settings")
	out = []
	for t in trucks:
		d = od_of[t.parent]
		o = orders[d.order]
		plate = t.xitoy_mashina_nomeri or ""
		kz_trucks = loaded.get((d.name, plate), [])
		if kz_trucks:
			# 2026-12-12 (prod AQ3060): yukning bir qismi ortilgan, qolgani boshqa KZ furaga rejada — shu Xitoy furaga aniq
			# biriktirilgan, hali ortilmagan KZ furalar ham (umumiy Truck Dispatch — yo'q, u hamma qatorga tegishli).
			extra = [kt for kt, plates in assigned.get(d.order, {}).items() if plates and plate in plates and kt not in kz_trucks]
		else:
			extra = kz_trucks_for_plate(assigned.get(d.order, {}), plate)
		kz = []
		for truck, planned in [(kt, False) for kt in kz_trucks] + [(kt, True) for kt in extra]:
			doc = ld.get((d.order, truck)) or frappe._dict()
			tr = transits.get((d.order, truck)) or frappe._dict()
			point = kz_track.get(tr.name) if tr.name else None
			kz.append(
				{
					"truck": truck,
					"reja": planned,
					"kirish": dispatch.get(d.order, {}).get(truck),
					"xeh": xeh.get((d.order, truck)),
					"ld": doc.status,
					"ed": doc.ed_cmr_tayyor or 0,  # CMR tayyor (brokerga) — 2026-12-11: ED alohida, eng oxirida
					"ed_tayyor": doc.ed_tayyor or 0,
					"transit": tr.name,
					"holati": tr.holati,
					"chiqdi": getdate(tr.yolga_chiqqan_vaqt) if tr.yolga_chiqqan_vaqt else None,
					"fakt": tr.fakt_yetib_borgan,
					"joy": point.joylashuv if point else None,
					"joy_sana": point.sana if point else None,
					"tarozi_farq": None if planned else kz_scale.get((d.order, truck)),
					"toldirish": fill.get((d.order, truck)),
					"ortdi": None if planned else loader.get((d.order, truck)),
					# Hujjatni mijoz o'zi qiladi (Order belgilari, 2026-11-30).
					"xeh_mijozda": o.xitoy_eksport_bizda == 0,
					"ed_mijozda": o.ed_cmr_bizda == 0,
					**_gps_state(tr, devices.get((d.order, truck)), fixes),
					# Sahifadan har hujjatga kirish (2026-12-11).
					"hujjat": {
						"td": (td_doc.get((d.order, truck)) or frappe._dict()).name,
						"reja": (td_doc.get((d.order, truck)) or frappe._dict()).ortish_rejasi,
						"ortish": [] if planned else loaded_by.get((d.name, plate, truck), []),
						"xeh": xeh_name.get((d.order, truck)),
						"xep": xep_name.get((d.order, truck)),
						"ld": doc.name,
						"transit": tr.name,
					},
				}
			)
		row = _row(o, d, t, plate, kz, china_track, cargo, intake)
		row["zavodlar"] = (
			zavodlar.get((d.name, plate)) or od_zavodlar.get(d.name) or [z for z in (d.xitoy_postavshik or o.xitoy_postavshik,) if z]
		)
		row["telegram"] = row["client"] in telegram_clients
		row["rejalar"] = plans.get((d.name, plate), [])
		qabul_bor = (d.name, plate) in intake
		row["kun"] = _kun(row, t, loaded_on.get((d.name, plate)))
		row["muammolar"] = _muammolar(row, t, qabul_bor)
		row["keyingi"] = _keyingi(row, qabul_bor, settings)
		if row["bosqich"] == "yetkazildi" and not int(include_delivered or 0):
			continue
		out.append(row)
	# Bitta Order qatorlari yonma-yon (sahifada har Order o'z rangida), yangi Order'lar tepada;
	# Order ichidagi tartib (Order Detail, fura) saqlanadi — sort barqaror.
	out.sort(key=lambda r: (orders[r["order"]].creation, r["order"]), reverse=True)
	# 2026-12-04: yetkazilganlar ham ko'rsatiladi — eng oxirida (barqaror sort: tartib saqlanadi).
	out.sort(key=lambda r: r["bosqich"] == "yetkazildi")
	return {"rows": out, "today": today(), "ochish": _read_rights()}


# ---------------------------------------------------------------- Muammolar (2026-12-12) ----
# Jarayonda tashlab ketilgan qadam — sahifada qizil, "Muammolar" tugmasi bilan hammasi birdan (prod: Ulugbek Jihozvent-2 —
# KZ furalar yetib borgan, lekin KZ Truck Loading qilinmagan). Keyingi qadam bor, oldingisi yo'q bo'lsa — muammo.
TRANSIT_KETDI = ("Yo'lda", "Yakunlangan")


def _ketdi(k):
	return bool(k.get("chiqdi") or k.get("fakt") or k.get("holati") in TRANSIT_KETDI)


def _muammolar(row, t, qabul_bor):
	out = []

	def add(kod, matn):
		if not any(m["kod"] == kod and m["matn"] == matn for m in out):
			out.append({"kod": kod, "matn": matn})

	kz = row["kz"]
	if row["bosqich"] != "zavodda" and not row["yuk"]:
		add("pekin_yoq", _("Pekin list yo'q"))
	kzl = any(o["doctype"] == "KZ Truck Loading" for k in kz for o in (k["hujjat"]["ortish"] or []))
	if not qabul_bor and (t.fakt_kelish_sanasi or kzl):
		add("qabul_yoq", _("Omborga qabul (Warehouse Intake) tasdiqlanmagan, lekin yuk omborga kelgan yoki ortilgan"))
	for k in kz:
		if not _ketdi(k):
			continue
		if k["reja"]:
			add("ortish_yoq", _("KZ fura {0} yo'lga chiqqan, lekin ombordan ortish (KZ Truck Loading) qilinmagan").format(k["truck"]))
		if not k["ld"] and not k["ed_mijozda"]:
			add("ld_yoq", _("KZ fura {0} yo'lga chiqqan, lekin LD yo'q").format(k["truck"]))
		if not k["xeh"] and not k["xeh_mijozda"]:
			add("xeh_yoq", _("KZ fura {0} yo'lga chiqqan, lekin Xitoy eksport paketi yo'q").format(k["truck"]))
	# 2026-12-14 (rahbar takliflari)
	kecha = add_days(getdate(today()), -1)
	for k in kz:
		if _yetib_bordi(k):
			add("yetib_bordi", _("KZ fura {0} yetib bordi, lekin KZ Transit yopilmagan").format(k["truck"]))
		if (k.get("holati") == "Yo'lda" and not k.get("fakt") and k.get("gps") != "online" and k.get("chiqdi") and getdate(k["chiqdi"]) <= kecha
				and (not k.get("joy_sana") or getdate(k["joy_sana"]) < kecha)):
			add("joy_yoq", _("KZ fura {0} yo'lda, 24 soatdan beri na GPS signali, na qo'lda kiritilgan joy bor").format(k["truck"]))
	if row["bosqich"] != "yetkazildi" and not row["eta"]["reja"]:
		add("sana_yoq", _("Mijozga yetkazish sanasi kiritilmagan"))
	kun = row.get("kun") or {}
	if row["bosqich"] == "ortildi" and kun.get("soni", 0) > ORTILDI_MEYOR and any(k["ld"] == LD_PEREGRUZ for k in kz if not k["reja"]):
		add("peregruz_kech", _("Ortilganiga {0} kun bo'ldi, LD hali «Peregruz qilinyapti»").format(kun["soni"]))
	if row["gps_offline"]:
		add("gps", _("KZ fura yo'lda, GPS signali yo'q"))
	if row["tarozi_muammo"]:
		add("tarozi", _("Tarozi va hisob farqi 10% dan ko'p"))
	return out


# ---------------------------------------------------------------- Keyingi qadam, necha kun (2026-12-14) ----
# Rahbar jadvalga qarab kim ushlab turganini ko'radi: har qatorda hozir to'xtab turgan qadam va mas'uli; shu bosqichda
# necha kundan beri turgani, me'yordan oshsa qizil.
OMBOR_MEYOR = 5  # kun: omborda, KZ furaga ortilmagan
ORTILDI_MEYOR = 3  # kun: ortilgan, yo'lga chiqmagan
LD_PEREGRUZ, LD_INVOICE, LD_ED_CMR = "Peregruz qilinyapti", "Mijozdan invoice va pekin list kutilyapti", "ED va CMR qilinyapti"
LD_YETISHMAYDI, LD_BROKERDA = "Hujjat yetishmaydi", "Tranzitniy oformleniya qilinyapti"
XIL, ILB, TLB, OMBORCHI = "Xitoy Ichki Logistikasi", "Ichki logistika bo'limi", "Tashqi logistika bo'limi", "Omborchi"


def _yetib_bordi(k):
	return bool((k.get("joy") or "").startswith("Yetib bordi") and not k.get("fakt") and k.get("holati") != "Yakunlangan")


def _kun(row, t, ortildi_sana):
	bosqich, bugun = row["bosqich"], getdate(today())
	kech = False
	if bosqich == "xitoy_yolda":
		start = t.fakt_chiqish_sanasi
		kech = bool(t.kelish_sanasi and getdate(t.kelish_sanasi) < bugun)
	elif bosqich == "omborda":
		start = t.fakt_kelish_sanasi or row["qayerda"].get("sana")
	elif bosqich == "ortildi":
		start = ortildi_sana or t.fakt_kelish_sanasi
	elif bosqich == "kz_yolda":
		chiqdi = [getdate(k["chiqdi"]) for k in row["kz"] if not k["reja"] and k.get("chiqdi")]
		start = min(chiqdi) if chiqdi else None
		kech = row["eta"]["kech"]
	else:
		return None
	if not start:
		return None
	soni = max((bugun - getdate(start)).days, 0)
	if bosqich == "omborda":
		kech = soni > OMBOR_MEYOR
	elif bosqich == "ortildi":
		kech = soni > ORTILDI_MEYOR
	return {"soni": soni, "kech": kech}


def _keyingi(row, qabul_bor, settings):
	from logistika.erp_for_logistics.doctype.logistic_documentation.logistic_documentation import STEPS, step_users

	def rol(qadam, role):
		return {"qadam": _(qadam), "masul": _(role)}

	def ld_step(qadam, key):
		users = [u for u in step_users(key, settings) if u]
		return {"qadam": _(qadam), "masul": ", ".join(get_fullname(u) for u in users) if users else _(STEPS[key][1])}

	bosqich = row["bosqich"]
	if bosqich == "yetkazildi":
		return None
	if bosqich == "zavodda":
		return rol("Zavoddan chiqishi", XIL)
	if bosqich == "xitoy_yolda":
		return rol("Omborga yetib kelishi", XIL) if row["yuk"] else rol("Pekin list yuklash", ILB)
	if bosqich == "omborda":
		if not qabul_bor:
			return rol("Omborga qabul (Warehouse Intake)", OMBORCHI)
		if not row.get("rejalar"):
			return rol("KZ ortish rejasi", ILB)
		if not row["kz"]:
			return rol("KZ fura biriktirish (Truck Dispatch)", TLB)
		return rol("KZ furaga ortish", OMBORCHI)
	if bosqich == "ortildi":
		k = next((k for k in row["kz"] if not k["reja"] and not _ketdi(k)), None) or row["kz"][0]
		if not k["xeh"] and not k["xeh_mijozda"]:
			return rol("Xitoy eksport paketi", ILB)
		if not k["ed_mijozda"]:
			if k["ld"] in (None, "", LD_PEREGRUZ):
				return ld_step("LD: peregruz danniy", "peregruz")
			if k["ld"] == LD_INVOICE:
				return ld_step("LD: invoice kutilyapti", "peregruz")
			if k["ld"] in (LD_ED_CMR, LD_YETISHMAYDI):
				return ld_step("LD: ED va CMR", "ed_cmr")
			if k["ld"] == LD_BROKERDA:
				return ld_step("LD: tranzit rasmiylashtiruv", "broker")
		return rol("KZ yo'lga chiqishi (KZ Transit)", TLB)
	if any(_yetib_bordi(k) for k in row["kz"]):
		return rol("KZ Transit'ni yopish", TLB)
	return rol("Kunlik joyni yozish", TLB)


# Sahifadagi hujjat havolalari (2026-12-11): o'qish huquqi bo'lmagan hujjat turi — oddiy matn.
LINK_DOCTYPES = (
	"Order", "Order Detail", "Ichki Deklaratsiya", "Warehouse Intake", "Truck Dispatch", "KZ Ortish Rejasi",
	"KZ Truck Loading", "Peregruz", "Xitoy Eksport Hujjati", "Xitoy Eksport Paketi", "Logistic Documentation", "KZ Transit",
)


def _read_rights():
	return {dt: bool(frappe.has_permission(dt, "read")) for dt in LINK_DOCTYPES}


def _telegram_clients(customers):
	"""Telegram botga ulangan Contact'i bor mijozlar (sahifada "Telegram ulanmagan" belgisi)."""
	if not customers:
		return set()
	return set(
		frappe.db.sql_list(
			"""select distinct dl.link_name from `tabDynamic Link` dl inner join `tabContact` c on c.name = dl.parent
			where dl.parenttype = 'Contact' and dl.link_doctype = 'Customer' and dl.link_name in %(c)s
				and ifnull(c.telegram_chat_id, '') != ''""",
			{"c": tuple(customers)},
		)
	)


# ---------------------------------------------------------------- GPS holati (2026-11-28) ----
# Yo'ldagi KZ fura signali — Traccar'dagi oxirgi nuqta vaqti (barcha qurilmalar bitta so'rovda,
# 2 daqiqa kesh). KZ Transit.gps_offline kuniga bir marta yangilanadi — sahifa uchun eski.
FIXES_CACHE = "yuklar_kuzatuvi:gps_fixes"


def _last_fixes():
	"""{uniqueId: fixTime} yoki None (Traccar sozlanmagan / javob bermadi — noma'lum)."""
	cached = frappe.cache().get_value(FIXES_CACHE)
	if cached is not None:
		return cached
	creds = traccar_client.get_credentials()
	if not all(creds):
		return None
	url, user, password = creds
	try:
		devices = traccar_client.traccar_get(url, "/api/devices", (user, password))
		positions = traccar_client.traccar_get(url, "/api/positions", (user, password))
	except Exception:
		frappe.log_error(title="Yuklar kuzatuvi: Traccar javob bermadi")
		return None
	fix_by_id = {p.get("deviceId"): p.get("fixTime") for p in positions or []}
	result = {d.get("uniqueId"): fix_by_id.get(d.get("id")) for d in devices or [] if d.get("uniqueId")}
	frappe.cache().set_value(FIXES_CACHE, result, expires_in_sec=120)
	return result


def _gps_state(transit, device, fixes):
	"""gps: "online" | "offline" (signal 3 soatdan eski yoki yo'q) | "yoq" (qurilma
	kiritilmagan) | None (yo'lda emas yoki Traccar noma'lum)."""
	if not transit or transit.holati != "Yo'lda" or transit.fakt_yetib_borgan or fixes is None:
		return {"gps": None, "gps_vaqt": None}
	if not device:
		return {"gps": "yoq", "gps_vaqt": None}
	fix = fixes.get(device)
	return {"gps": "online" if fix and traccar_client.is_fresh({"fixTime": fix}) else "offline", "gps_vaqt": fix}


SCALE_LIMIT = 10  # % — ombor_tarozi.MISMATCH bilan bir xil


def _scale_problem(farq):
	return abs(flt(farq)) > SCALE_LIMIT


def _row(o, d, t, plate, kz, china_track, cargo, intake):
	# Oxirgi ichki logistika joyi (kunlik kuzatuv) va qaysi omborga tushadi (2026-11-29).
	point = china_track.get((d.name, plate)) or china_track.get((d.name, ""))
	if t.fakt_kelish_sanasi:
		wi = intake.get((d.name, plate)) or frappe._dict()
		qayerda = {
			"turi": "ombor",
			"ombor": wi.ombor or d.ombor,
			"sana": wi.sana or t.fakt_kelish_sanasi,
			"tarozi_farq": wi.tarozi_farq,
			"tushirdi": get_fullname(wi.kim) if wi.kim else None,  # kim tushirib oldi (2026-11-30)
			"wi": wi.name,  # Warehouse Intake — sahifadan ochish (2026-12-11)
			# Tarozi og'irliklari va rasmlar (2026-12-16).
			"kirish_vazni": wi.kirish_vazni,
			"chiqish_vazni": wi.chiqish_vazni,
			"tarozi_yuk_vazni": wi.tarozi_yuk_vazni,
			"rasmlar": wi.rasmlar or [],
		}
	elif t.fakt_chiqish_sanasi:
		qayerda = {"turi": "yolda", "ombor": d.ombor, "sana": point.sana if point else t.fakt_chiqish_sanasi, "reja": t.kelish_sanasi}
	else:
		qayerda = {"turi": "zavodda", "ombor": d.ombor, "reja": t.zavoddan_chiqish_sanasi}
	qayerda["joy"] = point.qayerdaligi if point else None
	qayerda["joy_sana"] = point.sana if point else None

	loaded = [k for k in kz if not k["reja"]]
	# Rejadagi, hali yo'lga chiqmagan KZ fura bor — yukning bir qismi omborda, "yetkazildi" emas (2026-12-12).
	kutmoqda = any(k["reja"] and not _ketdi(k) for k in kz)
	if loaded and all(k["fakt"] for k in loaded) and kutmoqda and t.fakt_kelish_sanasi:
		bosqich = "omborda"  # ortilgan qismi yetib bordi, qolgani omborda rejada
	elif loaded and all(k["fakt"] for k in loaded):
		bosqich = "yetkazildi"
	elif any(k["chiqdi"] or k["holati"] == "Yo'lda" for k in loaded):
		bosqich = "kz_yolda"
	elif loaded:
		bosqich = "ortildi"  # KZ furaga ortildi — hujjat / chiqish kutmoqda (2026-12-14)
	elif t.fakt_kelish_sanasi:
		bosqich = "omborda"
	elif t.fakt_chiqish_sanasi:
		bosqich = "xitoy_yolda"
	else:
		bosqich = "zavodda"

	# Yetib borish (2026-12-11): necha kun kech — reja (Order "Mijozga yetkazish sanasi") bilan; yetkazilgan bo'lsa
	# fakt sana bilan, hali yo'lda bo'lsa bugun bilan.
	plan = o.yetkazish_sanasi
	if bosqich == "yetkazildi":
		sana = max(getdate(k["fakt"]) for k in loaded)
		kech_kun = (sana - getdate(plan)).days if plan else 0
		eta = {"sana": sana, "fakt": True, "reja": plan}
	else:
		kech_kun = (getdate(today()) - getdate(plan)).days if plan else 0
		eta = {"sana": plan, "fakt": False, "reja": plan}
	eta["kech_kun"] = max(kech_kun, 0)
	eta["kech"] = eta["kech_kun"] > 0

	fakt = flt(t.fakt_tonna) > 0
	yuk = cargo.get((d.name, plate), [])
	return {
		"key": f"{d.name}|{plate}",
		"order": o.name,
		"client": o.kliyent or d.kliyent,
		"order_detail": d.name,
		"plate": plate,
		"ombor": d.ombor,  # boradigan ombor (Order Detail'da kiritilgan) — alohida ustun
		"manzil": o.get("yetkazish_manzili") or None,  # mijozga qayerda tushiriladi (Order), 2026-12-09
		"yuklash_joyi": o.get("yuklash_joyi") or None,  # Xitoyda qayerdan yuklanadi (Order), 2026-12-11
		"belgilar": [b for b in BELGILAR if o.get(b)],
		"bosqich": bosqich,
		"qayerda": qayerda,
		"yuk": yuk,
		# Fura Xitoydan chiqdi, pekin list hali yo'q — sahifada qizil qator (2026-11-28).
		"pekin_yoq": bosqich == "xitoy_yolda" and not yuk,
		# Tarozi va hisob farqi 10% dan oshgan — tushirishda yoki KZ ortishda (2026-11-29).
		"tarozi_muammo": _scale_problem(qayerda.get("tarozi_farq")) or any(_scale_problem(k.get("tarozi_farq")) for k in kz),
		# KZ fura yo'lda, lekin GPS signali yo'q — sahifada qizil miltillaydi (2026-11-28).
		"gps_offline": bosqich == "kz_yolda" and any(k.get("gps") in ("offline", "yoq") for k in kz),
		"tonna": flt(t.fakt_tonna if fakt else t.taxminiy_tonna, 3),
		"kub": flt(t.fakt_kub if flt(t.fakt_kub) > 0 else t.taxminiy_kub, 3),
		"fakt": fakt,
		"ichki": t.ichki_deklaratsiya,
		"kz": kz,
		"eta": eta,
	}


# ---------------------------------------------------------------- Order hujjatlari (2026-12-11) ---
# Sahifada Order bir marta, ichma-ich ochiladi: ichida Xitoy furalar va Order'ning hamma hujjati — qaysi
# holatda, kim qachon yaratdi, kim oxirgi o'zgartirdi. Pul maydonlari olinmaydi (faqat quyidagi maydonlar).
HUJJAT_TURLARI = (
	"Order", "Order Detail", "Ichki Deklaratsiya", "Truck Dispatch", "KZ Ortish Rejasi", "Warehouse Intake",
	"KZ Truck Loading", "Peregruz", "Xitoy Eksport Hujjati", "Xitoy Eksport Paketi", "Logistic Documentation", "KZ Transit",
)
HOLAT_MAYDONLARI = ("status", "holat", "holati")
MALUMOT_MAYDONLARI = ("xitoy_mashina_nomeri", "pekin_raqami", "fura", "mashina_raqami", "kz_truck", "ombor", "mahsulot_nomi")
TASDIQ = {0: "Qoralama", 1: "Tasdiqlangan", 2: "Bekor qilingan"}


@frappe.whitelist()
def hujjatlar(order):
	"""[{doctype, doctype_label, name, holat, holat_asl, tasdiq, malumot, yaratdi, yaratilgan, ozgartirdi,
	ozgargan, ochish}] — jarayon tartibida (Order → ... → KZ Transit), har tur ichida yaratilgan vaqti bo'yicha."""
	from logistika.erp_for_logistics import order_tarixi

	_require_role()
	if not frappe.db.exists("Order", order):
		raise frappe.DoesNotExistError(_("Order topilmadi"))
	docs = order_tarixi.related_documents(order)
	names_cache = {}

	def who(user):
		if user not in names_cache:
			names_cache[user] = get_fullname(user) if user else ""
		return names_cache[user]

	out = []
	for doctype in HUJJAT_TURLARI:
		names = docs.get(doctype) or []
		if not names:
			continue
		meta = frappe.get_meta(doctype)
		holat = next((f for f in HOLAT_MAYDONLARI if meta.has_field(f)), None)
		info = [f for f in MALUMOT_MAYDONLARI if meta.has_field(f)]
		fields = ["name", "docstatus", "owner", "creation", "modified_by", "modified", *([holat] if holat else []), *info]
		for d in frappe.get_all(doctype, filters={"name": ["in", names]}, fields=fields, order_by="creation asc"):
			value = d.get(holat) if holat else None
			out.append(
				{
					"doctype": doctype,
					"doctype_label": _(doctype),
					"name": d.name,
					"holat": _(value) if value else "",
					"holat_asl": value or "",
					"tasdiq": _(TASDIQ[d.docstatus]) if meta.is_submittable or d.docstatus == 2 else "",
					"malumot": " · ".join(str(d.get(f)) for f in info if d.get(f)),
					"yaratdi": who(d.owner),
					"yaratilgan": str(d.creation),
					"ozgartirdi": who(d.modified_by),
					"ozgargan": str(d.modified),
					"ochish": bool(frappe.has_permission(doctype, "read", doc=d.name)),
				}
			)
	return out


# ---------------------------------------------------------------- xarita (2026-11-28) ----------
# "Xarita" ko'rinishi — hozir yo'lda turgan KZ furalar (KZ Transit "Yo'lda", yetib bormagan) va
# bitta furaning to'liq yo'li (vaqt sirpang'ichi uchun vaqtli nuqtalar). Yo'l — Traccar'dan
# ("Yo'lga chiqdi"dan beri; mijoz xaritasidagi bilan bir xil, 2 daqiqa kesh). Brauzerga faqat
# koordinatalar ketadi — qurilma ID va Traccar manzili emas.
ROUTE_POINTS = 600
TRANSIT_FIELDS = ["name", "order", "kz_truck", "yolga_chiqqan_vaqt", "sana", "fakt_yetib_borgan", "holati"]


@frappe.whitelist()
def map_data():
	_require_role()
	transits = frappe.get_all(
		"KZ Transit",
		filters={"docstatus": ["<", 2], "holati": "Yo'lda", "fakt_yetib_borgan": ["is", "not set"]},
		fields=TRANSIT_FIELDS,
		order_by="yolga_chiqqan_vaqt asc",
	)
	return {"trucks": [_truck(t) for t in transits], "map": xarita.map_tiles()}


@frappe.whitelist()
def truck_route(transit):
	_require_role()
	t = frappe.db.get_value("KZ Transit", transit, TRANSIT_FIELDS, as_dict=True)
	if not t:
		frappe.throw(_("KZ Transit topilmadi"))
	return {**_truck(t, full=True), "map": xarita.map_tiles()}


def _truck(t, full=False):
	info = frappe.db.get_value("Order", t.order, ["kliyent", "yetkazish_nuqtasi", "yetkazish_manzili"], as_dict=True) or frappe._dict()
	dest = xarita.point_of(info.yetkazish_nuqtasi)
	since = t.yolga_chiqqan_vaqt or t.sana
	until = f"{t.fakt_yetib_borgan} 23:59:59" if t.fakt_yetib_borgan else None
	points = xarita._positions(t.order, t.kz_truck, since, until) if since else []
	path = xarita.downsample([(p["lat"], p["lng"]) for p in points])
	last = points[-1] if points else None
	result = {
		"transit": t.name,
		"order": t.order,
		"client": info.kliyent,
		"kz_truck": t.kz_truck,
		"departed": str(t.yolga_chiqqan_vaqt) if t.yolga_chiqqan_vaqt else None,
		"delivered": str(t.fakt_yetib_borgan) if t.fakt_yetib_borgan else None,
		"path": [[lat, lng] for lat, lng in path],
		"live": {**last, "fresh": traccar_client.is_fresh({"fixTime": last["time"]})} if last else None,
		"destination": {"lat": dest[0], "lng": dest[1], "text": info.yetkazish_manzili or ""} if dest else None,
		**(xarita.progress(path, dest) if path else {"km_done": None, "km_left": None, "percent": None}),
	}
	if full:
		result["points"] = [[p["lat"], p["lng"], p["time"], p.get("speed") or 0] for p in xarita.downsample(points, ROUTE_POINTS)]
	return result
