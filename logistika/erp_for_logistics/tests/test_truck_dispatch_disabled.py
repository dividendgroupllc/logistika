"""Truck Dispatch "Disabled" belgisi (2026-12-06): o'chirilgan TD faol ishlarda hisobga olinmaydi, tarixda qoladi."""

import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import today

from logistika.erp_for_logistics import kz_fura, kz_reja
from logistika.erp_for_logistics.api import truck_dispatch_driver_info, truck_options_for_order
from logistika.erp_for_logistics.doctype.order_detail.test_order_detail import make_order_detail
from logistika.erp_for_logistics.doctype.truck_dispatch.truck_dispatch import assignments, china_trucks
from logistika.erp_for_logistics.tests.test_truck_dispatch_v2 import td
from logistika.erp_for_logistics.tests.utils import make_order, setup_logistika_settings

KZ = "01KZ900"


class TestTruckDispatchDisabled(FrappeTestCase):
	def setUp(self):
		frappe.db.savepoint("td_off")
		setup_logistika_settings()
		self.order = make_order()
		self.od = make_order_detail(self.order.name, xitoy_mashina_nomeri="_T D1", taxminiy_tonna=10)
		self.td = td(self.order.name, mashina_raqami=KZ, vositachi="Ali", xitoy_furalar=[{"china_truck": "_T D1"}])

	def tearDown(self):
		frappe.db.rollback(save_point="td_off")

	def disable(self):
		self.td.reload()
		self.td.disabled = 1
		self.td.save(ignore_permissions=True)

	def test_field_exists(self):
		field = frappe.get_meta("Truck Dispatch").get_field("disabled")
		self.assertEqual((field.fieldtype, field.label), ("Check", "Disabled"))

	def test_disabled_dispatch_is_not_active(self):
		self.assertIn(KZ, assignments(self.order.name))
		self.disable()
		self.assertEqual(assignments(self.order.name), {})
		self.assertIsNone(kz_reja.dispatch_name(self.order.name, KZ))
		self.assertEqual(kz_fura.active_orders(KZ), [])
		self.assertNotIn(KZ, kz_fura.open_trucks())
		self.assertEqual(truck_options_for_order(self.order.name)["kz_trucks"], [])
		self.assertIsNone(truck_dispatch_driver_info(self.order.name, KZ))

	def test_disabled_dispatch_frees_china_truck(self):
		other = td(self.order.name, mashina_raqami="01KZ901")
		band = {r["plate"]: r for r in china_trucks(self.order.name, other.name)}["_T D1"]
		self.assertTrue(band["band"])
		self.disable()
		band = {r["plate"]: r for r in china_trucks(self.order.name, other.name)}["_T D1"]
		self.assertFalse(band["band"])

	def test_disabled_does_not_block_new_dispatch(self):
		with self.assertRaises(frappe.ValidationError):
			td(self.order.name, mashina_raqami=KZ)
		self.disable()
		new = td(self.order.name, mashina_raqami=KZ)
		self.assertEqual(kz_reja.dispatch_name(self.order.name, KZ), new.name)
		self.td.reload()
		self.td.disabled = 0
		with self.assertRaises(frappe.ValidationError):  # qayta yoqilsa — takror
			self.td.save(ignore_permissions=True)

	def test_umumiy_info_ignores_disabled(self):
		from logistika.erp_for_logistics.doctype.order_detail.order_detail import umumiy_info

		self.assertEqual([t["name"] for t in umumiy_info(self.od.name)["cards"]["kz_furalar"]], [self.td.name])
		self.disable()
		self.assertEqual(umumiy_info(self.od.name)["cards"]["kz_furalar"], [])
