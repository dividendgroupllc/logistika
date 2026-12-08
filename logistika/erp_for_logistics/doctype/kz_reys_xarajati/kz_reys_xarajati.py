# Copyright (c) 2026, sardorbek qamchibekov and contributors
# For license information, please see license.txt

# KZ reys puli (2026-12-06, docs/superpowers/specs/2026-12-06-kz-transit-pul-ajratish-design.md):
# KZ Transit faqat operativ hujjat — haydovchi bilan kelishilgan summa, sug'urta (har reysda qo'lda;
# Settings'dagi summa — boshlang'ich qiymat, 2026-12-07),
# ovqat puli (2026-12-08 dan qo'lda) va "Sotuv" shu yerda. Har KZ Transit'ga bittadan; KZ Transit yaratilganda o'zi ochiladi.
# Tannarx manbasi — shu hujjat; xarajat yuk yetib borganda yoziladi (tannarx.sync_kz_transit_costs).

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt, today

from logistika.erp_for_logistics import tannarx

DOCTYPE = "KZ Reys Xarajati"
# Tizim yozadigan maydonlar — formadan kelgan eski qiymat bazadagini o'chirmasin.
SERVER_FIELDS = ("tannarx_je", "sales_invoice")
TRANSIT_FIELDS = ("order", "kz_truck", "holati", "fakt_yetib_borgan")


class KZReysXarajati(Document):
	def validate(self):
		if not self.is_new():
			self.update(frappe.db.get_value(DOCTYPE, self.name, SERVER_FIELDS, as_dict=True) or {})
		self.pull_from_transit()
		if self.xavfli_yuk():
			self.sugurta_summa = 0  # 2026-12-09: xavfli yuk sug'urta qilinmaydi
		elif self.is_new() or self.flags.fill_insurance:
			self.snapshot_insurance()
		self.valyuta = self.valyuta or self.sugurta_valyutasi or tannarx.company_currency()
		self.sugurta_valyutasi = self.sugurta_valyutasi or self.valyuta
		self.jami = self.total()

	def on_update(self):
		if not self.flags.migratsiya:
			tannarx.sync_kz_transit_costs(self)

	def on_trash(self):
		tannarx.cancel_source_costs(self.doctype, self.name)
		tannarx.release_source_ledger(self)

	def pull_from_transit(self):
		transit = frappe.db.get_value("KZ Transit", self.kz_transit, TRANSIT_FIELDS, as_dict=True)
		if not transit:
			frappe.throw(_("KZ Transit topilmadi: {0}").format(self.kz_transit))
		self.update(transit)
		self.haydovchi = tannarx.kz_driver(self)

	def xavfli_yuk(self):
		return bool(self.order and frappe.db.get_value("Order", self.order, "xavfli_yuk"))

	def snapshot_insurance(self):
		"""Sug'urta boshlang'ich qiymati — Settings'dan: faqat reys ochilganda yoki Settings'da summa
		keyin berilganda (fill_insurance), hali 0 va yuk yetib bormagan bo'lsa. Summa har reysda qo'lda
		o'zgaradi (2026-12-07) — qo'lda qo'yilgan qiymat (0 ham) qayta yozilmaydi."""
		if flt(self.sugurta_summa) or self.fakt_yetib_borgan:
			return
		settings = frappe.get_cached_doc("Logistika Settings")
		if flt(settings.get("kz_sugurta_summasi")):
			self.sugurta_summa = flt(settings.kz_sugurta_summasi)
			self.sugurta_valyutasi = settings.get("kz_sugurta_valyutasi") or self.sugurta_valyutasi

	def total(self):
		"""Jami — `valyuta`da: haydovchi + ovqat puli + sug'urta (boshqa valyutada bo'lsa kurs bilan)."""
		insurance = flt(self.sugurta_summa)
		if insurance and self.sugurta_valyutasi and self.sugurta_valyutasi != self.valyuta:
			from erpnext.setup.utils import get_exchange_rate

			insurance *= flt(get_exchange_rate(self.sugurta_valyutasi, self.valyuta, today()))
		return flt(flt(self.haydovchi_summasi) + flt(self.eski_ovqat_puli) + insurance, 2)


def get_or_create(kz_transit):
	"""KZ Transit'ning reys xarajati hujjati (yo'q bo'lsa — ochiladi, `kz_xarajat_xodimi`ga biriktiriladi)."""
	name = frappe.db.get_value(DOCTYPE, {"kz_transit": kz_transit})
	if name:
		return frappe.get_doc(DOCTYPE, name)
	doc = frappe.get_doc({"doctype": DOCTYPE, "kz_transit": kz_transit})
	doc.insert(ignore_permissions=True)
	_assign(doc)
	return doc


def _assign(doc):
	user = frappe.db.get_single_value("Logistika Settings", "kz_xarajat_xodimi")
	if not user or not frappe.db.exists("User", {"name": user, "enabled": 1}):
		return
	from frappe.desk.form.assign_to import _add

	try:  # KZ Transit'ni ochgan operatorda KRX'ga ruxsat yo'q — biriktirish tizim nomidan
		_add(
			{"assign_to": [user], "doctype": DOCTYPE, "name": doc.name, "description": _("KZ reys: haydovchi bilan kelishilgan summani kiriting")},
			ignore_permissions=True,
		)
	except Exception:
		frappe.log_error(title=f"KZ Reys Xarajati biriktirilmadi: {doc.name}")


def on_transit_update(transit):
	"""KZ Transit saqlandi — reys ma'lumoti (holat, yetib borgan sana) ko'chadi va xarajat qayta sinxronlanadi."""
	doc = get_or_create(transit.name)
	values = {f: transit.get(f) for f in TRANSIT_FIELDS}
	values["haydovchi"] = tannarx.kz_driver(transit)
	changed = {f: v for f, v in values.items() if str(doc.get(f) or "") != str(v or "")}
	if changed:
		doc.db_set(changed, update_modified=False)
	if flt(doc.jami) != doc.total():
		doc.db_set("jami", doc.total(), update_modified=False)
	tannarx.sync_kz_transit_costs(doc)


def delete_for_transit(transit_name):
	for name in frappe.get_all(DOCTYPE, filters={"kz_transit": transit_name}, pluck="name"):
		frappe.delete_doc(DOCTYPE, name, ignore_permissions=True, force=True)


def set_sales_invoice(transit_name, sales_invoice):
	"""Sotuv KZ Transit'da yuritiladi (yetkazish mantig'i) — bu yerda uning ko'zgusi."""
	frappe.db.set_value(DOCTYPE, {"kz_transit": transit_name}, "sales_invoice", sales_invoice, update_modified=False)


def _transit_for(name, for_update=False):
	doc = frappe.get_doc(DOCTYPE, name)
	doc.check_permission("write")
	return frappe.get_doc("KZ Transit", doc.kz_transit, for_update=for_update)


@frappe.whitelist()
def sotuv_malumoti(name):
	""""Sotuv" oynasi: Order Detail'lar, aktivdan xarajatga o'tadigan tannarx, valyuta."""
	return tannarx.sale_preview(_transit_for(name))


@frappe.whitelist()
def sotuv_yaratish(name, summa, sana=None):
	"""Yuk yetib borgach: summa bilan Sales Invoice + tannarx aktivdan xarajatga."""
	transit = _transit_for(name, for_update=True)
	return tannarx.create_sale(transit, flt(summa), sana or None)
