# Copyright (c) 2026, sardorbek qamchibekov and contributors
# For license information, please see license.txt

# Mening ishim — Ichki logistika "Xitoy eksport hujjati" tabi (2026-12-12):
#   1) ombordagi va yo'ldagi yuklar — KZ ortish rejasi "Yuk qo'shish" oynasidagidek (kz_reja.available_cargo):
#      jami, ochilsa ichidagi mahsulotlar, pekin list va omborga tushirish (Warehouse Intake) havolasi;
#      belgilangan yuklardan sahifaning o'zida reja tuziladi (kz_reja.create_plan);
#   2) Xitoy eksport hujjatlari va LD — holati, kimda turgani, filtrlar (yonma-yon).

import frappe
from frappe import _
from frappe.utils import add_days, flt, get_fullname

from logistika.erp_for_logistics import hujjat_belgisi, kz_reja, ld_order

XEH, PAKET, QATOR = "Xitoy Eksport Hujjati", "Xitoy Eksport Paketi", "Xitoy Eksport Paketi Qator"
LD = "Logistic Documentation"
FINISHED_DAYS = 14  # yakunlangan eksport hujjati shuncha kun ro'yxatda turadi


# ---------------------------------------------------------------- 1) yuklar ----------
def cargo_panel():
	groups = kz_reja.available_cargo()
	ods = list({g["od"] for g in groups})
	wh = {}
	for r in frappe.db.sql(
		"""select it.`order`, w.fura, w.name from `tabWarehouse Intake Item` it
		inner join `tabWarehouse Intake` w on w.name = it.parent
		where w.docstatus = 1 and it.`order` in %(ods)s order by w.creation""",
		{"ods": tuple(ods) or ("",)},
		as_dict=True,
	):
		wh[(r.order, r.fura)] = r.name
	# Ombor qoldig'ida pekin list yozilmagan bo'lsa (eski / qo'lda kiritilgan tushirish) — shu fura pekin listi.
	decl = {}
	for r in frappe.get_all("Ichki Deklaratsiya", filters={"order_detail": ["in", ods or [""]]}, fields=["name", "order_detail", "xitoy_mashina_nomeri"], order_by="creation asc"):
		decl.setdefault((r.order_detail, r.xitoy_mashina_nomeri), r.name)
	jami = {place: {"soni": 0, "joy": 0, "tonna": 0, "kub": 0} for place in ("ombor", "yolda")}
	out = []
	for g in groups:
		place = "ombor" if g["manba"] == kz_reja.POMBOR else "yolda"
		total = jami[place]
		total["soni"] += 1
		for f in ("joy", "tonna", "kub"):
			total[f] = flt(total[f] + flt(g[f]), 3)
		out.append(
			{
				"od": g["od"], "plate": g["plate"], "order": g["order"], "kliyent": g["kliyent"], "manba": place,
				"kelish": g["kelish"], "ombor": g["ombor"], "manzil": g["manzil"], "sana": g["sana"],
				"joy": g["joy"], "tonna": g["tonna"], "kub": g["kub"], "rejalar": g["rejalar"],
				"wh": wh.get((g["od"], g["plate"])) if place == "ombor" else None,
				"items": [
					{"nomi": r["part_name"], "joy": r["mavjud"], "tonna": r["tonna"], "kub": r["kub"], "pekin": r["ichki_deklaratsiya"] or decl.get((g["od"], g["plate"]))}
					for r in g["rows"]
				],
			}
		)
	return {
		"kind": "cargo", "key": "cargo", "title": _("Ombordagi va yo'ldagi yuklar"),
		"hint": _("Qatorni bosing — ichidagi mahsulotlar. Yuklarni belgilang va \"Reja tuzish\"ni bosing — KZ ortish rejasi shu yuklar bilan ochiladi."),
		"groups": out, "jami": jami,
	}


# ---------------------------------------------------------------- 2) hujjatlar ----------
def _wait(since):
	from logistika.erp_for_logistics.ish_stoli import _wait as wait

	return wait(since)


def _who(user, label):
	"""Bitta foydalanuvchi yoki ro'yxat (LD qadamida bir nechta xodim, 2026-12-13)."""
	users = [u for u in (user if isinstance(user, list | tuple) else [user]) if u]
	return ", ".join(get_fullname(u) for u in users) if users else _(label)


XEH_HOLDER = {
	"Qoralama": "Ichki logistika", "Qo'shimcha hujjat kerak": "Ichki logistika", "To'lovchi tanlanmoqda": "Ichki logistika",
	"Brokerda": "Broker",
}


def xeh_table():
	from logistika.erp_for_logistics.ish_stoli import row, table

	xehs = frappe.get_all(
		XEH,
		filters={"docstatus": ["<", 2], "status": ["!=", "Biz qilmaymiz"]},
		or_filters={"status": ["!=", "Yakunlandi"], "modified": [">=", add_days(frappe.utils.today(), -FINISHED_DAYS)]},
		fields=["name", "order", "xitoy_postavshik", "status", "modified"],
		order_by="modified asc",
	)
	paket_of = {
		r.xitoy_eksport_hujjati: r.parent
		for r in frappe.get_all(QATOR, filters={"parenttype": PAKET, "xitoy_eksport_hujjati": ["in", [x.name for x in xehs] or [""]]}, fields=["parent", "xitoy_eksport_hujjati"])
	}
	trucks = dict(frappe.get_all(PAKET, filters={"name": ["in", list(set(paket_of.values())) or [""]]}, fields=["name", "kz_truck"], as_list=True))
	rows = []
	for x in xehs:
		paket = paket_of.get(x.name)
		waiting, tone = _wait(x.modified)
		done = x.status == "Yakunlandi"
		rows.append(
			row(
				[
					x.name,
					{"t": " · ".join(v for v in (paket, trucks.get(paket)) if v), "route": ["Form", PAKET, paket]} if paket else "",
					x.order, x.xitoy_postavshik, _(x.status), _(XEH_HOLDER[x.status]) if x.status in XEH_HOLDER else "—", "" if done else waiting,
				],
				["Form", XEH, x.name],
				"green" if done else "red" if x.status == "Qo'shimcha hujjat kerak" else tone,
			)
		)
	return table(
		_("Xitoy eksport hujjatlari"), [_("Hujjat"), _("Paket"), _("Order"), _("Zavod"), _("Holat"), _("Kimda"), _("Kutmoqda")], rows,
		_("Eksport hujjati yo'q"), key="xeh_all", hint=_("Holat va kimda turgani bo'yicha filtrlang; qatorni bosing — hujjat ochiladi."),
		filters=[4, 5], half=True,
	)


def _ld_holder(d, settings):
	"""LD hozir kimda (qaysi qadam egasida); yakunlangan va ishi qolmagan bo'lsa None."""
	from logistika.erp_for_logistics.doctype.logistic_documentation import logistic_documentation as m

	if d.status in (m.QORALAMA, m.INVOICE):
		return _who(m.step_users("peregruz", settings), "Peregruz danniy xodimi")
	if d.status in (m.TAYYORLASH, m.YETISHMAYDI):
		return _who(m.step_users("ed_cmr", settings), "ED va CMR xodimi")
	if d.status == m.BROKERDA:
		return _who(d.broker or settings.ld_tashqi_broker, "Tashqi broker")
	if d.status == m.YAKUN:
		if not d.ed_tayyor and hujjat_belgisi.bizda(d.order, hujjat_belgisi.ED):
			return _who(m.step_users("ed_cmr", settings), "ED va CMR xodimi")
		if d.tr_hujjat_turi and m.step_users("summa", settings) and not m._fee_row(frappe.get_doc(LD, d.name), d.tr_hujjat_turi, required=False):
			return _who(m.step_users("summa", settings), "Tranzit summasini yozuvchi")
	return None


def ld_table():
	from logistika.erp_for_logistics.doctype.logistic_documentation import logistic_documentation as m
	from logistika.erp_for_logistics.ish_stoli import row, table

	settings = frappe.get_cached_doc("Logistika Settings")
	rows = []
	for d in frappe.get_all(
		LD, filters={"docstatus": ["<", 2]},
		fields=["name", "order", "orderlar", "kz_truck", "status", "broker", "ed_tayyor", "tr_hujjat_turi", "modified"], order_by="modified asc",
	):
		if d.status == m.YAKUN and frappe.utils.date_diff(frappe.utils.today(), d.modified) > 60:
			continue  # eski yakunlangan LD — qolgan ishi bo'lsa ham bu ro'yxatni to'ldirmasin
		holder = _ld_holder(d, settings)
		if not holder:
			continue
		waiting, tone = _wait(d.modified)
		rows.append(row([d.name, ld_order.label(d), d.kz_truck, _(d.status), holder, waiting], ["Form", LD, d.name], "red" if d.status == m.YETISHMAYDI else tone))
	return table(
		_("Tashqi hujjatlar (LD)"), [_("LD"), _("Order"), _("KZ fura"), _("Holat"), _("Kimda"), _("Kutmoqda")], rows,
		_("Ochiq LD yo'q"), key="ld_all", hint=_("Qaysi LD qaysi bosqichda va kimda turibdi; qatorni bosing — LD ochiladi."),
		filters=[3, 4], half=True,
	)
