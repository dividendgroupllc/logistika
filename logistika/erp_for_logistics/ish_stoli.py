# Copyright (c) 2026, sardorbek qamchibekov and contributors
# For license information, please see license.txt

# "Mening ishim" (/app/ish-stoli, 2026-11-24, dizayn: rollar dashboardlari artifact): har bir
# foydalanuvchi faqat o'z roli bo'limini ko'radi — ko'rsatkichlar, navbat ro'yxati, tezkor
# tugmalar. Sahifa bo'limlarni bitta umumiy shablon bilan chizadi:
#   {key, title, subtitle, kpis: [{key, label, value, tone, route}],
#    lists: [{title, columns, rows: [{cells, route, tone}], empty}], actions: [{label, route}]}

import frappe
from frappe import _
from frappe.utils import add_days, date_diff, flt, fmt_money, getdate, today

from logistika.erp_for_logistics import hujjat_belgisi, ld_order

ROLE_KEYS = (
	("xil", "Xitoy Ichki Logistikasi"),
	("om", "Omborchi"),
	("ilb", "Ichki logistika bo'limi"),
	("tlb", "Tashqi logistika bo'limi"),
	("br", "Broker"),
	("tb", "Tashqi broker"),
	("bx", "Buxgalter yordamchisi"),
	("zo", "Zakaz oluvchi"),
)


def kpi(key, label, value, tone="", route=None, target=None):
	"""target — shu bo'limdagi ro'yxat kaliti: ko'rsatkich bosilsa o'sha ro'yxatga o'tiladi (2026-12-08)."""
	return {"key": key, "label": label, "value": value, "tone": tone, "route": route, "target": target}


def table(title, columns, rows, empty=None, tel=None, key=None, hint=None, filters=None, half=False):
	"""tel — telefon raqami turgan ustunlar indekslari (sahifada bosib qo'ng'iroq qilinadi);
	key — ro'yxat kaliti (ko'rsatkich undan topadi), hint — sarlavha ostida "nima qilish kerak";
	filters — ustun indekslari: sahifada shu ustun qiymatlari bo'yicha tanlov + qidiruv (2026-12-12);
	half — keng ekranda yonma-yon (keyingi half ro'yxat bilan). Katak — matn yoki {"t", "route"} havola."""
	return {
		"title": title, "columns": columns, "rows": rows, "empty": empty or _("Navbat bo'sh"), "tel": list(tel or []), "key": key, "hint": hint,
		"filters": list(filters or []), "half": half,
	}


def row(cells, route, tone=""):
	return {"cells": [c if c is not None else "" for c in cells], "route": route, "tone": tone}


ROW_TONE_RANK = {"red": 3, "amber": 2, "blue": 1}


def _merge_cells(rows, i):
	cells = [r["cells"][i] for r in rows]
	if all(c == cells[0] for c in cells):
		return cells[0]
	if all(isinstance(c, list) and c and all(isinstance(x, dict) and x.get("action") for x in c) for c in cells):
		# Tugmalar (GPS, joylashuv) — furadagi hamma transit uchun bitta.
		return [
			{**a, "args": {"kz_transit_names": [x["args"]["kz_transit_name"] for c in cells for x in c if x["action"] == a["action"]]}}
			for a in cells[0]
		]
	out = []
	for r, c in zip(rows, cells):
		for x in c if isinstance(c, list) else [c]:
			item = x if isinstance(x, dict) else {"t": str(x or ""), "route": r["route"]}
			if item.get("t") and item not in out:
				out.append(item)
	return out


def group_by_truck(rows, truck_i=0):
	"""2026-12-16 (guruh, Letra_jayna): bitta KZ furada bir nechta mijoz — hujjatlar har Order'ga alohida,
	ro'yxatda esa bitta qator: farq qiladigan kataklar — har Order'ning havolasi bilan."""
	groups = {}
	for r in rows:
		key = r["cells"][truck_i] if isinstance(r["cells"][truck_i], str) and r["cells"][truck_i] else id(r)
		groups.setdefault(key, []).append(r)
	out = []
	for same in groups.values():
		if len(same) == 1:
			out.append(same[0])
			continue
		out.append({
			"cells": [_merge_cells(same, i) for i in range(len(same[0]["cells"]))],
			"route": None,
			"tone": max((r["tone"] for r in same), key=lambda t: ROW_TONE_RANK.get(t, 0)),
		})
	return out


def section(key, title, subtitle, kpis, lists=(), actions=()):
	return {"key": key, "title": title, "subtitle": subtitle, "kpis": kpis, "lists": list(lists), "actions": list(actions)}


def _new(doctype):
	return {"label": _("+ {0}").format(_(doctype)), "route": ["Form", doctype, "new"]}


def _d(value):
	return str(value) if value else ""


def _days(since):
	return max(date_diff(today(), since), 0) if since else 0


def _wait_tone(days):
	"""Kutish muddati: 3 kundan — sariq, 7 kundan — qizil."""
	return "red" if days >= 7 else "amber" if days >= 3 else ""


def _wait(since):
	days = _days(since)
	return _("{0} kun").format(days), _wait_tone(days)


# ---------------------------------------------------------------- furalar ---------------


def _open_trucks():
	"""Hali omborga kelmagan Xitoy furalari (submit qilingan Order'larda)."""
	return frappe.db.sql(
		"""select f.xitoy_mashina_nomeri as plate, f.parent as od, od.`order`, od.kliyent, f.kelish_sanasi,
			f.taxminiy_tonna, f.fakt_tonna, f.omborga_korinsin, od.ombor, od.valyuta, f.xitoy_fura_summasi,
			f.sugurta, f.zavoddan_chiqish_sanasi, f.fakt_chiqish_sanasi, f.xitoy_fura_telefon
		from `tabOrder Detail Fura` f
		inner join `tabOrder Detail` od on od.name = f.parent
		inner join `tabOrder` o on o.name = od.`order` and o.docstatus = 1 and ifnull(o.zavod_yetkazadi, 0) = 0
			and ifnull(o.sborniy_zakaz, 0) = 0
		where f.parenttype = 'Order Detail' and f.fura_holati in ('Reja', 'Yo''lda') and ifnull(f.xitoy_mashina_nomeri, '') != ''
		order by f.kelish_sanasi""",
		as_dict=True,
	)


def _money(amount, currency):
	return fmt_money(amount, currency=currency or "CNY") if flt(amount) else ""


def _last_tracking(order_details):
	"""{(order_detail, fura): "joy · sana vaqt"} — har fura bo'yicha oxirgi kunlik kuzatuv (slijeniya)."""
	result = {}
	if not order_details:
		return result
	rows = frappe.db.sql(
		"""select parent, fura, sana, vaqt, qayerdaligi from `tabInternal Logistics Tracking`
		where parenttype = 'Order Detail' and parent in %(ods)s and ifnull(fura, '') != ''
		order by sana desc, vaqt desc, idx desc""",
		{"ods": tuple(set(order_details))},
		as_dict=True,
	)
	for r in rows:
		key = (r.parent, r.fura)
		if key not in result:
			when = " ".join(p for p in (_d(r.sana), str(r.vaqt or "")[:5]) if p)
			result[key] = " · ".join(p for p in ((r.qayerdaligi or "").strip(), when) if p)
	return result


def _late(r):
	return max(0, date_diff(today(), r.kelish_sanasi)) if r.kelish_sanasi else 0


# ---------------------------------------------------------------- rollar ----------------


TONE_RANK = {"red": 0, "amber": 1, "blue": 2, "green": 3}


def _truck_action(t):
	"""(rang, nima qilish kerak) — 2026-12-05: kechikkan — qizil, pekin list / kelish sanasi yo'q —
	sariq (qo'shish kerak), 2 kun ichida keladi — ko'k (kuzatish), hammasi joyida — yashil."""
	missing = []
	if not flt(t.fakt_tonna):
		missing.append(_("pekin list qo'shing"))
	if not t.kelish_sanasi:
		missing.append(_("kelish sanasini kiriting"))
	if _late(t):
		return "red", "; ".join([_("Kechikmoqda — haydovchidan so'rang"), *missing])
	if missing:
		return "amber", "; ".join(missing).capitalize()
	if 0 <= date_diff(t.kelish_sanasi, today()) <= 2:
		return "blue", _("Kuzating — {0} kunda keladi").format(date_diff(t.kelish_sanasi, today()))
	return "green", _("Joyida")


def _xil():
	from logistika.erp_for_logistics import pul

	trucks = _open_trucks()
	money = pul.korinadimi("Order Detail")  # fura summasi, sug'urta — Order Detail pul darajasi bilan
	late = [t for t in trucks if _late(t)]
	no_pekin = [t for t in trucks if not flt(t.fakt_tonna)]
	no_date = [t for t in trucks if not t.kelish_sanasi]
	soon = [t for t in trucks if t.kelish_sanasi and 0 <= date_diff(t.kelish_sanasi, today()) <= 2]
	rows = []
	tracking = _last_tracking([t.od for t in trucks])
	for t in trucks:
		tone, action = _truck_action(t)
		cells = [
			t.plate,
			t.kliyent,
			*([_money(t.xitoy_fura_summasi, t.valyuta), _money(t.sugurta, t.valyuta)] if money else []),
			_d(t.fakt_chiqish_sanasi) or (_("{0} (reja)").format(t.zavoddan_chiqish_sanasi) if t.zavoddan_chiqish_sanasi else ""),
			_d(t.kelish_sanasi),
			_("+{0} kun").format(_late(t)) if _late(t) else "",
			_("bor") if flt(t.fakt_tonna) else _("yo'q"),
			action,
			tracking.get((t.od, t.plate), ""),
		]
		rows.append(row(cells, ["Form", "Order Detail", t.od], tone))
	rows.sort(key=lambda r: TONE_RANK[r["tone"]])
	return section(
		"xil", _("Xitoy ichki logistikasi"), _("Qaysi fura chiqdi, qaysi kechikyapti?"),
		[
			kpi("on_road", _("Yo'ldagi furalar"), len(trucks)),
			kpi("late", _("Kechikayotgan"), len(late), "red" if late else ""),
			kpi("soon", _("2 kun ichida keladi"), len(soon), "blue" if soon else ""),
			kpi("no_pekin", _("Pekin listsiz"), len(no_pekin), "amber" if no_pekin else ""),
			kpi("no_date", _("Kelish sanasi yo'q"), len(no_date), "amber" if no_date else ""),
		],
		[
			table(
				_("Yo'ldagi furalar"),
				[_("Fura"), _("Mijoz"), *([_("Fura summasi"), _("Sug'urta")] if money else []), _("Zavoddan chiqqan"), _("Kelish sanasi"), _("Kechikish"), _("Pekin list"), _("Nima qilish kerak"), _("Oxirgi slijeniya")],
				rows,
			)
		],
		[_new("Order"), _new("Order Detail")],
	)


def my_ombors(user=None):
	"""Omborchiga biriktirilgan omborlar (Ombor → Omborchilar, 2026-12-04); bo'sh — hammasi."""
	return frappe.get_all("Ombor Omborchi", filters={"parenttype": "Ombor", "user": user or frappe.session.user}, pluck="parent")


def _arrival_tone(date):
	"""O'tib ketgan — qizil, bugun-ertaga — ko'k."""
	if not date:
		return ""
	days = date_diff(date, today())
	return "red" if days < 0 else ("blue" if days <= 1 else "")


def _kz_expected(ombors):
	"""Ortishga keladigan KZ furalar (2026-12-06): faol Truck Dispatch, shu Order + KZ fura bo'yicha
	hali submit qilingan ortish (KZ Truck Loading) yo'q. Omborchiga biriktirilgan ombor bo'lsa —
	Order yuki shu omborda."""
	return frappe.db.sql(
		f"""select td.mashina_raqami as plate, td.`order`, o.kliyent, td.omborga_kirish_sanasi as sana,
			coalesce(s.supplier_name, td.haydovchi_ismi) as haydovchi, td.haydovchi_telefon as telefon
		from `tabTruck Dispatch` td
		inner join `tabOrder` o on o.name = td.`order` and o.docstatus = 1
		left join `tabSupplier` s on s.name = td.haydovchi_ismi
		where ifnull(td.mashina_raqami, '') != ''
			and not exists (select 1 from `tabKZ Truck Loading` l
				left join `tabKZ Load Item` li on li.parent = l.name and li.parenttype = 'KZ Truck Loading'
				left join `tabOrder Detail` lod on lod.name = li.`order`
				where l.docstatus = 1 and l.kz_truck = td.mashina_raqami and (l.`order` = td.`order` or lod.`order` = td.`order`))
			{"and exists (select 1 from `tabOrder Detail` od where od.`order` = td.`order` and od.ombor in %(ombors)s)" if ombors else ""}
		order by td.omborga_kirish_sanasi is null, td.omborga_kirish_sanasi, td.creation""",
		{"ombors": tuple(ombors)},
		as_dict=True,
	)


def _om():
	ombors = my_ombors()
	# 2026-12-06: omborga keladigan hamma Xitoy furalari (sana bo'yicha; sanasizlar oxirida).
	expected = sorted(
		(t for t in _open_trucks() if t.omborga_korinsin and (not ombors or t.ombor in ombors)),
		key=lambda t: (t.kelish_sanasi is None, getdate(t.kelish_sanasi) if t.kelish_sanasi else None),
	)
	trucks = [t for t in expected if t.kelish_sanasi and getdate(t.kelish_sanasi) <= getdate(add_days(today(), 1))]
	kz = _kz_expected(ombors)
	stock = frappe.db.sql(
		f"""select od.`order`, od.kliyent, sum(if(h.harakat_turi = 'Kirim', h.tonna, -h.tonna)) as tonna
		from `tabOmbor Harakati` h inner join `tabOrder Detail` od on od.name = h.`order`
		{"where h.ombor in %(ombors)s" if ombors else ""}
		group by od.`order`, od.kliyent having tonna > 0.0005 order by od.`order`""",
		{"ombors": tuple(ombors)},
		as_dict=True,
	)
	scope = {"ombor": ["in", ombors]} if ombors else {}
	drafts = frappe.db.count("Warehouse Intake", {"docstatus": 0, **scope}) + frappe.db.count("KZ Truck Loading", {"docstatus": 0, **scope})
	return section(
		"om", _("Ombor"), _("Bugun nima keladi, nima ortiladi?"),
		[
			kpi("arriving", _("Bugun-ertaga keladi"), len(trucks), "blue" if trucks else ""),
			kpi("kz_expected", _("Ortishga KZ fura kutilmoqda"), len(kz), "blue" if kz else ""),
			kpi("stock", _("Omborda yuki bor Order"), len(stock)),
			kpi("drafts", _("Tugallanmagan hujjat"), drafts, "amber" if drafts else ""),
			*([kpi("ombor", _("Mening omborim"), ", ".join(ombors), "blue")] if ombors else []),
		],
		[
			table(
				_("Omborga keladigan Xitoy furalari"),
				[_("Fura"), _("Mijoz"), _("Kelish sanasi"), _("Tonna"), _("Telefon")],
				[
					row([t.plate, t.kliyent, _d(t.kelish_sanasi), flt(t.fakt_tonna or t.taxminiy_tonna, 2), t.xitoy_fura_telefon], ["Form", "Warehouse Intake", "new"], _arrival_tone(t.kelish_sanasi))
					for t in expected
				],
				tel=[4],
			),
			table(
				_("Ortishga keladigan KZ furalar"),
				[_("KZ fura"), _("Yuk"), _("Kirish sanasi"), _("Haydovchi"), _("Telefon")],
				[
					row(
						[k.plate, f"{k.order} · {k.kliyent}", _d(k.sana), k.haydovchi, k.telefon],
						["new_doc", "KZ Truck Loading", {"order": k.order, "kz_truck": k.plate}],
						_arrival_tone(k.sana),
					)
					for k in kz
				],
				tel=[4],
			),
			table(_("Omborda turgan yuklar"), [_("Order"), _("Mijoz"), _("Tonna")],
				[row([s.order, s.kliyent, flt(s.tonna, 2)], ["Form", "KZ Truck Loading", "new"]) for s in stock]),
		],
		[_new("Warehouse Intake"), _new("KZ Truck Loading")],
	)


XEH, PAKET, QATOR = "Xitoy Eksport Hujjati", "Xitoy Eksport Paketi", "Xitoy Eksport Paketi Qator"
QORALAMA, BROKERDA, QOSHIMCHA, TOLOVCHI, YAKUN = "Qoralama", "Brokerda", "Qo'shimcha hujjat kerak", "To'lovchi tanlanmoqda", "Yakunlandi"


def _packages(status, tone=""):
	"""Eksport paketlari (Order + KZ fura, 2026-12-03) — zavod qatorlaridan biri `status`da bo'lsa
	bitta qator: [paket, Order, KZ fura, "n / m zavod", kutmoqda]; paketsiz eski XEH — alohida qator."""
	xehs = frappe.get_all(XEH, filters={"status": status}, fields=["name", "order", "modified"], order_by="modified asc")
	if not xehs:
		return []
	modified = {x.name: x.modified for x in xehs}
	links = frappe.get_all(QATOR, filters={"parenttype": PAKET, "xitoy_eksport_hujjati": ["in", list(modified)]}, fields=["parent", "xitoy_eksport_hujjati"])
	by_package = {}
	for link in links:
		by_package.setdefault(link.parent, []).append(link.xitoy_eksport_hujjati)
	out = []
	if by_package:
		totals = dict(frappe.db.sql(f"select parent, count(*) from `tab{QATOR}` where parenttype = %s and parent in %s group by parent", (PAKET, tuple(by_package))))
		for p in frappe.get_all(PAKET, filters={"name": ["in", list(by_package)]}, fields=["name", "order", "kz_truck"]):
			names = by_package[p.name]
			waiting, wait_tone = _wait(min(modified[n] for n in names))
			out.append(row([p.name, p.order, p.kz_truck, _("{0} / {1} zavod").format(len(names), totals.get(p.name, len(names))), waiting], ["Form", PAKET, p.name], tone or wait_tone))
	in_package = {n for names in by_package.values() for n in names}
	for x in xehs:
		if x.name not in in_package:
			waiting, wait_tone = _wait(x.modified)
			out.append(row([x.name, x.order, "", _("1 zavod"), waiting], ["Form", XEH, x.name], tone or wait_tone))
	return out


PAKET_COLUMNS = (_("Paket"), _("Order"), _("KZ fura"), _("Zavodlar"), _("Kutmoqda"))
MESSAGE_COLUMNS = (_("Paket"), _("Zavod"), _("Order"), _("Oxirgi xabar"), _("Yangi"), _("Kutmoqda"))


def _message_rows(side):
	"""Qarshi tomondan kelgan o'qilmagan yozishma (2026-12-08) — har zavod (XEH) bitta qator, paket ochiladi."""
	from logistika.erp_for_logistics import xeh_xabar

	new = xeh_xabar.unread(side)
	if not new:
		return []
	info = {x.name: x for x in frappe.get_all(XEH, filters={"name": ["in", list(new)]}, fields=["name", "order", "xitoy_postavshik"])}
	out = []
	for name, m in sorted(new.items(), key=lambda kv: kv[1]["since"]):
		if name not in info:
			continue
		paket = xeh_xabar.paket_of(name)
		waiting, tone = _wait(m["since"])
		out.append(row([paket or name, info[name].xitoy_postavshik, info[name].order, m["oxirgi"], m["soni"], waiting], ["Form", PAKET, paket] if paket else ["Form", XEH, name], tone or "blue"))
	return out


def _returned_rows():
	"""Broker qo'shimcha hujjat so'ragan eksport hujjatlari — zavod va oxirgi sabab bilan."""
	out = []
	for x in frappe.get_all(XEH, filters={"status": QOSHIMCHA}, fields=["name", "order", "xitoy_postavshik", "modified"], order_by="modified asc"):
		last = frappe.get_all("Xitoy Eksport Qaytarish", filters={"parent": x.name, "parenttype": XEH}, fields=["sabab", "izoh"], order_by="idx desc", limit=1)
		reason = " — ".join(v for v in (last[0].sabab, last[0].izoh) if v) if last else ""
		waiting, _tone = _wait(x.modified)
		out.append(row([x.name, x.order, x.xitoy_postavshik, reason, waiting], ["Form", XEH, x.name], "red"))
	return out


def _pekin_rows():
	"""Pekin list yuklanmagan Xitoy furalar (2026-12-08: pekin listni ichki logistika yuklaydi) — KZ'ga
	ortilmagan va bekor qilinmagan fura qatorlari, shu Order Detail + raqamda Ichki Deklaratsiya yo'q."""
	rows = frappe.db.sql(
		"""select f.parent, od.kliyent, f.xitoy_mashina_nomeri, f.fura_holati, f.kelish_sanasi
		from `tabOrder Detail Fura` f inner join `tabOrder Detail` od on od.name = f.parent
		where f.parenttype = 'Order Detail' and ifnull(f.xitoy_mashina_nomeri, '') != ''
			and ifnull(f.fura_holati, '') not in ('KZ''ga ortildi', 'Bekor')
			and not exists (select 1 from `tabIchki Deklaratsiya` d where d.order_detail = f.parent and d.xitoy_mashina_nomeri = f.xitoy_mashina_nomeri)
			and not exists (select 1 from `tabOrder` o where o.name = od.`order` and (o.zavod_yetkazadi = 1 or o.sborniy_zakaz = 1))
		order by f.kelish_sanasi is null, f.kelish_sanasi asc, f.creation asc limit 100""",
		as_dict=True,
	)
	return [
		row([r.parent, r.kliyent, r.xitoy_mashina_nomeri, _(r.fura_holati) if r.fura_holati else "", _d(r.kelish_sanasi)], ["Form", "Order Detail", r.parent], "amber" if r.fura_holati == "Omborda" else "")
		for r in rows
	]


def _ilb():
	"""Ichki logistika — Xitoy eksport hujjati (2026-12-08): har harakat alohida ro'yxat; pekin list
	(endi shu bo'lim yuklaydi) va KZ ortish rejasi."""
	from logistika.erp_for_logistics import ish_stoli_ilb

	send, returned, payer = _packages(QORALAMA), _packages(QOSHIMCHA, "red"), _packages(TOLOVCHI)
	at_broker = frappe.db.count(XEH, {"status": BROKERDA})
	pekin, plan = _pekin_rows(), _no_plan_rows()
	messages = _message_rows("Ichki logistika")
	# 2026-12-12: birinchi — ombordagi va yo'ldagi yuklar (reja tuzish uchun), keyin eksport hujjatlari va LD.
	cargo = ish_stoli_ilb.cargo_panel()
	jami = cargo["jami"]

	def tonnage(place):
		return _("{0} t · {1} m³").format(flt(jami[place]["tonna"], 1), flt(jami[place]["kub"], 1))

	return section(
		"ilb", _("Xitoy eksport hujjati"), _("Qaysi hujjat menda turibdi?"),
		[
			kpi("ombor", _("Omborda (fura) — {0}").format(tonnage("ombor")), jami["ombor"]["soni"], "amber" if jami["ombor"]["soni"] else "", target="cargo"),
			kpi("yolda", _("Yo'lda (fura) — {0}").format(tonnage("yolda")), jami["yolda"]["soni"], "blue" if jami["yolda"]["soni"] else "", target="cargo"),
			kpi("messages", _("Brokerdan yangi xabar"), len(messages), "blue" if messages else "", target="messages"),
			kpi("send", _("Brokerga yuborish kerak"), len(send), "blue" if send else "", target="send"),
			kpi("returned", _("Broker qaytardi"), len(returned), "red" if returned else "", target="returned"),
			kpi("payment", _("To'lovchi tanlanmoqda"), len(payer), "amber" if payer else "", target="payer"),
			kpi("pekin", _("Pekin list kerak"), len(pekin), "blue" if pekin else "", target="pekin"),
			kpi("plan", _("Ortish rejasi kerak"), len(plan), "", target="plan"),
			kpi("broker", _("Brokerda (kutilmoqda)"), at_broker),
		],
		[
			cargo,
			ish_stoli_ilb.xeh_table(),
			ish_stoli_ilb.ld_table(),
			table(_("Brokerdan yangi xabarlar"), MESSAGE_COLUMNS, messages, _("Yangi xabar yo'q"), key="messages",
				hint=_("Paketni oching va zavod qatoridagi 💬 tugmasini bosing — javob yozing yoki fayl biriktiring.")),
			table(_("Broker qo'shimcha hujjat so'radi"), PAKET_COLUMNS, returned, _("Qaytarilgan hujjat yo'q"), key="returned",
				hint=_("Paketni oching, so'ralgan hujjatni yuklang va \"Brokerga qayta yuborish\"ni bosing.")),
			table(_("Brokerga yuborish kerak"), PAKET_COLUMNS, send, _("Hammasi brokerga yuborilgan"), key="send",
				hint=_("Paketni oching: eksport litsenziyasini yuklang va brokerga yuboring.")),
			table(_("To'lovchini tanlang"), PAKET_COLUMNS, payer, _("Tanlanadigan to'lovchi yo'q"), key="payer",
				hint=_("Broker hujjatni tayyorladi. \"Kim to'laydi?\" — Zavod yoki Mijoz: broker xizmati o'shanga sotiladi va hujjat ochiladi.")),
			table(_("Pekin list yuklanmagan Xitoy furalar"), [_("Order Detail"), _("Kliyent"), _("Xitoy fura"), _("Holat"), _("Kelish sanasi")], pekin,
				_("Hamma furaning pekin listi bor"), key="pekin", hint=_("Order Detail'ni oching → \"📦 Pekin list yuklash\". Omborga kelgan fura — sariq.")),
			table(_("KZ furalar — ortish rejasi kerak"), [_("Truck Dispatch"), _("Order"), _("KZ fura"), _("To'lishi")], plan, _("Hamma KZ furaning rejasi bor"), key="plan",
				hint=_("KZ Ortish Rejasi tuzing — 3D yuklash sxemasi omborchiga boradi.")),
		],
		[_new("KZ Ortish Rejasi"), {"label": _("Eksport paketlari"), "route": ["List", PAKET]}],
	)


def _no_plan_rows():
	"""Truck Dispatch'da qo'yilgan, hali ortilmagan va ortish rejasi (2026-11-30) yo'q KZ furalar."""
	rows = frappe.db.sql(
		"""select td.name, td.`order`, td.mashina_raqami, td.toldirish_foiz from `tabTruck Dispatch` td
		where ifnull(td.mashina_raqami, '') != ''
			and not exists (select 1 from `tabKZ Ortish Rejasi` r
				left join `tabKZ Ortish Rejasi Item` ri on ri.parent = r.name left join `tabOrder Detail` rod on rod.name = ri.`order`
				where r.kz_truck = td.mashina_raqami and r.docstatus < 2 and (r.`order` = td.`order` or rod.`order` = td.`order`))
			and not exists (select 1 from `tabKZ Truck Loading` l
				left join `tabKZ Load Item` li on li.parent = l.name left join `tabOrder Detail` lod on lod.name = li.`order`
				where l.kz_truck = td.mashina_raqami and l.docstatus = 1 and (l.`order` = td.`order` or lod.`order` = td.`order`))
		order by td.creation asc limit 50""",
		as_dict=True,
	)
	return [row([d.name, d.order, d.mashina_raqami, f"{flt(d.toldirish_foiz, 1)}%" if d.toldirish_foiz else ""], ["Form", "Truck Dispatch", d.name]) for d in rows]


def _blocked_transits():
	"""LD yakunlanmagan (yoki yo'q) KZ furalar — jo'nashga tayyor yoki yo'lga chiqqan (2026-12-06: LD
	tugamasa ham jo'naydi, lekin tranzit hujjatini tugatish kerak)."""
	out = []
	for t in frappe.get_all("KZ Transit", filters={"holati": ["in", ["Jo'nashga tayyor", "Yo'lda"]]}, fields=["name", "order", "kz_truck"], order_by="creation asc"):
		ld = ld_order.find(t.order, t.kz_truck, ["name", "status"])  # LD `orderlar`ida bo'lsa ham (2026-12-12)
		if ld and ld.status == "Yakunlandi":
			continue
		route = ["Form", "Logistic Documentation", ld.name] if ld else ["Form", "KZ Transit", t.name]
		out.append(row([t.kz_truck, t.order, ld.name if ld else _("LD yo'q"), _(ld.status) if ld else ""], route, "red"))
	return out


def _no_transit_rows():
	"""KZ furaga ortilgan (KZ Truck Loading submit), lekin KZ Transit ochilmagan — Order + KZ fura."""
	rows = frappe.db.sql(
		"""select l.kz_truck, coalesce(lod.`order`, l.`order`) as `order`, min(l.sana) as sana
		from `tabKZ Truck Loading` l
			left join `tabKZ Load Item` li on li.parent = l.name left join `tabOrder Detail` lod on lod.name = li.`order`
		where l.docstatus = 1 and ifnull(l.kz_truck, '') != ''
		group by l.kz_truck, coalesce(lod.`order`, l.`order`)
		order by min(l.sana) asc""",
		as_dict=True,
	)
	transits = {(t.order, t.kz_truck) for t in frappe.get_all("KZ Transit", fields=["order", "kz_truck"])}
	out = []
	for r in rows:
		if not r.order or (r.order, r.kz_truck) in transits:
			continue
		waiting, tone = _wait(r.sana)
		out.append(row([r.kz_truck, r.order, _d(r.sana), waiting], ["new_doc", "KZ Transit", {"order": r.order, "kz_truck": r.kz_truck}], tone))
	return out


def _last_points(transits):
	"""{KZ Transit: "joy · sana vaqt"} — oxirgi slijeniya (joylashuvi yozilgan qator)."""
	out = {}
	if not transits:
		return out
	for p in frappe.db.sql(
		"""select parent, sana, vaqt, joylashuv from `tabKZ Route Point`
		where parenttype = 'KZ Transit' and parent in %(t)s and ifnull(joylashuv, '') != ''
		order by sana desc, vaqt desc, idx desc""",
		{"t": tuple(transits)},
		as_dict=True,
	):
		if p.parent not in out:
			when = " ".join(v for v in (_d(p.sana), str(p.vaqt or "")[:5]) if v)
			out[p.parent] = " · ".join(v for v in (p.joylashuv.strip(), when) if v)
	return out


def _road_rows():
	"""Yo'ldagi KZ furalar (2026-12-12): oxirgi slijeniya, qayerga va qachon; shu yerdan GPS yangilash yoki
	joylashuvni qo'lda yozish (sahifa — "action" kataklari)."""
	transits = frappe.get_all(
		"KZ Transit", filters={"holati": ["in", ["Jo'nashga tayyor", "Yo'lda"]]}, fields=["name", "order", "kz_truck", "holati", "gps_offline", "yolga_chiqqan_vaqt"], order_by="yolga_chiqqan_vaqt asc"
	)
	points = _last_points([t.name for t in transits])
	dest = {
		o.name: o
		for o in frappe.get_all("Order", filters={"name": ["in", list({t.order for t in transits}) or [""]]}, fields=["name", "yetkazish_manzili", "yetkazish_sanasi"])
	}
	out = []
	for t in transits:
		days = _("{0} kun").format(_days(t.yolga_chiqqan_vaqt)) if t.yolga_chiqqan_vaqt else ""
		o = dest.get(t.order) or frappe._dict()
		args = {"kz_transit_name": t.name}
		actions = [{"t": "📍 " + _("GPS"), "action": "gps", "args": args}, {"t": "✍ " + _("Joylashuv"), "action": "joy", "args": args}]
		out.append(
			row(
				[t.kz_truck, t.order, _(t.holati), days, points.get(t.name) or "—", o.yetkazish_manzili, _d(o.yetkazish_sanasi), _("offline") if t.gps_offline else _("bor"), actions],
				["Form", "KZ Transit", t.name],
				"amber" if t.gps_offline else "",
			)
		)
	return out


def _need_truck_rows():
	"""Ortish rejasi tuzilgan, lekin KZ fura (Truck Dispatch) biriktirilmagan (2026-12-12) — qator bosilsa
	Truck Dispatch shu reja bilan ochiladi (Order va Xitoy furalar rejadan olinadi)."""
	out = []
	for p in frappe.get_all(
		"KZ Ortish Rejasi",
		filters={"docstatus": ["<", 2], "holat": ["!=", "Ortildi"], "truck_dispatch": ["is", "not set"]},
		fields=["name", "orderlar", "jami_tonna", "jami_kub", "yetkazish_manzili", "yetkazish_sanasi", "holat", "creation"],
		order_by="creation asc",
	):
		waiting, tone = _wait(p.creation)
		out.append(
			row(
				[p.name, (p.orderlar or "").replace("\n", ", "), _("{0} t · {1} m³").format(flt(p.jami_tonna, 2), flt(p.jami_kub, 2)), p.yetkazish_manzili, _d(p.yetkazish_sanasi), _(p.holat) if p.holat else "", waiting],
				["new_doc", "Truck Dispatch", {"ortish_rejasi": p.name}],
				tone,
			)
		)
	return out


def _tlb():
	"""Tashqi logistika (2026-12-08; 2026-12-12: ombordagi yuklar, rejaga fura biriktirish, LD filtrlari,
	yo'ldagi furalar slijeniyasi). LD qadamlari (ED/CMR, peregruz) — "mening qadamim" bo'limida."""
	from logistika.erp_for_logistics import ish_stoli_ilb

	cargo = ish_stoli_ilb.cargo_panel()
	jami = cargo["jami"]
	need_truck = _need_truck_rows()
	# 2026-12-16: bitta KZ fura — bitta qator (bir nechta mijoz bo'lsa ham).
	no_transit, blocked, road = group_by_truck(_no_transit_rows()), group_by_truck(_blocked_transits()), group_by_truck(_road_rows())
	ld_list = ish_stoli_ilb.ld_table()
	ld_list["rows"] = group_by_truck(ld_list["rows"], 2)
	ld = {s: frappe.db.count("Logistic Documentation", {"status": s}) for s in (LD_BROKERDA, "Hujjat yetishmaydi")}
	offline = sum(1 for r in road if r["tone"] == "amber")
	return section(
		"tlb", _("Tashqi logistika"), _("KZ furalar va tranzit hujjatlari"),
		[
			kpi("ombor", _("Omborda (fura) — {0}").format(_("{0} t · {1} m³").format(flt(jami["ombor"]["tonna"], 1), flt(jami["ombor"]["kub"], 1))),
				jami["ombor"]["soni"], "amber" if jami["ombor"]["soni"] else "", target="cargo"),
			kpi("need_truck", _("Rejaga KZ fura kerak"), len(need_truck), "blue" if need_truck else "", target="need_truck"),
			kpi("no_transit", _("KZ Transit ochish kerak"), len(no_transit), "blue" if no_transit else "", target="no_transit"),
			kpi("blocked", _("LD yakunlanmagan"), len(blocked), "red" if blocked else "", target="blocked"),
			kpi("road", _("Yo'lda"), len(road), "", target="road"),
			kpi("gps", _("GPS offline"), offline, "amber" if offline else "", target="road"),
			kpi("broker", _("Tashqi brokerda"), ld[LD_BROKERDA], target="ld_all"),
			kpi("missing", _("Tashqi broker qaytardi"), ld["Hujjat yetishmaydi"], "red" if ld["Hujjat yetishmaydi"] else "", target="ld_all"),
		],
		[
			cargo,
			table(_("Rejaga KZ fura biriktirish kerak"), [_("Reja"), _("Order"), _("Yuk"), _("Qayerga"), _("Qachon"), _("Holat"), _("Kutmoqda")], need_truck,
				_("Hamma rejaga fura biriktirilgan"), key="need_truck",
				hint=_("Ortish rejasi tayyor, mashina yo'q — qatorni bosing: Truck Dispatch shu reja bilan ochiladi, KZ fura va haydovchini yozing.")),
			table(_("KZ Transit ochish kerak"), [_("KZ fura"), _("Order"), _("Ortilgan"), _("Kutmoqda")], no_transit, _("Hamma ortilgan furaning KZ Transit'i bor"), key="no_transit",
				hint=_("Fura KZ'ga ortildi — qatorni bosing: KZ Transit shu Order va fura bilan ochiladi.")),
			table(_("Yo'ldagi KZ furalar"), [_("KZ fura"), _("Order"), _("Holat"), _("Yo'lda"), _("Oxirgi slijeniya"), _("Qayerga"), _("Qachon"), _("GPS"), _("Slijeniya")],
				road, _("Yo'lda fura yo'q"), key="road", filters=[2, 7],
				hint=_("📍 GPS — joylashuvni GPS'dan yangilash; ✍ Joylashuv — haydovchidan bilib qo'lda yozish (mijozga yuborsa bo'ladi). GPS offline — sariq.")),
			table(_("LD yakunlanmagan KZ furalar"), [_("KZ fura"), _("Order"), _("LD"), _("Holat")], blocked, _("Hammasi yakunlangan"), key="blocked", filters=[3], half=True,
				hint=_("Fura jo'nagan yoki jo'nashga tayyor, tranzit hujjati (LD) tugamagan — LD'ni oching va qadamni bajaring.")),
			ld_list,
		],
		[_new("Truck Dispatch"), _new("KZ Transit")],
	)


def _br():
	"""Broker — Xitoy eksport hujjati (2026-12-08): navbat paket (Order + KZ fura) bo'yicha; qo'shimcha
	hujjat so'ralganlar — ichki logistikada (sabab bilan)."""
	queue, returned = _packages(BROKERDA), _returned_rows()
	messages = _message_rows("Broker")
	done = frappe.db.count(XEH, {"status": ["in", [TOLOVCHI, YAKUN]], "modified": [">=", add_days(today(), -30)]})
	return section(
		"br", _("Broker"), _("Nimani rasmiylashtirishim kerak?"),
		[
			kpi("queue", _("Rasmiylashtirish kerak"), len(queue), "blue" if queue else "", target="queue"),
			kpi("messages", _("Ichki logistikadan yangi xabar"), len(messages), "blue" if messages else "", target="messages"),
			kpi("returned", _("Qo'shimcha hujjat kutilmoqda"), len(returned), "", target="returned"),
			kpi("done", _("30 kunda topshirilgan"), done),
		],
		[
			table(_("Ichki logistikadan yangi xabarlar"), MESSAGE_COLUMNS, messages, _("Yangi xabar yo'q"), key="messages",
				hint=_("Paketni oching va zavod qatoridagi 💬 tugmasini bosing — javob yozing yoki fayl biriktiring.")),
			table(_("Rasmiylashtirish kerak (eng eskisi tepada)"), PAKET_COLUMNS, queue, _("Navbat bo'sh — hammasi topshirilgan"), key="queue",
				hint=_("Paketni oching: har zavod uchun ichki eksport hujjatini yuklang yoki qo'shimcha hujjat so'rang.")),
			table(_("Qo'shimcha hujjat so'ralgan — ichki logistikada"), [_("Hujjat"), _("Zavod"), _("Order"), _("Sabab"), _("Kutmoqda")],
				[row([r["cells"][0], r["cells"][2], r["cells"][1], r["cells"][3], r["cells"][4]], r["route"], "") for r in returned],
				_("So'ralgan hujjat yo'q"), key="returned", hint=_("Ichki logistika hujjatni yuklab qayta yuboradi — sizdan harakat kerak emas.")),
		],
	)


def _tb():
	docs = frappe.get_all(
		"Logistic Documentation", filters={"broker": frappe.session.user, "status": LD_BROKERDA}, fields=["name", "order", "orderlar", "kz_truck", "modified"], order_by="modified asc"
	)
	done = frappe.db.count("Logistic Documentation", {"broker": frappe.session.user, "status": "Yakunlandi"})
	return section(
		"tb", _("Tashqi broker"), _("Nimani rasmiylashtirishim kerak?"),
		[kpi("queue", _("Ko'rib chiqish kerak"), len(docs), "blue" if docs else ""), kpi("done", _("Bajarilgan"), done)],
		[table(_("Menga yuborilgan hujjatlar"), [_("LD"), _("Order"), _("KZ fura"), _("Kutmoqda")],
			[row([d.name, ld_order.label(d), d.kz_truck, _("{0} kun").format(date_diff(today(), d.modified))], ["Form", "Logistic Documentation", d.name]) for d in docs])],
	)


def _warehouse_costs(days=30):
	"""Ombor xarajatlari (2026-11-29): tushirish (Warehouse Intake) va ortish (KZ Truck Loading)
	jadvallaridagi summalar — buxgalter ko'radi."""
	since = add_days(today(), -days)
	result = []
	for doctype, table, who in (("Warehouse Intake", "tushirish_xarajatlari", "p.fura"), ("KZ Truck Loading", "yuklash_xarajatlari", "concat(p.kz_truck, ' · ', p.`order`)")):
		result += frappe.db.sql(
			f"""select %(dt)s as doctype, p.name, p.sana, {who} as nima, p.valyuta, p.tannarx_je, p.docstatus, sum(x.summa) as summa
			from `tab{doctype}` p inner join `tabOmbor Xarajati Item` x on x.parent = p.name and x.parenttype = %(dt)s and x.parentfield = %(field)s
			where p.docstatus < 2 and p.sana >= %(since)s
			group by p.name having summa > 0""",
			{"dt": doctype, "field": table, "since": since},
			as_dict=True,
		)
	return sorted(result, key=lambda r: (str(r.sana), r.name), reverse=True)


def _bx():
	costs = _warehouse_costs()
	rate = frappe.get_all("Currency Exchange", fields=["date", "from_currency", "to_currency", "exchange_rate"], order_by="date desc, creation desc", limit=1)
	age = date_diff(today(), rate[0].date) if rate else None
	draft_si = frappe.db.count("Sales Invoice", {"docstatus": 0})
	return section(
		"bx", _("Buxgalteriya"), _("Nimani tasdiqlashim kerak?"),
		[
			kpi("draft_si", _("Draft Sales Invoice"), draft_si, "", ["List", "Sales Invoice", {"docstatus": 0}]),
			kpi("rate", _("Oxirgi kurs"), f"{rate[0].from_currency}→{rate[0].to_currency} {flt(rate[0].exchange_rate, 4)}" if rate else "—", "amber" if age is None or age > 3 else "", ["List", "Currency Exchange"]),
		],
		[
			table(
				_("Ombor xarajatlari (30 kun)"),
				[_("Hujjat"), _("Sana"), _("Fura"), _("Summa"), _("Journal Entry")],
				[
					row(
						[c.name, _d(c.sana), c.nima, f"{flt(c.summa, 2):g} {c.valyuta or ''}".strip(), c.tannarx_je or (_("qoralama") if c.docstatus == 0 else "—")],
						["Form", c.doctype, c.name],
						"amber" if c.docstatus == 0 else "",
					)
					for c in costs
				],
				_("Xarajat yo'q"),
			),
		],
		[_new("Kassa"), _new("Currency Exchange")],
	)


def _unknown_rows():
	"""Egasiz yuk (2026-12-09) — omborga kelgan, mijozi hali belgilanmagan."""
	return [
		row([d.name, d.ombor, _d(d.sana), flt(d.jami_tonna, 3), _wait(d.creation)[0]], ["Form", "Egasiz Yuk", d.name], "amber")
		for d in frappe.get_all("Egasiz Yuk", filters={"holat": "Egasi aniqlanmagan"}, fields=["name", "ombor", "sana", "jami_tonna", "creation"], order_by="creation asc")
	]


def _zo():
	unknown = _unknown_rows()
	waiting = frappe.get_all("Order", filters={"docstatus": 1, "javob_kutilmoqda": 1}, fields=["name", "kliyent", "modified"], order_by="modified asc")
	orders = frappe.get_all("Order", filters={"docstatus": 1}, fields=["name", "kliyent", "yetkazish_sanasi"], order_by="creation desc", limit=30)
	overdue = [o for o in orders if o.yetkazish_sanasi and getdate(o.yetkazish_sanasi) < getdate(today())]
	return section(
		"zo", _("Zakaz oluvchi"), _("Mijozlarim kutayotgan javoblar"),
		[
			kpi("waiting", _("Javobsiz xabarlar"), len(waiting), "blue" if waiting else ""),
			kpi("orders", _("Faol buyurtmalar"), len(orders)),
			kpi("overdue", _("Yetkazish sanasi o'tgan"), len(overdue), "red" if overdue else ""),
			kpi("unknown", _("Egasiz yuk"), len(unknown), "amber" if unknown else "", target="unknown"),
		],
		[
			table(_("Egasiz yuk — mijozini belgilang"), [_("Hujjat"), _("Ombor"), _("Sana"), _("Tonna"), _("Kutmoqda")], unknown, _("Egasiz yuk yo'q"), key="unknown",
				hint=_("Omborchi egasi noma'lum yukni rasm bilan yozgan. Ochib, qaysi mijozniki (va Order) ekanini belgilang.")),
			table(_("Javob kutayotgan chatlar"), [_("Order"), _("Mijoz")], [row([o.name, o.kliyent], ["Form", "Order", o.name]) for o in waiting]),
			table(_("Buyurtmalar"), [_("Order"), _("Mijoz"), _("Yetkazish")],
				[row([o.name, o.kliyent, _d(o.yetkazish_sanasi)], ["Form", "Order", o.name], "red" if o in overdue else "") for o in orders]),
		],
		[_new("Order"), _new("Customer")],
	)


# ---------------------------------------------------------------- LD qadamlari (2026-12-04) ----

LD = "Logistic Documentation"
# LD holatlari (2026-12-10 nomlari; logistic_documentation.py bilan bir xil)
LD_QORALAMA, LD_INVOICE, LD_TAYYORLASH, LD_BROKERDA = "Peregruz qilinyapti", "Mijozdan invoice va pekin list kutilyapti", "ED va CMR qilinyapti", "Tranzitniy oformleniya qilinyapti"
OPEN = (LD_QORALAMA, LD_INVOICE, LD_TAYYORLASH, "Hujjat yetishmaydi")
DOCS = (LD_TAYYORLASH, "Hujjat yetishmaydi")
ED_STATUSES = (LD_TAYYORLASH, "Hujjat yetishmaydi", "Tranzitniy oformleniya qilinyapti", "Yakunlandi")  # ED eng oxirida
# CO 2026-12-09 dan yuritilmaydi.
STEP_FIELDS = {"peregruz": "ld_peregruz_xodimi", "ed_cmr": "ld_ed_cmr_xodimi", "summa": "ld_tranzit_summa_xodimi"}
STEP_LABELS = {"peregruz": "Peregruz danniy xodimi", "ed_cmr": "ED va CMR xodimi", "summa": "Tranzit summasini yozuvchi"}


def _ld_rows(statuses, **filters):
	"""Ochiq LD'lar va ularning faol (shu furaga ortilgan) zavod qatorlari."""
	from logistika.erp_for_logistics import ld_qatorlar

	out = []
	for d in frappe.get_all(LD, filters={"status": ["in", statuses], **filters}, fields=["name", "order", "orderlar", "kz_truck", "status", "qatorli", "ed", "ed_cmr_tayyor", "ed_tayyor", "peregruz_sent", "peregruz_hujjat"], order_by="creation asc"):
		doc = frappe.get_doc(LD, d.name)
		rows = ld_qatorlar.active_rows(doc) if d.qatorli else []
		out.append((d, rows))
	return out


def _cell(d, label, what):
	return row([d.name, ld_order.label(d), d.kz_truck, label, what], ["Form", LD, d.name], "red" if d.status == "Hujjat yetishmaydi" else "")


def _ld_tasks(step):
	"""Qadam bo'yicha navbat: {ro'yxat nomi: [qatorlar]}."""
	from logistika.erp_for_logistics.ld_qatorlar import _label

	lists = {}
	if step == "peregruz":
		send, invoice = [], []
		for d, rows in _ld_rows(OPEN):
			if not d.qatorli:
				if d.status == LD_QORALAMA:
					send.append(_cell(d, "", _("peregruz yuklanmagan") if not d.peregruz_hujjat else _("jo'natilmagan")))
				elif d.status == LD_INVOICE:
					invoice.append(_cell(d, "", _("invoice yo'q")))
				continue
			for r in rows:
				if not r.peregruz_sent:
					send.append(_cell(d, _label(r), _("peregruz yuklanmagan") if not r.peregruz else _("jo'natilmagan")))
				elif not r.invoice:
					invoice.append(_cell(d, _label(r), _("invoice yo'q")))
		lists[_("Peregruz — yuklash va jo'natish")] = send
		lists[_("Mijoz invoice'i kutilmoqda")] = invoice
	elif step == "ed_cmr":
		# 2026-12-11: "CMR tayyor" — keyin brokerga; ED eng oxirida, "ED tayyor" bosilguncha alohida navbatda.
		todo, ed_todo = [], []
		for d, rows in _ld_rows(DOCS):
			if d.ed_cmr_tayyor:
				continue
			before = len(todo)
			if d.qatorli:
				todo += [_cell(d, _label(r), _("CMR kerak")) for r in rows if r.invoice and not r.cmr]
			if len(todo) == before:
				todo.append(_cell(d, "", _("\"CMR tayyor\" bosilmagan") if d.qatorli else _("CMR")))
		for d, rows in _ld_rows(ED_STATUSES, ed_tayyor=0):
			if d.ed_tayyor or not hujjat_belgisi.bizda(d.order, hujjat_belgisi.ED):
				continue
			before = len(ed_todo)
			if d.qatorli and not d.ed:
				ed_todo += [_cell(d, _label(r), _("ED kerak")) for r in rows if r.invoice and not r.ed]
			elif not d.ed:
				ed_todo.append(_cell(d, "", _("ED kerak")))
			if len(ed_todo) == before and (d.ed or rows):
				ed_todo.append(_cell(d, "", _("\"ED tayyor\" bosilmagan")))
		lists[_("CMR — mening navbatim")] = todo
		lists[_("ED — oxirida (\"ED tayyor\")")] = ed_todo
	elif step == "summa":  # 2026-12-10: broker "Tayyor" bosgan, summa hali yozilmagan
		from logistika.erp_for_logistics.doctype.logistic_documentation import logistic_documentation as m

		todo = []
		for d in frappe.get_all(LD, filters={"status": m.YAKUN, "tr_hujjat_turi": ["is", "set"]}, fields=["name", "order", "orderlar", "kz_truck", "status", "tr_hujjat_turi"], order_by="modified asc"):
			if not m._fee_row(frappe.get_doc(LD, d.name), d.tr_hujjat_turi, required=False):
				todo.append(_cell(d, d.tr_hujjat_turi, _("summa yozilmagan")))
		lists[_("Tranzit summasi — yozilmagan")] = todo
	return lists


def _my_steps(user):
	from logistika.erp_for_logistics.doctype.logistic_documentation import logistic_documentation as m

	return [step for step in STEP_FIELDS if user in m.step_users(step)]


def _ld_tasks_for(user):
	return [r for step in _my_steps(user) for rows in _ld_tasks(step).values() for r in rows]


def _ld():
	"""LD qadam egasining shaxsiy navbati — rolidan qat'i nazar; ishi bo'lmasa bo'lim chiqmaydi."""
	steps = _my_steps(frappe.session.user)
	if not steps:
		return None
	lists = [table(title, [_("LD"), _("Order"), _("KZ fura"), _("Zavod"), _("Nima kerak")], rows) for step in steps for title, rows in _ld_tasks(step).items()]
	total = sum(len(t["rows"]) for t in lists)
	if not total:
		return None
	return section(
		"ld", _("Logistic Documentation — mening qadamim"), ", ".join(_(STEP_LABELS[s]) for s in steps),
		[kpi(f"ld_{i}", t["title"], len(t["rows"]), "blue" if t["rows"] else "") for i, t in enumerate(lists)],
		lists,
	)


def _ld_chat():
	"""LD yozishmasi (2026-12-11): men qatnashadigan LD'larda hali o'qimagan xabarlarim — kim yozsa ham."""
	from frappe.utils import get_fullname

	from logistika.erp_for_logistics import ld_xabar

	new = ld_xabar.unread_for(frappe.session.user)
	if not new:
		return None
	info = {d.name: d for d in frappe.get_all(LD, filters={"name": ["in", list(new)]}, fields=["name", "order", "orderlar", "kz_truck"])}
	rows = []
	for name, m in sorted(new.items(), key=lambda kv: kv[1]["since"]):
		if name in info:
			rows.append(row([name, ld_order.label(info[name]), info[name].kz_truck, get_fullname(m["kim"]), m["oxirgi"], m["soni"], _wait(m["since"])[0]], ["Form", LD, name], "red"))
	if not rows:
		return None
	return section(
		"ld_chat", _("LD yozishmasi — yangi xabarlar"), _("Shu LD'larda sizga yozishdi"),
		[kpi("ld_chat_n", _("Yangi xabarli LD"), len(rows), "red")],
		[table(_("LD yozishmasi — yangi xabarlar"), [_("LD"), _("Order"), _("KZ fura"), _("Kim yozdi"), _("Oxirgi xabar"), _("Yangi"), _("Kutmoqda")], rows,
			hint=_("LD'ni oching va \"💬 Yozishma\"ni bosing — javob yozing yoki fayl biriktiring."))],
	)


def _admin():
	"""Rahbar: kun holati va kimda nechta ish turibdi."""
	trucks = _open_trucks()
	stock = flt(frappe.db.sql("select sum(if(harakat_turi = 'Kirim', tonna, -tonna)) from `tabOmbor Harakati`")[0][0], 1)
	ld_open = frappe.db.count(LD, {"status": ["!=", "Yakunlandi"]})
	xeh_draft = frappe.db.count("Xitoy Eksport Hujjati", {"status": ["in", ["Qoralama", "Qo'shimcha hujjat kerak"]]})
	blocked = _blocked_transits()
	settings = frappe.get_cached_doc("Logistika Settings")
	people = []
	from logistika.erp_for_logistics.doctype.logistic_documentation import logistic_documentation as m

	for step in STEP_FIELDS:
		users = m.step_users(step, settings)  # 2026-12-13: qadamda bir nechta xodim — navbat umumiy
		if users:
			count = sum(len(r) for r in _ld_tasks(step).values())
			names = ", ".join(frappe.db.get_value("User", u, "full_name") or u for u in users)
			people.append(row([names, _(STEP_LABELS[step]), count], ["List", LD, {}], "amber" if count else ""))
	broker_queue = frappe.db.count("Xitoy Eksport Hujjati", {"status": "Brokerda"})
	people.append(row([_("Broker (eksport)"), _("Xitoy eksport hujjati"), broker_queue], ["List", "Xitoy Eksport Hujjati", {"status": "Brokerda"}], "amber" if broker_queue else ""))
	transit_queue = frappe.db.count(LD, {"status": LD_BROKERDA})
	people.append(row([_("Tashqi broker"), _("Tranzit rasmiylashtiruvi"), transit_queue], ["List", LD, {"status": LD_BROKERDA}], "amber" if transit_queue else ""))
	return section(
		"admin", _("Rahbar"), _("Bugungi holat va kimda ish turibdi"),
		[
			kpi("late", _("Kechikayotgan Xitoy furalar"), len([t for t in trucks if _late(t)]), "red" if any(_late(t) for t in trucks) else ""),
			kpi("stock", _("Omborda yuk, t"), stock),
			kpi("ld_open", _("Ochiq LD"), ld_open),
			kpi("xeh_draft", _("Eksport qoralama / qaytgan"), xeh_draft, "amber" if xeh_draft else ""),
			kpi("blocked", _("LD yakunlanmagan"), len(blocked), "red" if blocked else ""),
			kpi("admin", _("Boshqaruv markazi"), "→", "blue", ["boshqaruv"]),
		],
		[
			table(_("Kimda nechta ish turibdi"), [_("Xodim"), _("Qadam"), _("Navbatda")], people),
			table(_("LD yakunlanmagan KZ furalar"), [_("KZ fura"), _("Order"), _("LD"), _("Holat")], blocked, _("Hammasi yakunlangan")),
		],
	)


BUILDERS = {"xil": _xil, "om": _om, "ilb": _ilb, "tlb": _tlb, "br": _br, "tb": _tb, "bx": _bx, "zo": _zo}


# ---------------------------------------------------------------- to'lovlar (2026-12-04) --

# Logistika Settings: to'lovchi xodim maydoni -> (Supplier guruhlari, Supplier'lar) maydonlari.
PAYERS = (
	("tolovchi_xitoy_haydovchi", ("haydovchi_supplier_group",), ()),
	("tolovchi_sugurta", (), ("sugurta_kontragenti",)),
	("tolovchi_konteyner", ("konteyner_supplier_group",), ()),
	("tolovchi_ombor_xizmat", (), ("tushirish_kontragenti", "ortish_kontragenti")),
	("tolovchi_tashqi_broker", (), ("tashqi_broker_kontragenti",)),
	("tolovchi_kz", ("kz_haydovchi_supplier_group",), ("kz_kontragenti",)),
)


def _settings():
	return frappe.get_single("Logistika Settings")


def _payables(user):
	"""Shu xodim to'laydigan kontragentlar: (Supplier'lar, Supplier guruhlari)."""
	settings = _settings()
	suppliers, groups = set(), set()
	for payer, group_fields, supplier_fields in PAYERS:
		if settings.get(payer) != user:
			continue
		groups |= {settings.get(f) for f in group_fields if settings.get(f)}
		suppliers |= {settings.get(f) for f in supplier_fields if settings.get(f)}
		if payer == "tolovchi_ombor_xizmat":
			suppliers |= _ombor_xizmat_suppliers()
	return suppliers, groups


def _ombor_xizmat_suppliers():
	"""Tushirish/ortish hujjatlarida ishlatilgan kontragentlar — hujjat va har xizmat qatoridagi
	(2026-12-07: bitta hujjatda kran, kara, gruzchik — har biri boshqa kontragent bo'lishi mumkin)."""
	names = set()
	for doctype in ("Warehouse Intake", "KZ Truck Loading"):
		names |= set(frappe.get_all(doctype, filters={"docstatus": 1, "kontragent": ["is", "set"]}, pluck="kontragent", distinct=True))
	names |= set(
		frappe.get_all(
			"Ombor Xarajati Item",
			filters={"parenttype": ["in", ["Warehouse Intake", "KZ Truck Loading"]], "kontragent": ["is", "set"]},
			pluck="kontragent",
			distinct=True,
		)
	)
	return names


def _tolov(user=None):
	"""To'lovchi xodim: kontragentlarga qarzimiz (GL, hisob valyutasida) — "To'lash" Kassa'ni
	shu kontragent bilan ochadi."""
	user = user or frappe.session.user
	suppliers, groups = _payables(user)
	if not suppliers and not groups:
		return None
	debts = frappe.db.sql(
		"""select g.party, s.supplier_name, g.account_currency,
			sum(g.credit_in_account_currency - g.debit_in_account_currency) as qarz
		from `tabGL Entry` g inner join `tabSupplier` s on s.name = g.party
		where g.party_type = 'Supplier' and g.is_cancelled = 0
			and (g.party in %(suppliers)s or s.supplier_group in %(groups)s)
		group by g.party, s.supplier_name, g.account_currency
		having qarz > 0.005
		order by qarz desc""",
		{"suppliers": tuple(suppliers) or ("",), "groups": tuple(groups) or ("",)},
		as_dict=True,
	)
	totals = {}
	for d in debts:
		totals[d.account_currency] = totals.get(d.account_currency, 0) + flt(d.qarz)
	rows = [
		row(
			[d.party, d.supplier_name if d.supplier_name != d.party else "", f"{flt(d.qarz, 2):,.2f} {d.account_currency}"],
			[
				"new_doc",
				"Kassa",
				{"transaction_type": "Расход", "party_type": "Supplier", "party": d.party, "amount": flt(d.qarz, 2), "remarks": _("Qarz to'lovi: {0}").format(d.party)},
			],
			"amber",
		)
		for d in debts
	]
	kpis = [kpi("tolov_n", _("Qarzdor kontragentlar"), len(debts), "amber" if debts else "")]
	kpis += [kpi(f"tolov_{c}", _("Jami qarz, {0}").format(c), f"{flt(v, 2):,.2f}") for c, v in sorted(totals.items())]
	return section(
		"tolov",
		_("To'lovlar"),
		_("Kontragentlarga qarzimiz — \"To'lash\" Kassa'ni ochadi"),
		kpis,
		[table(_("To'lanishi kerak"), [_("Kontragent"), _("Nomi"), _("Qarz")], rows, _("Qarz yo'q"))],
	)


# 2026-12-14: tushirish (Warehouse Intake) ro'yxati olib tashlandi — ombor xarajatlarida faqat ortish.
COST_ENTRY = (("KZ Truck Loading", "ortish_xarajat_xodimi", "yuklash_xarajatlari", "kz_truck", "Ortish"),)


def _xarajat_kiritish(user=None):
	"""Ortish xarajatini kirituvchi xodim: oxirgi 30 kundagi xarajati kiritilmagan
	(submit qilingan) KZ Truck Loading'lar."""
	user = user or frappe.session.user
	settings = _settings()
	lists, total = [], 0
	for doctype, field, table_field, truck, label in COST_ENTRY:
		if settings.get(field) != user:
			continue
		docs = frappe.db.sql(
			f"""select p.name, p.sana, p.`{truck}` as fura, p.ombor from `tab{doctype}` p
			where p.docstatus = 1 and p.sana >= %(since)s and not exists (
				select 1 from `tabOmbor Xarajati Item` i
				where i.parent = p.name and i.parenttype = %(doctype)s and i.parentfield = %(field)s and i.summa > 0)
			order by p.sana desc limit 100""",
			{"since": add_days(today(), -30), "doctype": doctype, "field": table_field},
			as_dict=True,
		)
		total += len(docs)
		lists.append(
			table(
				_("{0} — xarajati kiritilmagan").format(_(label)),
				[_("Hujjat"), _("Sana"), _("Fura"), _("Ombor")],
				[row([d.name, _d(d.sana), d.fura, d.ombor], ["Form", doctype, d.name], "amber") for d in docs],
			)
		)
	if not lists:
		return None
	return section(
		"xarajat",
		_("Ombor xarajatlari"),
		_("Ortish xarajatlarini kiriting (oxirgi 30 kun)"),
		[kpi("xarajat_n", _("Xarajati kiritilmagan"), total, "amber" if total else "")],
		lists,
	)


def _kz_reys_xarajati(user=None):
	"""KZ reys xarajatini kirituvchi (Settings `kz_xarajat_xodimi`, 2026-12-06): yo'lga chiqqan, lekin
	haydovchi bilan kelishilgan summasi kiritilmagan reyslar."""
	user = user or frappe.session.user
	if _settings().get("kz_xarajat_xodimi") != user:
		return None
	docs = frappe.db.sql(
		"""select k.name, k.kz_truck, k.order, t.holati, t.yolga_chiqqan_vaqt
		from `tabKZ Reys Xarajati` k inner join `tabKZ Transit` t on t.name = k.kz_transit
		where t.holati in ('Yo''lda', 'Yakunlangan') and ifnull(k.haydovchi_summasi, 0) = 0
		order by t.yolga_chiqqan_vaqt asc limit 200""",
		as_dict=True,
	)
	rows = [
		row([d.name, d.kz_truck, d.order, _(d.holati), _d(d.yolga_chiqqan_vaqt)], ["Form", "KZ Reys Xarajati", d.name], "amber")
		for d in docs
	]
	return section(
		"kzx",
		_("KZ reys xarajatlari"),
		_("Yo'lga chiqqan, haydovchi summasi kiritilmagan reyslar"),
		[kpi("kzx_n", _("Kiritilmagan"), len(docs), "amber" if docs else "")],
		[table(_("KZ reys xarajatlari"), [_("KZ Reys Xarajati"), _("KZ fura"), _("Order"), _("Holat"), _("Yo'lga chiqqan")], rows)],
	)


@frappe.whitelist()
def ish_stoli():
	roles = set(frappe.get_roles())
	sections = []
	if "System Manager" in roles:
		sections.append(_admin())
	ld = _ld()  # LD qadam egasi — rolidan qat'i nazar (2026-12-04)
	if ld:
		sections.append(ld)
	chat = _ld_chat()  # LD yozishmasida yangi xabar — kimligidan qat'i nazar (2026-12-11)
	if chat:
		sections.append(chat)
	for key, role in ROLE_KEYS:
		if role in roles:
			sections.append(BUILDERS[key]())
	# Settings'da biriktirilgan vazifalar — rolidan qat'i nazar (2026-12-04).
	sections += [s for s in (_tolov(), _xarajat_kiritish(), _kz_reys_xarajati()) if s]
	return {"sections": sections, "user": frappe.session.user}
