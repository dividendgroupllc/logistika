"""Haydovchi kartasida mashina raqami tuzatilsa (2026-12-03) — shu haydovchining fura qatorlari va
ularga bog'langan hamma hujjatlarda eski raqam yangisiga almashadi (dashboard, mini app shu nusxalardan o'qiydi)."""

import frappe

from logistika.erp_for_logistics.tests import test_ld_qatorlar as tq
from logistika.erp_for_logistics.tests import test_zavodlar as tz

NEW = "_T ZV1-YANGI"


class TestFuraRaqam(tq.LdQatorBase):
	def _counts(self, plate):
		od = self.order2.name
		ods = frappe.get_all("Order Detail", filters={"order": od}, pluck="name")
		return {
			"od_fura": frappe.db.count("Order Detail Fura", {"parent": ["in", ods], "xitoy_mashina_nomeri": plate}),
			"pekin": frappe.db.count("Ichki Deklaratsiya", {"order_detail": ["in", ods], "xitoy_mashina_nomeri": plate}),
			"ombor": frappe.db.count("Ombor Harakati", {"order": ["in", ods], "fura": plate}),
			"wi": len(frappe.db.sql(
				"""select distinct w.name from `tabWarehouse Intake` w inner join `tabWarehouse Intake Item` i on i.parent = w.name
				where w.fura = %s and i.`order` in %s""",
				(plate, tuple(ods)),
			)),
			"kz_load": frappe.db.count("KZ Load Item", {"order": ["in", ods], "china_truck": plate}),
		}

	def test_plate_fix_cascades(self):
		self._load()
		frappe.db.set_value("Supplier", self.driver, "xitoy_mashina_nomeri", tz.PLATE)
		before = self._counts(tz.PLATE)
		self.assertTrue(all(before.values()), before)
		driver = frappe.get_doc("Supplier", self.driver)
		driver.xitoy_mashina_nomeri = NEW
		driver.save(ignore_permissions=True)
		self.assertEqual(self._counts(NEW), before)
		self.assertFalse(any(self._counts(tz.PLATE).values()))

	def test_other_driver_rows_untouched(self):
		self._load()
		frappe.db.set_value("Supplier", self.driver, "xitoy_mashina_nomeri", "_T BOSHQA RAQAM")
		driver = frappe.get_doc("Supplier", self.driver)
		driver.xitoy_mashina_nomeri = NEW
		driver.save(ignore_permissions=True)  # eski raqam ("_T BOSHQA RAQAM") qatorlarda yo'q — hech narsa o'zgarmaydi
		self.assertTrue(self._counts(tz.PLATE)["od_fura"])
		self.assertFalse(self._counts(NEW)["od_fura"])

	def test_name_change_updates_plate(self):
		self._load()
		frappe.db.set_value("Supplier", self.driver, {"xitoy_mashina_nomeri": tz.PLATE, "supplier_name": tz.PLATE})
		driver = frappe.get_doc("Supplier", self.driver)
		driver.supplier_name = NEW  # haydovchi nomi — raqam: nom tuzatilsa raqam ham
		driver.save(ignore_permissions=True)
		self.assertEqual(frappe.db.get_value("Supplier", self.driver, "xitoy_mashina_nomeri"), NEW)
		self.assertTrue(self._counts(NEW)["od_fura"])


class TestKzFuraRaqam(tq.LdQatorBase):
	def test_kz_plate_fix_cascades(self):
		from logistika.erp_for_logistics import quick_create
		from logistika.erp_for_logistics.tests import test_tannarx as base

		from logistika.erp_for_logistics.tests.utils import ensure_supplier_group

		ld = self._load()
		frappe.db.set_single_value("Logistika Settings", "kz_haydovchi_supplier_group", ensure_supplier_group("_T KZ haydovchilar"))
		kz_driver = quick_create.create_kz_driver("_T KZ Haydovchi", "Alisher", "+77010000001")
		old = base.KZ_A
		frappe.db.set_value("Supplier", kz_driver, "kz_mashina_raqami", old)
		td = frappe.db.get_value("Truck Dispatch", {"order": self.order2.name, "mashina_raqami": old})
		frappe.db.set_value("Truck Dispatch", td, "haydovchi_ismi", kz_driver)
		driver = frappe.get_doc("Supplier", kz_driver)
		driver.kz_mashina_raqami = "_T 01240XLA"
		driver.save(ignore_permissions=True)
		new = "_T 01240XLA"
		self.assertEqual(frappe.db.get_value("Truck Dispatch", td, "mashina_raqami"), new)
		self.assertEqual(frappe.db.get_value("Logistic Documentation", ld.name, "kz_truck"), new)
		self.assertFalse(frappe.db.exists("KZ Truck Loading", {"kz_truck": old, "order": self.order2.name}))
		self.assertTrue(frappe.get_all("KZ Truck Loading", filters={"kz_truck": new}))
		self.assertFalse(frappe.get_all("Xitoy Eksport Fura", filters={"fura": old, "order_detail": ["like", f"{self.order2.name}%"]}))
		self.assertEqual(frappe.db.get_value("Xitoy Eksport Paketi", {"order": self.order2.name}, "kz_truck"), new)
