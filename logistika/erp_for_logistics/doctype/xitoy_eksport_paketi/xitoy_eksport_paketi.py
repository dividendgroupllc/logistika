# Copyright (c) 2026, sardorbek qamchibekov and contributors
# For license information, please see license.txt

# Xitoy Eksport Paketi (2026-12-03): Order + KZ fura bo'yicha bitta — shu furaga ortilgan har pekin
# list (zavod) Xitoy eksport hujjati bitta qator. Qatorlarni tizim yozadi (xeh_paket), amallar
# qator XEH'ida bajariladi (formadagi jadval tugmalari).

import frappe
from frappe import _
from frappe.model.document import Document


class XitoyEksportPaketi(Document):
	def validate(self):
		other = frappe.db.get_value(self.doctype, {"order": self.order, "kz_truck": self.kz_truck, "name": ["!=", self.name or ""]})
		if other:
			frappe.throw(_("Bu Order va KZ fura uchun eksport paketi allaqachon bor: {0}").format(other), frappe.DuplicateEntryError)
		if not self.flags.from_system and not self.is_new():
			before = self.get_doc_before_save()
			key = lambda d: [(r.xitoy_eksport_hujjati, r.status) for r in d.get("qatorlar") or []]  # noqa: E731
			if before and (key(self) != key(before) or (self.order, self.kz_truck) != (before.order, before.kz_truck)):
				frappe.throw(_("Paket qatorlarini tizim yozadi"))
