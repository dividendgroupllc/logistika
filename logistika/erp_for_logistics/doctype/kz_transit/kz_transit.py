# Copyright (c) 2026, sardorbek qamchibekov  and contributors
# For license information, please see license.txt

import frappe
from frappe.utils import flt, now_datetime
from frappe import _
from frappe.model.document import Document

from logistika.erp_for_logistics import sana_tartibi, tannarx
from logistika.erp_for_logistics.api import assert_no_duplicate_document
from logistika.erp_for_logistics.pipeline_status import (
	advance_order_detail_status,
	resolve_order_details_for_kz_truck,
)


# Tizim yozadigan maydonlar (sotuv, tannarx JE) — formadan kelgan eski qiymat bazadagini
# o'chirib yubormasin (sotuvdan oldin ochilgan forma saqlansa).
SERVER_FIELDS = ("sales_invoice", "yetkazish_je", "tannarx_je")


class KZTransit(Document):
	def validate(self):
		if not self.is_new():
			self.update(frappe.db.get_value(self.doctype, self.name, SERVER_FIELDS, as_dict=True) or {})
		assert_no_duplicate_document(self, ["order", "kz_truck"], "Bu order va fura uchun KZ Transit")
		sana_tartibi.kz_transit(self)
		# Holat qo'lda o'zgarmaydi: "Yo'lga chiqdi" tugmasi → "Yo'lda", yetib borgan sana → "Yakunlangan".
		before = self.get_doc_before_save()
		if self.holati == "Yo'lda" and (before.holati if before else None) != "Yo'lda" and not self.flags.departure:
			frappe.throw(_("\"Yo'lda\" holati faqat \"Yo'lga chiqdi\" tugmasi orqali qo'yiladi"))
		if self.fakt_yetib_borgan and self.holati == "Yo'lda":
			self.holati = "Yakunlangan"

	def on_update(self):
		# Tannarx: KZ xarajatlari aktivga; COGS + Sales Invoice — "Sotuv" tugmasida (sotuv_yaratish).
		tannarx.on_kz_transit_update(self)
		# Yuk mijozga yetib borganda (fakt sana kiritilganda) shu KZ furadagi Order
		# Detail'lar "Клиент получил" bosqichiga o'tadi.
		if self.fakt_yetib_borgan:
			advance_order_detail_status(
				resolve_order_details_for_kz_truck(self.order, self.kz_truck), "Клиент получил"
			)

	def on_trash(self):
		tannarx.undo_delivery(self)
		tannarx.cancel_source_costs(self.doctype, self.name)
		tannarx.release_source_ledger(self)


@frappe.whitelist()
def yolga_chiqdi(name):
	"""Fura jo'nadi: holat "Yo'lda", mijozda "Yo'lda (KZ)" bosqichi, Traccar'dan joylashuv
	darhol bir marta (keyin kunlik). 2026-12-06: LD yakunlanmagan bo'lsa ham jo'naydi —
	javobda `ld_yakunlangan` (forma ogohlantiradi, ish stolida "LD yakunlanmagan" ro'yxati)."""
	doc = frappe.get_doc("KZ Transit", name, for_update=True)
	doc.check_permission("write")
	if doc.holati != "Jo'nashga tayyor":
		frappe.throw(_("Fura allaqachon yo'lga chiqqan"))
	ld_done = bool(frappe.db.exists("Logistic Documentation", {"order": doc.order, "kz_truck": doc.kz_truck, "status": "Yakunlandi"}))
	doc.holati = "Yo'lda"
	doc.yolga_chiqqan_vaqt = now_datetime()
	doc.flags.departure = True
	doc.save()
	advance_order_detail_status(resolve_order_details_for_kz_truck(doc.order, doc.kz_truck), "В пути к доставке")
	from logistika.erp_for_logistics import kz_gps_tracking

	# GPS xatosi (Traccar sozlanmagan / qurilma offline) jo'nashni bekor qilmaydi va xato oynasi
	# chiqarmaydi — frappe.throw xabari message_log'dan olib tashlanadi; forma o'zi ogohlantiradi.
	messages = list(frappe.local.message_log or [])
	try:
		gps = bool(kz_gps_tracking.refresh_gps_for_kz_transit(doc.name))
	except Exception:
		frappe.local.message_log = messages
		frappe.log_error(title=f"Yo'lga chiqdi: GPS olinmadi ({doc.name})")
		gps = False
	return {"holati": doc.holati, "gps": gps, "ld_yakunlangan": ld_done}


@frappe.whitelist()
def sotuv_malumoti(name):
	""""Sotuv" oynasi: Order Detail'lar, aktivdan xarajatga o'tadigan tannarx, valyuta."""
	doc = frappe.get_doc("KZ Transit", name)
	doc.check_permission("write")
	return tannarx.sale_preview(doc)


@frappe.whitelist()
def sotuv_yaratish(name, summa, sana=None):
	"""Yuk yetib borgach: summa bilan Sales Invoice + tannarx aktivdan xarajatga (2026-12-04)."""
	doc = frappe.get_doc("KZ Transit", name, for_update=True)
	doc.check_permission("write")
	return tannarx.create_sale(doc, flt(summa), sana or None)
