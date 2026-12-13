"""Truck Type "Disabled" (2026-12-06): o'chirilgan fura turi tanlash ro'yxatida va avtomatik
tanlovda chiqmaydi, eski hujjatlarda qoladi."""

import frappe
from frappe.desk.search import search_link
from logistika.testing import LogistikaTestCase as FrappeTestCase

from logistika.erp_for_logistics.furalar import truck_type_for_length
from logistika.erp_for_logistics.tests.utils import make_order, setup_logistika_settings


def truck_type(name, disabled=0, **kw):
	doc = frappe.get_doc({"doctype": "Truck Type", "davlat": "China", "turi": name, "tonna": 20, "kub": 80, **kw})
	doc.insert(ignore_permissions=True, set_name=name)
	if disabled:
		doc.db_set("disabled", 1)
	return doc.name


class TestTruckTypeDisabled(FrappeTestCase):
	def setUp(self):
		frappe.db.savepoint("tt")

	def tearDown(self):
		frappe.db.rollback(save_point="tt")

	def test_disabled_type_hidden_in_link_search(self):
		on, off = truck_type("_T TT Faol"), truck_type("_T TT Ochiq", disabled=1)
		found = [r["value"] for r in search_link("Truck Type", "_T TT", filters={"davlat": "China"})]
		self.assertIn(on, found)
		self.assertNotIn(off, found)

	def test_disabled_type_not_auto_selected(self):
		truck_type("_T TT 77m", disabled=1, ichki_uzunlik=7700)
		self.assertIsNone(truck_type_for_length("77"))

	def test_existing_document_keeps_disabled_type(self):
		from logistika.erp_for_logistics.doctype.order_detail.test_order_detail import make_order_detail

		setup_logistika_settings()
		name = truck_type("_T TT Eski")
		od = make_order_detail(make_order(kliyent="_T TT Mijoz").name, xitoy_mashina_nomeri="_TTT1", truck_type=name)
		frappe.db.set_value("Truck Type", name, "disabled", 1)
		od.reload()
		od.save(ignore_permissions=True)
		self.assertEqual(od.furalar[0].truck_type, name)
