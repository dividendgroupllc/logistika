# Copyright (c) 2026, sardorbek qamchibekov and contributors
# For license information, please see license.txt

# Egasiz yuk (2026-12-09): omborga egasi noma'lum yuk keldi. Omborchi sana, ombor va yuklarni
# (mahsulot, soni, tonna, kameradan rasm) yozadi; zakaz oluvchi / logistika (permlevel 1) qaysi mijozniki
# ekanini belgilaydi. Yangi yozuv — ular qo'ng'iroqchasiga va "Mening ishim"ga.

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt, now_datetime

from logistika.erp_for_logistics import topshiriq

ANIQLANMAGAN, ANIQLANDI = "Egasi aniqlanmagan", "Egasi aniqlandi"
NOTIFY_ROLES = ("Zakaz oluvchi", "Xitoy Ichki Logistikasi", "Ichki logistika bo'limi")


class EgasizYuk(Document):
	def validate(self):
		self.jami_soni = flt(sum(flt(r.soni) for r in self.yuklar), 3)
		self.jami_tonna = flt(sum(flt(r.tonna) for r in self.yuklar), 3)
		if self.order and not self.kliyent:
			self.kliyent = frappe.db.get_value("Order", self.order, "kliyent")
		if self.kliyent and self.holat != ANIQLANDI:
			self.holat, self.aniqlagan, self.aniqlangan_vaqt = ANIQLANDI, frappe.session.user, now_datetime()
		elif not self.kliyent:
			self.holat, self.aniqlagan, self.aniqlangan_vaqt = ANIQLANMAGAN, None, None

	def after_insert(self):
		users = [u for role in NOTIFY_ROLES for u in topshiriq.role_users(role)]
		topshiriq.notify_users(self.doctype, self.name, users, _("Omborga egasi noma'lum yuk keldi: {0}, {1} t").format(self.ombor, flt(self.jami_tonna, 3)))
