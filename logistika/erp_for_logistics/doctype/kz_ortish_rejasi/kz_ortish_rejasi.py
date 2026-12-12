# Copyright (c) 2026, sardorbek qamchibekov and contributors
# For license information, please see license.txt

# KZ Ortish Rejasi — ofis KZ furaga ortiladigan yukni belgilaydi (mantiq: kz_reja.py).

import frappe
from frappe import _
from frappe.model.document import Document

from logistika.erp_for_logistics import kz_reja


class KZOrtishRejasi(Document):
	def onload(self):
		self.set_onload("yetkazish_yoq", kz_reja.missing_destination(self))

	def validate(self):
		kz_reja.validate_plan(self)

	def on_update(self):
		kz_reja.on_plan_update(self)

	def before_submit(self):
		kz_reja.before_submit(self)

	def on_submit(self):
		self.db_set("holat", kz_reja.REJA)

	def on_cancel(self):
		if self.kz_truck_loading and frappe.db.get_value("KZ Truck Loading", self.kz_truck_loading, "docstatus") == 1:
			frappe.throw(_("Reja bo'yicha ortilgan ({0}) — avval KZ Truck Loading'ni bekor qiling").format(self.kz_truck_loading))
		kz_reja.release_dispatches(self)
