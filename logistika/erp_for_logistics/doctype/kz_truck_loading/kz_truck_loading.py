# Copyright (c) 2026, sardorbek qamchibekov  and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document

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



@frappe.whitelist()
def pekin_listlar(name):
	"""Shu furaga ortilgan yuklarning pekin listlari (2026-12-10) — umumiy: ombor_pekin."""
	from logistika.erp_for_logistics import ombor_pekin

	return ombor_pekin.pekin_listlar("KZ Truck Loading", name)
