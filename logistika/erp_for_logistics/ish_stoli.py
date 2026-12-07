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

from logistika.erp_for_logistics import hujjat_belgisi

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


def kpi(key, label, value, tone="", route=None):
	return {"key": key, "label": label, "value": value, "tone": tone, "route": route}


def table(title, columns, rows, empty=None, tel=None):
	"""tel — telefon raqami turgan ustunlar indekslari (sahifada bosib qo'ng'iroq qilinadi)."""
	return {"title": title, "columns": columns, "rows": rows, "empty": empty or _("Navbat bo'sh"), "tel": list(tel or [])}


def row(cells, route, tone=""):
	return {"cells": [c if c is not None else "" for c in cells], "route": route, "tone": tone}


def section(key, title, subtitle, kpis, lists=(), actions=()):
	return {"key": key, "title": title, "subtitle": subtitle, "kpis": kpis, "lists": list(lists), "actions": list(actions)}


def _new(doctype):
	return {"label": _("+ {0}").format(_(doctype)), "route": ["Form", doctype, "new"]}


def _d(value):
	return str(value) if value else ""


# ---------------------------------------------------------------- furalar ---------------


def _open_trucks():
	"""Hali omborga kelmagan Xitoy furalari (submit qilingan Order'larda)."""
	return frappe.db.sql(
		"""select f.xitoy_mashina_nomeri as plate, f.parent as od, od.`order`, od.kliyent, f.kelish_sanasi,
			f.taxminiy_tonna, f.fakt_tonna, f.omborga_korinsin, od.ombor, od.valyuta, f.xitoy_fura_summasi,
			f.sugurta, f.zavoddan_chiqish_sanasi, f.fakt_chiqish_sanasi, f.xitoy_fura_telefon
		from `tabOrder Detail Fura` f
		inner join `tabOrder Detail` od on od.name = f.parent
		inner join `tabOrder` o on o.name = od.`order` and o.docstatus = 1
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
				where l.docstatus = 1 and l.`order` = td.`order` and l.kz_truck = td.mashina_raqami)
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


def _xeh_rows(statuses, user_filter=None):
	filters = {"status": ["in", statuses]}
	docs = frappe.get_all("Xitoy Eksport Hujjati", filters=filters, fields=["name", "order", "status", "modified"], order_by="modified asc")
	return [row([d.name, d.order, _(d.status), _("{0} kun").format(date_diff(today(), d.modified))], ["Form", "Xitoy Eksport Hujjati", d.name]) for d in docs]


def _package_rows(statuses):
	"""Eksport paketlari (Order + KZ fura, 2026-12-04): qatorlaridan biri `statuses`da bo'lsa — bitta
	qator, zavodlar holati qisqacha; paketsiz eski XEH'lar — alohida qator."""
	out, in_package = [], set()
	for p in frappe.get_all("Xitoy Eksport Paketi", fields=["name", "order", "kz_truck", "modified"], order_by="creation asc"):
		rows = frappe.get_all("Xitoy Eksport Paketi Qator", filters={"parent": p.name, "parenttype": "Xitoy Eksport Paketi"}, fields=["xitoy_eksport_hujjati", "status"])
		in_package |= {r.xitoy_eksport_hujjati for r in rows}
		counts = {}
		for r in rows:
			counts[r.status] = counts.get(r.status, 0) + 1
		if not any(s in counts for s in statuses):
			continue
		summary = ", ".join(f"{_(s)}: {n}" for s, n in counts.items())
		tone = "red" if "Qo'shimcha hujjat kerak" in counts else ""
		out.append(row([p.name, p.order, p.kz_truck, _("{0} zavod").format(len(rows)), summary], ["Form", "Xitoy Eksport Paketi", p.name], tone))
	for d in frappe.get_all("Xitoy Eksport Hujjati", filters={"status": ["in", statuses]}, fields=["name", "order", "status", "modified"], order_by="modified asc"):
		if d.name not in in_package:
			out.append(row([d.name, d.order, "", _("1 zavod"), _(d.status)], ["Form", "Xitoy Eksport Hujjati", d.name]))
	return out


def _ilb():
	counts = {s: frappe.db.count("Xitoy Eksport Hujjati", {"status": s}) for s in ("Qoralama", "Qo'shimcha hujjat kerak", "To'lov kutilmoqda")}
	lists = [table(_("Eksport paketlari — mening navbatim"), [_("Paket"), _("Order"), _("KZ fura"), _("Zavodlar"), _("Holat")], _package_rows(list(counts)))]
	lists.append(table(_("KZ furalar — ortish rejasi kerak"), [_("Truck Dispatch"), _("Order"), _("KZ fura"), _("To'lishi")], _no_plan_rows()))
	return section(
		"ilb", _("Xitoy eksport hujjati"), _("Qaysi hujjat menda turibdi?"),
		[
			kpi("draft", _("Qoralama"), counts["Qoralama"]),
			kpi("returned", _("Broker qaytardi"), counts["Qo'shimcha hujjat kerak"], "red" if counts["Qo'shimcha hujjat kerak"] else ""),
			# Pul — buxgalteriyada; logistika faqat sonini ko'radi (2026-12-06).
			kpi("payment", _("Buxgalteriyada"), counts["To'lov kutilmoqda"], "amber" if counts["To'lov kutilmoqda"] else ""),
		],
		lists,
		[_new("Xitoy Eksport Hujjati"), _new("KZ Ortish Rejasi")],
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
		ld = frappe.db.get_value("Logistic Documentation", {"order": t.order, "kz_truck": t.kz_truck}, ["name", "status"], as_dict=True)
		if ld and ld.status == "Yakunlandi":
			continue
		route = ["Form", "Logistic Documentation", ld.name] if ld else ["Form", "KZ Transit", t.name]
		out.append(row([t.kz_truck, t.order, ld.name if ld else _("LD yo'q"), _(ld.status) if ld else ""], route, "red"))
	return out


def _tlb():
	mine = _ld_tasks_for(frappe.session.user)
	blocked = _blocked_transits()
	status_counts = {s: frappe.db.count("Logistic Documentation", {"status": s}) for s in ("Invoice kutilmoqda", "Brokerda", "Hujjat yetishmaydi")}
	transit = frappe.get_all("KZ Transit", filters={"holati": ["in", ["Jo'nashga tayyor", "Yo'lda"]]}, fields=["name", "order", "kz_truck", "holati", "gps_offline"])
	return section(
		"tlb", _("Tashqi logistika"), _("Qaysi hujjat menda turibdi?"),
		[
			kpi("mine", _("Mening qadamim"), len(mine), "blue" if mine else ""),
			kpi("blocked", _("LD yakunlanmagan"), len(blocked), "red" if blocked else ""),
			kpi("invoice", _("Invoice kutilmoqda"), status_counts["Invoice kutilmoqda"]),
			kpi("broker", _("Brokerda"), status_counts["Brokerda"]),
			kpi("missing", _("Broker qaytardi"), status_counts["Hujjat yetishmaydi"], "red" if status_counts["Hujjat yetishmaydi"] else ""),
		],
		[
			table(_("LD yakunlanmagan KZ furalar"), [_("KZ fura"), _("Order"), _("LD"), _("Holat")], blocked, _("Hammasi yakunlangan")),
			table(_("KZ furalar"), [_("KZ Transit"), _("Order"), _("KZ fura"), _("Holat"), _("GPS")],
				[row([t.name, t.order, t.kz_truck, _(t.holati), _("offline") if t.gps_offline else ""], ["Form", "KZ Transit", t.name], "amber" if t.gps_offline else "") for t in transit]),
		],
		[_new("Logistic Documentation"), _new("Truck Dispatch"), _new("KZ Transit")],
	)


def _br():
	rows = _xeh_rows(["Brokerda"])
	done = frappe.db.count("Xitoy Eksport Hujjati", {"status": ["in", ["To'lov kutilmoqda", "Yakunlandi"]], "modified": [">=", add_days(today(), -30)]})
	return section(
		"br", _("Broker"), _("Nimani rasmiylashtirishim kerak?"),
		[kpi("queue", _("Ko'rib chiqish kerak"), len(rows), "blue" if rows else ""), kpi("done", _("30 kunda bajarilgan"), done)],
		[table(_("Navbat (eng eskisi tepada)"), [_("Hujjat"), _("Order"), _("Holat"), _("Kutmoqda")], rows)],
	)


def _tb():
	docs = frappe.get_all(
		"Logistic Documentation", filters={"broker": frappe.session.user, "status": "Brokerda"}, fields=["name", "order", "kz_truck", "modified"], order_by="modified asc"
	)
	done = frappe.db.count("Logistic Documentation", {"broker": frappe.session.user, "status": "Yakunlandi"})
	return section(
		"tb", _("Tashqi broker"), _("Nimani rasmiylashtirishim kerak?"),
		[kpi("queue", _("Ko'rib chiqish kerak"), len(docs), "blue" if docs else ""), kpi("done", _("Bajarilgan"), done)],
		[table(_("Menga yuborilgan hujjatlar"), [_("LD"), _("Order"), _("KZ fura"), _("Kutmoqda")],
			[row([d.name, d.order, d.kz_truck, _("{0} kun").format(date_diff(today(), d.modified))], ["Form", "Logistic Documentation", d.name]) for d in docs])],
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


def _zo():
	waiting = frappe.get_all("Order", filters={"docstatus": 1, "javob_kutilmoqda": 1}, fields=["name", "kliyent", "modified"], order_by="modified asc")
	orders = frappe.get_all("Order", filters={"docstatus": 1}, fields=["name", "kliyent", "yetkazish_sanasi"], order_by="creation desc", limit=30)
	overdue = [o for o in orders if o.yetkazish_sanasi and getdate(o.yetkazish_sanasi) < getdate(today())]
	return section(
		"zo", _("Zakaz oluvchi"), _("Mijozlarim kutayotgan javoblar"),
		[
			kpi("waiting", _("Javobsiz xabarlar"), len(waiting), "blue" if waiting else ""),
			kpi("orders", _("Faol buyurtmalar"), len(orders)),
			kpi("overdue", _("Yetkazish sanasi o'tgan"), len(overdue), "red" if overdue else ""),
		],
		[
			table(_("Javob kutayotgan chatlar"), [_("Order"), _("Mijoz")], [row([o.name, o.kliyent], ["Form", "Order", o.name]) for o in waiting]),
			table(_("Buyurtmalar"), [_("Order"), _("Mijoz"), _("Yetkazish")],
				[row([o.name, o.kliyent, _d(o.yetkazish_sanasi)], ["Form", "Order", o.name], "red" if o in overdue else "") for o in orders]),
		],
		[_new("Order"), _new("Customer")],
	)


# ---------------------------------------------------------------- LD qadamlari (2026-12-04) ----

LD = "Logistic Documentation"
OPEN = ("Qoralama", "Invoice kutilmoqda", "Hujjatlar tayyorlanmoqda", "Hujjat yetishmaydi")
DOCS = ("Hujjatlar tayyorlanmoqda", "Hujjat yetishmaydi")
STEP_FIELDS = {"peregruz": "ld_peregruz_xodimi", "ed_cmr": "ld_ed_cmr_xodimi", "co": "ld_co_xodimi"}
STEP_LABELS = {"peregruz": "Peregruz danniy xodimi", "ed_cmr": "ED va CMR xodimi", "co": "CO xodimi"}


def _ld_rows(statuses):
	"""Ochiq LD'lar va ularning faol (shu furaga ortilgan) zavod qatorlari."""
	from logistika.erp_for_logistics import ld_qatorlar

	out = []
	for d in frappe.get_all(LD, filters={"status": ["in", statuses]}, fields=["name", "order", "kz_truck", "status", "qatorli", "ed", "ed_cmr_tayyor", "co_tayyor", "peregruz_sent", "peregruz_hujjat"], order_by="creation asc"):
		doc = frappe.get_doc(LD, d.name)
		rows = ld_qatorlar.active_rows(doc) if d.qatorli else []
		out.append((d, rows))
	return out


def _cell(d, label, what):
	return row([d.name, d.order, d.kz_truck, label, what], ["Form", LD, d.name], "red" if d.status == "Hujjat yetishmaydi" else "")


def _ld_tasks(step):
	"""Qadam bo'yicha navbat: {ro'yxat nomi: [qatorlar]}."""
	from logistika.erp_for_logistics.ld_qatorlar import _label

	lists = {}
	if step == "peregruz":
		send, invoice = [], []
		for d, rows in _ld_rows(OPEN):
			if not d.qatorli:
				if d.status == "Qoralama":
					send.append(_cell(d, "", _("peregruz yuklanmagan") if not d.peregruz_hujjat else _("jo'natilmagan")))
				elif d.status == "Invoice kutilmoqda":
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
		todo = []
		for d, rows in _ld_rows(DOCS):
			if d.ed_cmr_tayyor:
				continue
			before = len(todo)
			if d.qatorli:
				todo += [_cell(d, _label(r), _("CMR kerak")) for r in rows if r.invoice and not r.cmr]
			if hujjat_belgisi.bizda(d.order, hujjat_belgisi.ED) and not d.ed:
				todo.append(_cell(d, "", _("ED kerak")))
			if len(todo) == before:
				todo.append(_cell(d, "", _("\"tayyor\" bosilmagan") if d.qatorli else _("ED va CMR")))
		lists[_("ED va CMR — mening navbatim")] = todo
	elif step == "co":
		todo = []
		for d, rows in _ld_rows(DOCS + ("Brokerda",)):
			if d.co_tayyor or not hujjat_belgisi.bizda(d.order, hujjat_belgisi.CO):
				continue
			if d.qatorli:
				todo += [_cell(d, _label(r), _("CO kerak")) for r in rows if not r.co]
			else:
				todo.append(_cell(d, "", _("CO")))
		lists[_("CO — mening navbatim")] = todo
	return lists


def _my_steps(user):
	settings = frappe.get_cached_doc("Logistika Settings")
	return [step for step, field in STEP_FIELDS.items() if settings.get(field) == user]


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


def _admin():
	"""Rahbar: kun holati va kimda nechta ish turibdi."""
	trucks = _open_trucks()
	stock = flt(frappe.db.sql("select sum(if(harakat_turi = 'Kirim', tonna, -tonna)) from `tabOmbor Harakati`")[0][0], 1)
	ld_open = frappe.db.count(LD, {"status": ["!=", "Yakunlandi"]})
	xeh_draft = frappe.db.count("Xitoy Eksport Hujjati", {"status": ["in", ["Qoralama", "Qo'shimcha hujjat kerak"]]})
	blocked = _blocked_transits()
	settings = frappe.get_cached_doc("Logistika Settings")
	people = []
	for step, field in STEP_FIELDS.items():
		user = settings.get(field)
		if user:
			count = sum(len(r) for r in _ld_tasks(step).values())
			people.append(row([frappe.db.get_value("User", user, "full_name") or user, _(STEP_LABELS[step]), count], ["List", LD, {}], "amber" if count else ""))
	broker_queue = frappe.db.count("Xitoy Eksport Hujjati", {"status": "Brokerda"})
	people.append(row([_("Broker (eksport)"), _("Xitoy eksport hujjati"), broker_queue], ["List", "Xitoy Eksport Hujjati", {"status": "Brokerda"}], "amber" if broker_queue else ""))
	transit_queue = frappe.db.count(LD, {"status": "Brokerda"})
	people.append(row([_("Tashqi broker"), _("Tranzit rasmiylashtiruvi"), transit_queue], ["List", LD, {"status": "Brokerda"}], "amber" if transit_queue else ""))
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


COST_ENTRY = (
	("Warehouse Intake", "tushirish_xarajat_xodimi", "tushirish_xarajatlari", "fura", "Tushirish"),
	("KZ Truck Loading", "ortish_xarajat_xodimi", "yuklash_xarajatlari", "kz_truck", "Ortish"),
)


def _xarajat_kiritish(user=None):
	"""Tushirish / ortish xarajatini kirituvchi xodim: oxirgi 30 kundagi xarajati kiritilmagan
	(submit qilingan) hujjatlar."""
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
		_("Tushirish va ortish xarajatlarini kiriting (oxirgi 30 kun)"),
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
	for key, role in ROLE_KEYS:
		if role in roles:
			sections.append(BUILDERS[key]())
	# Settings'da biriktirilgan vazifalar — rolidan qat'i nazar (2026-12-04).
	sections += [s for s in (_tolov(), _xarajat_kiritish(), _kz_reys_xarajati()) if s]
	return {"sections": sections, "user": frappe.session.user}
