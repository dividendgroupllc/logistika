# Copyright (c) 2026, sardorbek qamchibekov and contributors
# For license information, please see license.txt

from frappe.model.document import Document

from logistika.erp_for_logistics import bosqich_xabar, furalar, joy, peregruz, sana_tartibi, tannarx
from logistika.erp_for_logistics.api import assert_no_duplicate_document


class Peregruz(Document):
	def validate(self):
		assert_no_duplicate_document(self, ["order", "kz_truck"], "Bu order va KZ fura uchun Peregruz")
		sana_tartibi.peregruz(self)
		peregruz.validate_no_overissue(self)
		joy.fill_dona(self.yuklar, "fakt_transload")

	def on_submit(self):
		for plate, order_details in tannarx.peregruz_trucks(self).items():
			furalar.mark_arrived(order_details, plate, self.sana)
		peregruz.advance_status(self)
		tannarx.on_peregruz_submit(self)
		from logistika.erp_for_logistics.doctype.xitoy_eksport_hujjati.xitoy_eksport_hujjati import ensure_for_loading

		ensure_for_loading(self)  # har pekin list uchun eksport hujjati (2026-12-01)
		from logistika.erp_for_logistics import kz_fura

		kz_fura.resync_lds(self)  # qatorli LD'ga keyin ortilgan pekin list (2026-12-03)
		bosqich_xabar.on_kz_loading(self, tannarx.peregruz_measures(self))

	def on_trash(self):
		tannarx.release_source_ledger(self)

	def on_cancel(self):
		for plate, order_details in tannarx.peregruz_trucks(self).items():
			furalar.unmark_arrived(order_details, plate, self.sana, self)
		tannarx.on_source_cancel(self)
		tannarx.resync_ld_costs(self.order, self.kz_truck)
