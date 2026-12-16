# Copyright (c) 2026, sardorbek qamchibekov  and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document

from logistika.erp_for_logistics import bosqich_xabar, furalar, joy, kz_fura, kz_reja, ombor_ledger, ombor_tarozi, ombor_xizmat, sana_tartibi, tannarx, xodimlar
from logistika.erp_for_logistics import xarajat_guruhlari as xg
from logistika.erp_for_logistics.doctype.xitoy_eksport_hujjati import xitoy_eksport_hujjati


class KZTruckLoading(Document):
	def _validate_links(self):
		# 2026-12-12 (prod KZL-2026-00041): bekor qilingan ortish Amend qilinsa, nusxada bekor qilingan reja havolasi
		# qoladi va Frappe validate'dan oldin "Cannot link cancelled document" beradi — havola tashlanadi,
		# validate amaldagi rejani (amend) o'zi qo'yadi.
		if self.ortish_rejasi and frappe.db.get_value("KZ Ortish Rejasi", self.ortish_rejasi, "docstatus") == 2:
			self.ortish_rejasi = None
		super()._validate_links()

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

	def on_update(self):
		# 2026-12-16: Truck Dispatch "Omborga kirish sanasi" — fura tortilganda / ortish tasdiqlanganda (submit ham on_update).
		kz_reja.fill_td_arrival(self)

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

	def onload(self):
		# "Yo'lga chiqdi" tugmasi (2026-12-12): furadagi har mijozning KZ Transit holati.
		if self.docstatus == 1 and self.kz_truck:
			self.set_onload("kz_transit", _transits(self))


def _transits(doc):
	return frappe.get_all(
		TR, filters={"kz_truck": doc.kz_truck, "order": ["in", kz_fura.orders_of_rows(doc) or [""]], "docstatus": ["<", 2]},
		fields=["name", "order", "holati"], order_by="creation asc",
	)


TR = "KZ Transit"
READY = "Jo'nashga tayyor"


@frappe.whitelist()
def yolga_chiqdi(name):
	"""KZ fura ortildi va jo'nadi (2026-12-12) — KZ Transit'dagi "Yo'lga chiqdi" bilan bir xil, furadagi har
	mijoz (Order) uchun; KZ Transit hali ochilmagan bo'lsa ochiladi. Omborchi (ortishni tasdiqlaydigan) yoki
	KZ Transit'ni yurituvchi bosadi."""
	from logistika.erp_for_logistics.doctype.kz_transit import kz_transit

	doc = frappe.get_doc("KZ Truck Loading", name)
	if not (frappe.has_permission(doc.doctype, "submit", doc=doc) or frappe.has_permission(TR, "write")):
		raise frappe.PermissionError(_("Furani yo'lga chiqarishga ruxsat yo'q"))
	if doc.docstatus != 1 or not doc.kz_truck:
		frappe.throw(_("Avval KZ fura ortilishini tasdiqlang (Submit)"))
	existing = {t.order: t for t in _transits(doc)}
	names, gps, ld_done = [], False, True
	for order in kz_fura.orders_of_rows(doc):
		t = existing.get(order)
		if t and t.holati != READY:
			continue
		tr = frappe.get_doc(TR, t.name, for_update=True) if t else frappe.get_doc(
			{"doctype": TR, "sana": frappe.utils.today(), "order": order, "kz_truck": doc.kz_truck}
		).insert(ignore_permissions=True)
		res = kz_transit.depart(tr)
		names.append(tr.name)
		gps = gps or res["gps"]
		ld_done = ld_done and res["ld_yakunlangan"]
	if not names:
		frappe.throw(_("Fura allaqachon yo'lga chiqqan"))
	return {"transits": names, "gps": gps, "ld_yakunlangan": ld_done}



@frappe.whitelist()
def pekin_listlar(name):
	"""Shu furaga ortilgan yuklarning pekin listlari (2026-12-10) — umumiy: ombor_pekin."""
	from logistika.erp_for_logistics import ombor_pekin

	return ombor_pekin.pekin_listlar("KZ Truck Loading", name)
