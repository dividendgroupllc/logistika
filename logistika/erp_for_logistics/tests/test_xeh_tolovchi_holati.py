"""Xitoy Eksport Hujjati: "To'lov kutilmoqda" → "To'lovchi tanlanmoqda" (2026-12-08). 2026-12-01 dan
to'lov cheki va buxgalter tasdig'i yo'q — broker hujjatni yuklagach navbat ichki logistikada
("Kim to'laydi?"). Eski nom brokerni ham, ichki logistikani ham chalg'itardi."""

import frappe
from logistika.testing import LogistikaTestCase as FrappeTestCase

OLD, NEW = "To'lov kutilmoqda", "To'lovchi tanlanmoqda"


def _js(*path):
	return open(frappe.get_app_path("logistika", "erp_for_logistics", *path)).read()


class TestXehTolovchiHolati(FrappeTestCase):
	def setUp(self):
		frappe.db.savepoint("xeh_tolovchi")

	def tearDown(self):
		frappe.db.rollback(save_point="xeh_tolovchi")

	def test_status_renamed(self):
		from logistika.erp_for_logistics.doctype.xitoy_eksport_hujjati import xitoy_eksport_hujjati as xeh

		options = frappe.get_meta("Xitoy Eksport Hujjati").get_field("status").options.split("\n")
		self.assertIn(NEW, options)
		self.assertNotIn(OLD, options)
		self.assertEqual(xeh.TOLOV, NEW)

	def test_patch_moves_old_status(self):
		from logistika.patches.v1_1 import xeh_tolovchi_holati

		frappe.get_doc({"doctype": "Xitoy Eksport Hujjati", "name": "_T XEH TOL", "status": OLD}).db_insert()
		frappe.get_doc(
			{"doctype": "Xitoy Eksport Paketi", "name": "_T XEP TOL"}
		).db_insert()
		frappe.db.sql("insert into `tabXitoy Eksport Paketi Qator` (name, parent, parenttype, parentfield, xitoy_eksport_hujjati, status) values ('_t_xep_tol_q', '_T XEP TOL', 'Xitoy Eksport Paketi', 'qatorlar', '_T XEH TOL', %s)", OLD)
		xeh_tolovchi_holati.execute()
		self.assertEqual(frappe.db.get_value("Xitoy Eksport Hujjati", "_T XEH TOL", "status"), NEW)
		self.assertEqual(frappe.db.get_value("Xitoy Eksport Paketi Qator", "_t_xep_tol_q", "status"), NEW)
		self.assertIn("logistika.patches.v1_1.xeh_tolovchi_holati", open(frappe.get_app_path("logistika", "patches.txt")).read())

	def test_broker_told_his_part_is_done(self):
		js = _js("doctype", "xitoy_eksport_hujjati", "xitoy_eksport_hujjati.js")
		self.assertIn("Sizning qismingiz tugadi", js)
		self.assertNotIn(OLD, js)

	def test_no_stale_accountant_wording(self):
		description = frappe.get_meta("Xitoy Eksport Hujjati").get_field("eksport_hujjat").description
		self.assertNotIn("buxgalter", description)

	def test_old_name_gone_from_code(self):
		for path in (
			("doctype", "xitoy_eksport_hujjati", "xitoy_eksport_hujjati_list.js"),
			("doctype", "xitoy_eksport_paketi", "xitoy_eksport_paketi.js"),
			("ish_stoli.py",),
			("boshqaruv.py",),
		):
			self.assertNotIn(OLD, _js(*path), path)
