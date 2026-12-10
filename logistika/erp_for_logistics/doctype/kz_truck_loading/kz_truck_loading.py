# Copyright (c) 2026, sardorbek qamchibekov  and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt

from logistika.erp_for_logistics import bosqich_xabar, furalar, joy, kz_fura, kz_reja, ombor_ledger, ombor_tarozi, ombor_xizmat, sana_tartibi, tannarx, xodimlar
from logistika.erp_for_logistics import xarajat_guruhlari as xg
from logistika.erp_for_logistics.doctype.xitoy_eksport_hujjati import xitoy_eksport_hujjati


class KZTruckLoading(Document):
	def before_validate(self):
		xodimlar.fill_employee(self, "masul_xodim")

	def validate(self):
		# 2026-12-01: bitta KZ furada bir nechta mijoz — Order'lar qatorlardan (kz_fura).
		orders = kz_fura.set_header_order(self)
		kz_fura.assert_no_overlap(self, _("Bu Order + KZ fura uchun yuklash hujjati"))
		self.set_ombor()
		# 2026-11-30: ofis rejasi (KZ Ortish Rejasi) — bo'lsa bog'lanadi.
		self.ortish_rejasi = kz_reja.active_plan_for(self.kz_truck, orders)
		ombor_xizmat.apply_defaults(self)
		self.validate_costs()
		ombor_ledger.validate_no_overissue(self)
		sana_tartibi.kz_truck_loading(self)
		ombor_tarozi.validate_loading(self)
		joy.fill_dona(self.yuklar, "fakt_ortilgan")
		kz_fura.sync_gps(self)

	def set_ombor(self):
		"""Ombor — yuklarning Order Detail'idan (2026-11-25): yuk o'sha ombordan ortiladi."""
		ods = {row.order for row in self.yuklar if row.order}
		omborlar = {o for o in (frappe.db.get_value("Order Detail", od, "ombor") for od in ods) if o}
		if len(omborlar) > 1:
			frappe.throw(
				_("Yuklar har xil omborlarda: {0} — bitta KZ yuklash bitta ombordan. Xitoy furani tanlab torting.").format(
					", ".join(sorted(omborlar))
				)
			)
		if omborlar:
			self.ombor = omborlar.pop()

	def validate_costs(self):
		for row in self.get("yuklash_xarajatlari") or []:
			if row.harajat_turi:
				xg.assert_in_group(row.harajat_turi, "ortish")
		ombor_xizmat.set_cost_flag(self)

	def before_update_after_submit(self):
		# Xarajatni Xitoy ichki logistikasi submitdan keyin kiritadi (2026-11-30).
		self.validate_costs()

	def on_update_after_submit(self):
		kz_fura.sync_gps(self)
		tannarx.sync_ombor_costs(self)

	def on_submit(self):
		ombor_ledger.sync_kz_truck_loading_ledger(self)
		ombor_ledger.advance_kz_truck_loading_status(self)
		tannarx.on_kz_truck_loading_submit(self)
		kz_reja.on_loading_submit(self)
		kz_fura.ensure_lds(self)
		xitoy_eksport_hujjati.ensure_for_loading(self)  # har pekin list uchun (2026-12-01)
		bosqich_xabar.on_kz_loading(self)
		furalar.refresh_holat([r.order for r in self.yuklar])

	def on_cancel(self):
		kz_reja.on_loading_cancel(self)
		tannarx.on_source_cancel(self)
		ombor_ledger.delete_ledger_for_document(self.doctype, self.name)
		for order in kz_fura.orders_of_rows(self):
			tannarx.resync_ld_costs(order, self.kz_truck)
		furalar.refresh_holat([r.order for r in self.yuklar])

	def on_trash(self):
		ombor_ledger.delete_ledger_for_document(self.doctype, self.name)
		tannarx.release_source_ledger(self)


PEKIN_FIELDS = ("part_name", "quantity", "total_boxes", "qadoq_turi", "net_weight", "gross_weight", "volume_cbm")


@frappe.whitelist()
def pekin_listlar(name):
	"""Shu furaga ortilgan yuklarning pekin listlari (2026-12-10) — formada ko'rinib turishi uchun. Faqat
	ombor xarajatini ko'radiganlarga (permlevel 1; prod'da wanhuy), omborchiga emas. Ular Ichki
	Deklaratsiya'ni o'qiy olmaydi — qatorlar shu yerdan beriladi; `ochish` — hujjatni ocha oladimi."""
	doc = frappe.get_doc("KZ Truck Loading", name)
	doc.check_permission("read")
	if 1 not in doc.get_permlevel_access("read"):
		raise frappe.PermissionError(_("Pekin listlarni ko'rish huquqingiz yo'q"))
	names, pairs = [], []
	for row in doc.yuklar:
		if row.ichki_deklaratsiya:
			names.append(row.ichki_deklaratsiya)
		elif row.order and row.china_truck:
			pairs.append((row.order, row.china_truck))
	for od, plate in dict.fromkeys(pairs):
		names += frappe.get_all("Ichki Deklaratsiya", filters={"order_detail": od, "xitoy_mashina_nomeri": plate}, pluck="name")
	ochish = bool(frappe.has_permission("Ichki Deklaratsiya", "read"))
	result = []
	for decl in dict.fromkeys(names):
		d = frappe.db.get_value(
			"Ichki Deklaratsiya",
			decl,
			["name", "order_detail", "xitoy_mashina_nomeri", "xitoy_postavshik", "pekin_raqami", "jami_tonna", "jami_kub", "creation"],
			as_dict=True,
		)
		if not d:
			continue
		result.append(
			{
				"name": d.name,
				"order_detail": d.order_detail,
				"fura": d.xitoy_mashina_nomeri,
				"zavod": d.xitoy_postavshik,
				"raqam": d.pekin_raqami or "",
				"tonna": flt(d.jami_tonna, 3),
				"kub": flt(d.jami_kub, 3),
				"vaqt": d.creation,
				"ochish": ochish,
				"qatorlar": frappe.get_all(
					"Internal Logistics Item",
					filters={"parenttype": "Ichki Deklaratsiya", "parent": d.name},
					fields=list(PEKIN_FIELDS),
					order_by="idx asc",
				),
			}
		)
	return result
