# Copyright (c) 2026, sardorbek qamchibekov and contributors
# For license information, please see license.txt

# "Yuk tannarxi" sahifasi (2026-12-09): har Order — bitta qator, xarajat aniq turlar bo'yicha:
# CN fura, CN sug'urta, ombor tushirish, ombor ortish, hujjatlar, KZ fura, KZ sug'urta, boshqa —
# jami va 1 tonna narxi, hammasi USD'da. Ochilganda — har yuk (Order Detail) va hujjatlar.
# Manba — "Tannarx Harakati" jurnali: Kirim (aktivga) + Xarajat (to'g'ridan xarajatga); Chiqim —
# yetkazishda aktivdan xarajatga o'tkazish, u qayta sanalmaydi. Jurnal summasi kompaniya
# valyutasida; kompaniya valyutasi USD bo'lmasa — yozuv sanasidagi kurs bilan USD'ga.
#
# Ustunga ajratish:
#   Ichki logistika: Purchase Invoice (fura olib kelish) — CN fura; sug'urta hisobi — CN sug'urta;
#                    qolgani (konteyner) — boshqa
#   Yuk tushirib olish — ombor tushirish;  Yuk ortish (KZ ortish, Peregruz) — ombor ortish
#   Dokument (eksport hujjati, LD) — hujjatlar
#   Tashqi logistika (KZ reys): Settings'dagi sug'urta kontragentiga — KZ sug'urta; qolgani — KZ fura
#   Kutilmagan (Kassa) — boshqa

import frappe
from frappe import _
from frappe.utils import flt

from logistika.erp_for_logistics.order_foydasi import _cn_trucks, _kz_trucks

ROLES = {"System Manager", "Accounts Manager", "Buxgalter yordamchisi"}
USD = "USD"
USTUNLAR = (
	("cn_fura", "CN fura"),
	("cn_sugurta", "CN sug'urta"),
	("tushirish", "Ombor tushirish"),
	("ortish", "Ombor ortish"),
	("hujjat", "Hujjatlar"),
	("kz_fura", "KZ fura"),
	("kz_sugurta", "KZ sug'urta"),
	("boshqa", "Boshqa"),
)
KATEGORIYA_USTUN = {
	"Yuk tushirib olish": "tushirish",
	"Yuk ortish": "ortish",
	"Dokument": "hujjat",
	"Kutilmagan": "boshqa",
}


@frappe.whitelist()
def get_data(order=None, kliyent=None, from_date=None, to_date=None):
	if not set(frappe.get_roles()) & ROLES:
		raise frappe.PermissionError(_("Yuk tannarxini ko'rish huquqingiz yo'q"))
	ledger = _ledger(order, kliyent, from_date, to_date)
	settings = frappe.get_cached_doc("Logistika Settings")
	convert = _converter()

	orders = {}
	for r in ledger:
		ustun = _ustun(r, settings)
		summa = convert(r.summa, r.sana)
		o = orders.setdefault(r.mijoz_order, _blank(order=r.mijoz_order, kliyent=r.kliyent, sana=r.order_sana, yuklar={}, hujjatlar={}))
		y = o["yuklar"].setdefault(r.order_detail, _blank(order_detail=r.order_detail))
		for target in (o, y):
			target["xarajat"][ustun] = target["xarajat"].get(ustun, 0) + summa
			target["jami"] += summa
		key = (r.manba_doctype or "", r.manba_name or "", ustun)
		doc = o["hujjatlar"].setdefault(key, {"doctype": r.manba_doctype, "name": r.manba_name, "ustun": ustun, "summa": 0})
		doc["summa"] += summa

	tonnage = _tonnage([od for o in orders.values() for od in o["yuklar"]])
	ods = {name: list(o["yuklar"]) for name, o in orders.items()}
	cn, kz = _cn_trucks(ods), _kz_trucks(list(orders))
	result = []
	for name, o in orders.items():
		yuklar = []
		for od, y in o["yuklar"].items():
			t = tonnage.get(od, {})
			y.update(furalar=t.get("furalar", []), tonna=flt(t.get("tonna"), 3))
			yuklar.append(_finish(y))
		o.update(yuklar=yuklar, tonna=flt(sum(y["tonna"] for y in yuklar), 3), cn_furalar=cn.get(name, []), kz_furalar=kz.get(name, []))
		o["hujjatlar"] = sorted(
			({**d, "summa": flt(d["summa"], 2)} for d in o["hujjatlar"].values() if abs(d["summa"]) > 0.005),
			key=lambda d: ([k for k, _l in USTUNLAR].index(d["ustun"]), d["doctype"] or "", d["name"] or ""),
		)
		if abs(o["jami"]) > 0.005:
			result.append(_finish(o))
	result.sort(key=lambda r: str(r["sana"] or ""), reverse=True)

	jami = {"xarajat": {}, "jami": 0, "tonna": 0, "orderlar": len(result)}
	for r in result:
		for k, v in r["xarajat"].items():
			jami["xarajat"][k] = flt(jami["xarajat"].get(k, 0) + v, 2)
		jami["jami"] = flt(jami["jami"] + r["jami"], 2)
		jami["tonna"] = flt(jami["tonna"] + r["tonna"], 3)
	jami["tonna_narxi"] = flt(jami["jami"] / jami["tonna"], 2) if jami["tonna"] > 0 else None
	return {"orders": result, "ustunlar": [{"key": k, "label": _(label)} for k, label in USTUNLAR], "valyuta": USD, "jami": jami}


def _blank(**values):
	return {"xarajat": {}, "jami": 0, **values}


def _finish(row):
	row["xarajat"] = {k: flt(v, 2) for k, v in row["xarajat"].items() if abs(v) > 0.005}
	row["jami"] = flt(row["jami"], 2)
	row["tonna_narxi"] = flt(row["jami"] / row["tonna"], 2) if flt(row.get("tonna")) > 0 else None
	return row


def _ustun(r, settings):
	if r.kategoriya == "Ichki logistika":
		if r.voucher_type == "Purchase Invoice":
			return "cn_fura"
		if r.xarajat_hisob and r.xarajat_hisob == settings.sugurta_xarajat_hisobi:
			return "cn_sugurta"
		return "boshqa"
	if r.kategoriya == "Tashqi logistika":
		insurer = settings.get("sugurta_kontragenti")
		return "kz_sugurta" if insurer and r.kontragent == insurer else "kz_fura"
	return KATEGORIYA_USTUN.get(r.kategoriya, "boshqa")


def _ledger(order, kliyent, from_date, to_date):
	conditions, values = ["th.turi in ('Kirim', 'Xarajat')", "o.docstatus < 2"], {}
	if order:
		conditions.append("od.`order` = %(order)s")
		values["order"] = order
	if kliyent:
		conditions.append("o.kliyent = %(kliyent)s")
		values["kliyent"] = kliyent
	if from_date:
		conditions.append("date(o.creation) >= %(from_date)s")
		values["from_date"] = from_date
	if to_date:
		conditions.append("date(o.creation) <= %(to_date)s")
		values["to_date"] = to_date
	return frappe.db.sql(
		f"""select od.`order` as mijoz_order, o.kliyent, o.creation as order_sana, th.order_detail, th.kategoriya,
			th.voucher_type, th.xarajat_hisob, th.kontragent, th.manba_doctype, th.manba_name, th.sana, sum(th.summa) as summa
		from `tabTannarx Harakati` th
		inner join `tabOrder Detail` od on od.name = th.order_detail
		inner join `tabOrder` o on o.name = od.`order`
		where {" and ".join(conditions)}
		group by od.`order`, th.order_detail, th.kategoriya, th.voucher_type, th.xarajat_hisob, th.kontragent,
			th.manba_doctype, th.manba_name, th.sana
		order by od.`order`, th.order_detail""",
		values,
		as_dict=True,
	)


def _tonnage(order_details):
	"""{Order Detail: {tonna, furalar}} — fakt tonna (pekin list) bo'lsa o'sha, bo'lmasa taxminiy."""
	if not order_details:
		return {}
	result = {}
	for r in frappe.get_all(
		"Order Detail Fura",
		filters={"parenttype": "Order Detail", "parent": ["in", order_details], "fura_holati": ["!=", "Bekor"]},
		fields=["parent", "xitoy_mashina_nomeri", "fakt_tonna", "taxminiy_tonna"],
		order_by="idx asc",
	):
		row = result.setdefault(r.parent, {"tonna": 0, "furalar": []})
		row["tonna"] += flt(r.fakt_tonna) if flt(r.fakt_tonna) > 0 else flt(r.taxminiy_tonna)
		if r.xitoy_mashina_nomeri and r.xitoy_mashina_nomeri not in row["furalar"]:
			row["furalar"].append(r.xitoy_mashina_nomeri)
	return result


def _company_currency():
	from logistika.erp_for_logistics.tannarx import company_currency

	return company_currency()


def _rate(from_currency, date):
	from logistika.erp_for_logistics.doctype.kassa.kassa import get_exchange_rate

	return flt(get_exchange_rate(from_currency, USD, date))


def _converter():
	currency = _company_currency()
	if currency == USD:
		return lambda amount, _date: flt(amount)
	cache = {}

	def convert(amount, date):
		key = str(date)
		if key not in cache:
			cache[key] = _rate(currency, date)
			if cache[key] <= 0:
				frappe.throw(_("{0} → USD kursi topilmadi ({1}): Currency Exchange'ga kiriting").format(currency, key))
		return flt(amount) * cache[key]

	return convert
