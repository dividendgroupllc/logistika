"""Ombor hujjatlari ro'yxati (2026-12-10): tushirish (Warehouse Intake) va ortish (KZ Truck Loading)
hujjatining xarajati yozilganmi — "xarajat_yozilgan" belgisi. Ro'yxatda qoralama, tasdiqlangan va
"xarajati yozilmagan" hujjatlar har xil rangda chiqadi (ro'yxat bola jadvalni ko'rmaydi)."""

import frappe

from logistika.erp_for_logistics import ombor_xizmat
from logistika.erp_for_logistics.tests import test_tannarx as base

DOCTYPES = ("Warehouse Intake", "KZ Truck Loading")


class TestOmborXarajatBelgi(base.TestTannarx):
	def flag(self, doctype, name):
		return frappe.db.get_value(doctype, name, "xarajat_yozilgan")

	def test_flag_field(self):
		for doctype in DOCTYPES:
			f = frappe.get_meta(doctype).get_field("xarajat_yozilgan")
			self.assertIsNotNone(f, doctype)
			self.assertEqual((f.fieldtype, f.read_only, f.hidden, f.allow_on_submit, f.no_copy, f.permlevel), ("Check", 1, 1, 1, 1, 0), doctype)

	def test_intake_flag_follows_costs(self):
		od = self._od(20)
		doc = self._intake([(od, 100)])
		self.assertEqual(self.flag("Warehouse Intake", doc.name), 0)
		ombor_xizmat.save_costs("Warehouse Intake", doc.name, [{"harajat_turi": self.acc.tushirish_leaf, "summa": 100}])
		self.assertEqual(self.flag("Warehouse Intake", doc.name), 1)
		ombor_xizmat.save_costs("Warehouse Intake", doc.name, [])
		self.assertEqual(self.flag("Warehouse Intake", doc.name), 0)

	def test_intake_with_costs_before_submit(self):
		od = self._od(20)
		doc = self._intake([(od, 100)], costs=50)
		self.assertEqual(self.flag("Warehouse Intake", doc.name), 1)

	def test_loading_flag_follows_costs(self):
		od = self._od(20)
		self._intake([(od, 100)])
		doc = self._loading(od, 100, base.KZ_A)
		self.assertEqual(self.flag("KZ Truck Loading", doc.name), 0)
		ombor_xizmat.save_costs("KZ Truck Loading", doc.name, [{"harajat_turi": self.acc.ombor_leaf, "summa": 40}], valyuta="USD")
		self.assertEqual(self.flag("KZ Truck Loading", doc.name), 1)

	def test_patch_backfills_old_documents(self):
		from logistika.patches.v1_1 import ombor_xarajat_belgi

		od = self._od(20)
		doc = self._intake([(od, 100)], costs=50)
		frappe.db.set_value("Warehouse Intake", doc.name, "xarajat_yozilgan", 0, update_modified=False)
		ombor_xarajat_belgi.execute()
		self.assertEqual(self.flag("Warehouse Intake", doc.name), 1)

	def test_list_colours_draft_submitted_and_missing_costs(self):
		for folder in ("warehouse_intake", "kz_truck_loading"):
			path = frappe.get_app_path("logistika", "erp_for_logistics", "doctype", folder, f"{folder}_list.js")
			js = open(path).read()
			self.assertIn("logistika.rangli.ombor_list", js, folder)
		js = open(frappe.get_app_path("logistika", "public", "js", "rangli_royxat.js")).read()
		for text in ('"xarajat_yozilgan"', "Xarajati yozilmagan", "Qoralama", "docstatus,=,1|xarajat_yozilgan,=,0"):
			self.assertIn(text, js)

	# ---------- Hujjatdagi umumiy kontragent kerak emas (2026-12-10) ----------
	def test_document_kontragent_hidden(self):
		# Kontragent — Settings'dagi xizmatlar ro'yxatidan har qatorga; hujjatdagi umumiy maydon yashirin
		# (eski hujjatlardagi qiymat ishlashda davom etadi).
		for doctype in DOCTYPES:
			self.assertEqual(frappe.get_meta(doctype).get_field("kontragent").hidden, 1, doctype)
		row = frappe.get_meta("Ombor Xarajati Item").get_field("kontragent")
		self.assertIn("Settings", row.description)

	def test_cost_dialog_without_document_kontragent(self):
		js = open(frappe.get_app_path("logistika", "public", "js", "ombor_xizmat.js")).read()
		self.assertNotIn('label: __("Kontragent (kimdan qarz)")', js)
		self.assertNotIn("kontragent: values.kontragent", js)

	def test_row_kontragent_filled_when_service_chosen(self):
		# Formada xizmat tanlanishi bilan Settings'dagi kontragent qatorga darhol qo'yiladi.
		js = open(frappe.get_app_path("logistika", "public", "js", "ombor_xizmat.js")).read()
		self.assertIn('frappe.ui.form.on("Ombor Xarajati Item"', js)
		self.assertIn("harajat_turi(frm, cdt, cdn)", js)
		self.assertIn('frappe.model.set_value(cdt, cdn, "kontragent"', js)

	def test_row_kontragent_from_settings_on_save(self):
		od = self._od(20)
		doc = self._intake([(od, 100)])
		supplier = frappe.get_all("Supplier", limit=1, pluck="name")[0]
		settings = frappe.get_doc("Logistika Settings")
		settings.set("ombor_xizmatlari", [{"qayerda": "Tushirish", "harajat_turi": self.acc.tushirish_leaf, "kontragent": supplier}])
		settings.flags.ignore_mandatory = True
		settings.save(ignore_permissions=True)
		frappe.clear_document_cache("Logistika Settings", "Logistika Settings")
		ombor_xizmat.save_costs("Warehouse Intake", doc.name, [{"harajat_turi": self.acc.tushirish_leaf, "summa": 100}])
		self.assertEqual(frappe.get_doc("Warehouse Intake", doc.name).tushirish_xarajatlari[0].kontragent, supplier)


# TestTannarx'ning o'z testlari shu yerda qayta ishlamasin.
for _name in [n for n in dir(base.TestTannarx) if n.startswith("test_")]:
	if _name not in vars(TestOmborXarajatBelgi):
		setattr(TestOmborXarajatBelgi, _name, None)
