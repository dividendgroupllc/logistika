# Copyright (c) 2026, sardorbek qamchibekov  and contributors
# For license information, please see license.txt

import frappe
from frappe.utils import now_datetime
from frappe import _
from frappe.model.document import Document

from logistika.erp_for_logistics import sana_tartibi, tannarx
from logistika.erp_for_logistics.api import assert_no_duplicate_document
from logistika.erp_for_logistics.pipeline_status import (
	advance_order_detail_status,
	revert_order_detail_status,
	resolve_order_details_for_kz_truck,
)


# Tizim yozadigan maydonlar (sotuv) — formadan kelgan eski qiymat bazadagini o'chirib yubormasin
# (sotuvdan oldin ochilgan forma saqlansa). Pul — KZ Reys Xarajati'da (2026-12-06).
SERVER_FIELDS = ("sales_invoice", "yetkazish_je")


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
		# Adashib yetib bordi qilingan bo'lsa (2026-12-10): sana o'chirilsa — fura yana yo'lda.
		elif not self.fakt_yetib_borgan and self.holati == "Yakunlangan" and before and before.fakt_yetib_borgan:
			self.holati = "Yo'lda"

	def on_update(self):
		# Reys puli KZ Reys Xarajati'da: u yangilanadi, xarajat yetib borganda yoziladi; sotuv — o'sha formada.
		tannarx.on_kz_transit_update(self)
		# Yuk mijozga yetib borganda (fakt sana kiritilganda) shu KZ furadagi Order
		# Detail'lar "Клиент получил" bosqichiga o'tadi.
		if self.fakt_yetib_borgan:
			advance_order_detail_status(
				resolve_order_details_for_kz_truck(self.order, self.kz_truck), "Клиент получил"
			)
		elif (before := self.get_doc_before_save()) and before.fakt_yetib_borgan:
			# Sana o'chirildi (adashib bosilgan) — "Клиент получил" yana "В пути к доставке".
			revert_order_detail_status(
				resolve_order_details_for_kz_truck(self.order, self.kz_truck), "Клиент получил", "В пути к доставке"
			)

	def on_trash(self):
		from logistika.erp_for_logistics.doctype.kz_reys_xarajati import kz_reys_xarajati

		tannarx.undo_delivery(self)
		kz_reys_xarajati.delete_for_transit(self.name)
		tannarx.cancel_source_costs(self.doctype, self.name)  # eski (2026-12-06 dan oldingi) yozuvlar
		tannarx.release_source_ledger(self)


@frappe.whitelist()
def yolga_chiqdi(name):
	"""Fura jo'nadi: holat "Yo'lda", mijozda "Yo'lda (KZ)" bosqichi, Traccar'dan joylashuv
	darhol bir marta (keyin kunlik). 2026-12-06: LD yakunlanmagan bo'lsa ham jo'naydi —
	javobda `ld_yakunlangan` (forma ogohlantiradi, ish stolida "LD yakunlanmagan" ro'yxati)."""
	doc = frappe.get_doc("KZ Transit", name, for_update=True)
	doc.check_permission("write")
	return depart(doc)


def depart(doc):
	"""Jo'natish (huquqni chaqiruvchi tekshiradi): KZ Transit tugmasi va KZ Truck Loading'dagi tugma (2026-12-12)."""
	if doc.holati != "Jo'nashga tayyor":
		frappe.throw(_("Fura allaqachon yo'lga chiqqan"))
	from logistika.erp_for_logistics import ld_order

	ld_done = bool(ld_order.names(doc.order, doc.kz_truck, {"status": "Yakunlandi"}))  # LD `orderlar`ida bo'lsa ham
	doc.holati = "Yo'lda"
	doc.yolga_chiqqan_vaqt = now_datetime()
	doc.flags.departure = True
	doc.save(ignore_permissions=True)
	advance_order_detail_status(resolve_order_details_for_kz_truck(doc.order, doc.kz_truck), "В пути к доставке")
	from logistika.erp_for_logistics import kz_gps_tracking

	# GPS xatosi (Traccar sozlanmagan / qurilma offline) jo'nashni bekor qilmaydi va xato oynasi
	# chiqarmaydi — frappe.throw xabari message_log'dan olib tashlanadi; forma o'zi ogohlantiradi.
	messages = list(frappe.local.message_log or [])
	try:
		gps = bool(kz_gps_tracking.refresh_today(doc.name))
	except Exception:
		frappe.local.message_log = messages
		frappe.log_error(title=f"Yo'lga chiqdi: GPS olinmadi ({doc.name})")
		gps = False
	return {"holati": doc.holati, "gps": gps, "ld_yakunlangan": ld_done}


SUGURTA_ROLES = ("Ichki logistika bo'limi", "Tashqi logistika bo'limi", "System Manager")


@frappe.whitelist()
def sugurta_hujjat_yuklash(name, file_url):
	"""KZ sug'urta hujjati (2026-12-06): Ichki logistika KZ Transit'ni faqat o'qiydi — shu tugma bilan
	faqat `sugurta_hujjat` yoziladi va fayl hujjatga biriktiriladi."""
	if not set(SUGURTA_ROLES) & set(frappe.get_roles()):
		raise frappe.PermissionError(_("Sug'urta hujjatini faqat logistika bo'limi yuklaydi"))
	doc = frappe.get_doc("KZ Transit", name)
	doc.check_permission("read")
	if not file_url:
		frappe.throw(_("Faylni tanlang"))
	# Faqat foydalanuvchining o'zi yuklagan, hali hech qayerga biriktirilmagan (yoki shu KZ Transit'dagi) fayl —
	# boshqa hujjatning maxfiy faylini URL orqali "olib qo'yib" bo'lmasin.
	files = frappe.get_all(
		"File", filters={"file_url": file_url, "owner": frappe.session.user}, fields=["name", "attached_to_doctype", "attached_to_name"], order_by="creation desc"
	)
	file = next((f for f in files if not f.attached_to_name or (f.attached_to_doctype, f.attached_to_name) == ("KZ Transit", doc.name)), None)
	if not file:
		raise frappe.PermissionError(_("Faylni shu tugma orqali qayta yuklang"))
	if file.attached_to_name != doc.name:
		frappe.db.set_value("File", file.name, {"attached_to_doctype": "KZ Transit", "attached_to_name": doc.name, "attached_to_field": "sugurta_hujjat"})
	doc.db_set("sugurta_hujjat", file_url, notify=True)
	return file_url
