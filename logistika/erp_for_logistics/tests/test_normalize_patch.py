"""normalize_fura_raqamlari patchi (2026-12-06): raqam haydovchi kartasida va hamma hujjatda tozalanadi."""

import frappe

from logistika.erp_for_logistics.ombor_ledger import stock_rows
from logistika.erp_for_logistics.tests import test_fura_raqam as tf
from logistika.erp_for_logistics.tests import test_zavodlar as tz
from logistika.erp_for_logistics.tests.utils import ensure_supplier
from logistika.patches.v1_1 import normalize_fura_raqamlari as patch

CLEAN = "_TZV1"


class TestNormalizePatch(tf.TestFuraRaqam):
	test_plate_fix_cascades = test_other_driver_rows_untouched = test_name_change_updates_plate = None

	def _messy(self):
		self._load()
		frappe.db.set_value("Supplier", self.driver, "xitoy_mashina_nomeri", tz.PLATE)  # "_T ZV1"
		return self._counts(tz.PLATE)

	def _stock(self):
		ods = frappe.get_all("Order Detail", filters={"order": self.order2.name}, pluck="name")
		totals = {}
		for r in stock_rows(ods):
			key = (r.order, r.part_name)
			totals[key] = round(totals.get(key, 0) + r.qoldiq, 6)
		return totals

	def group(self):
		return frappe.db.get_single_value("Logistika Settings", "haydovchi_supplier_group")

	def test_patch_normalizes_driver_and_documents(self):
		before = self._messy()
		report = patch.run()
		self.assertEqual(self._counts(CLEAN), before)
		self.assertFalse(any(self._counts(tz.PLATE).values()))
		self.assertEqual(frappe.db.get_value("Supplier", self.driver, "xitoy_mashina_nomeri"), CLEAN)
		self.assertIn((self.driver, tz.PLATE, CLEAN), report["suppliers"])

	def test_patch_keeps_stock_balance(self):
		self._messy()
		before = self._stock()
		patch.run()
		self.assertEqual(self._stock(), before)

	def test_patch_idempotent(self):
		self._messy()
		patch.run()
		again = patch.run()
		self.assertEqual((again["suppliers"], again["rows"]), ([], []))

	def test_patch_clash_reported_not_applied(self):
		a = ensure_supplier("_T NPA", self.group(), plate="AS1011")
		b = ensure_supplier("_T NPB", self.group())
		frappe.db.set_value("Supplier", b, "xitoy_mashina_nomeri", "As1011")
		report = patch.run()
		self.assertEqual(frappe.db.get_value("Supplier", b, "xitoy_mashina_nomeri"), "As1011")
		self.assertEqual(frappe.db.get_value("Supplier", a, "xitoy_mashina_nomeri"), "AS1011")
		self.assertIn(b, [c[0] for c in report["clashes"]])

	def test_patch_driverless_row(self):
		from logistika.erp_for_logistics.doctype.order_detail.test_order_detail import make_declaration, make_order_detail
		from logistika.erp_for_logistics.tests import test_tannarx as base

		od = make_order_detail(self.order.name, furalar=[{"xitoy_mashina_nomeri": "_T X1/13M"}])
		make_declaration(od, base.pekin(1))
		patch.run()
		self.assertEqual(frappe.db.get_value("Order Detail Fura", {"parent": od.name}, "xitoy_mashina_nomeri"), "_TX1")
		self.assertEqual(frappe.db.get_value("Ichki Deklaratsiya", {"order_detail": od.name}, "xitoy_mashina_nomeri"), "_TX1")

	def test_similar_plates_reported(self):
		ensure_supplier("_T NPC", self.group(), plate="宁D92627")
		d = ensure_supplier("_T NPD", self.group())
		frappe.db.set_value("Supplier", d, "xitoy_mashina_nomeri", "D92627/17.5")
		self.assertIn(("D92627", "宁D92627"), patch.run()["similar"])

	def test_case_only_plate_with_rows_normalized(self):  # review: utf8mb4_unicode_ci — "As1011" = "AS1011"
		from logistika.erp_for_logistics import fura_raqam

		self._messy()
		fura_raqam.rename_plate(self.driver, tz.PLATE, "_tzv1")
		frappe.db.set_value("Supplier", self.driver, "xitoy_mashina_nomeri", "_tzv1")
		report = patch.run()
		self.assertEqual(report["clashes"], [])
		self.assertEqual(frappe.db.get_value("Supplier", self.driver, "xitoy_mashina_nomeri"), CLEAN)
		self.assertTrue(frappe.db.exists("Order Detail Fura", {"xitoy_haydovchi": self.driver, "xitoy_mashina_nomeri": CLEAN}))
		self.assertEqual(frappe.db.sql("select count(*) from `tabOrder Detail Fura` where binary xitoy_mashina_nomeri = '_tzv1'")[0][0], 0)

	def test_rename_refreshes_search_plates(self):  # review: fura_raqamlari eskirmasin
		self._messy()
		driver = frappe.get_doc("Supplier", self.driver)
		driver.xitoy_mashina_nomeri = "_TNEW1"
		driver.save(ignore_permissions=True)
		ods = frappe.get_all("Order Detail Fura", filters={"xitoy_haydovchi": self.driver}, pluck="parent")
		self.assertIn("_TNEW1", frappe.db.get_value("Order Detail", ods[0], "fura_raqamlari") or "")

	def test_existing_duplicate_card_still_editable_and_reported(self):  # review: prod — J5418 ikki kartada
		a = ensure_supplier("_T DPA", self.group(), plate="J5418X")
		b = ensure_supplier("_T DPB", self.group())
		frappe.db.set_value("Supplier", b, "xitoy_mashina_nomeri", "J5418X")
		doc = frappe.get_doc("Supplier", b)
		doc.xitoy_telefon = "+8613800138111"
		doc.save(ignore_permissions=True)  # raqam o'zgarmadi — saqlanadi
		self.assertIn(("J5418X", (a, b)), patch.run()["duplicates"])
		doc.reload()
		doc.xitoy_mashina_nomeri = "J5418X "
		doc.save(ignore_permissions=True)  # tozalangani eskisi bilan bir xil — o'zgarish emas
