# Copyright (c) 2026, sardorbek qamchibekov  and Contributors
# See license.txt

import frappe
from logistika.testing import LogistikaTestCase as FrappeTestCase
from frappe.utils import today

from logistika.erp_for_logistics.tests.test_3d_reja import truck_type
from logistika.erp_for_logistics.tests.utils import ensure_truck_type, make_order


class TestTruckDispatch(FrappeTestCase):
	"""2026-12-07: KZ fura biriktirilganda faqat KZ Truck Type'lari (Xitoy turlari — Order Detail'da)."""

	def setUp(self):
		frappe.db.savepoint("td")
		self.order = make_order(kliyent="_T TD Mijoz")

	def tearDown(self):
		frappe.db.rollback(save_point="td")

	def dispatch(self, tt, plate="_T TD01"):
		return frappe.get_doc(
			{"doctype": "Truck Dispatch", "hujjat_sanasi": today(), "order": self.order.name, "mashina_raqami": plate, "truck_type": tt}
		).insert(ignore_permissions=True)

	def test_china_truck_type_rejected(self):
		with self.assertRaises(frappe.ValidationError):
			self.dispatch(ensure_truck_type())

	def test_kz_truck_type_accepted(self):
		self.assertEqual(self.dispatch(truck_type("_T KZ TD")).truck_type, "_T KZ TD")

	def test_old_dispatch_with_china_type_still_saves(self):  # prod'da eski TD'larda "Tral" (China) bor
		doc = self.dispatch(truck_type("_T KZ TD"))
		frappe.db.set_value("Truck Dispatch", doc.name, "truck_type", ensure_truck_type())
		doc = frappe.get_doc("Truck Dispatch", doc.name)
		doc.save(ignore_permissions=True)

	def test_form_filters_kz_types(self):
		js = open(frappe.get_app_path("logistika", "erp_for_logistics", "doctype", "truck_dispatch", "truck_dispatch.js")).read()
		self.assertIn('frm.set_query("truck_type", () => ({ filters: { davlat: "KZ" } }));', js)
