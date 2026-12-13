"""Order Detail sarlavhasi va fura raqami bo'yicha qidiruv (2026-12-06, spec 2.1, 2.3)."""

import frappe
from logistika.testing import LogistikaTestCase as FrappeTestCase

from logistika.erp_for_logistics.doctype.order_detail.test_order_detail import make_order_detail
from logistika.erp_for_logistics.tests.utils import make_order, setup_logistika_settings


class TestOrderDetailSarlavha(FrappeTestCase):
	def setUp(self):
		frappe.db.savepoint("sarlavha")
		setup_logistika_settings()
		self.order = make_order()
		self.od = make_order_detail(self.order.name, furalar=[{"xitoy_mashina_nomeri": "粤BS1"}, {"xitoy_mashina_nomeri": "粤BS2"}])

	def tearDown(self):
		frappe.db.rollback(save_point="sarlavha")

	def test_title_and_plates(self):
		self.assertEqual(self.od.title, f"{self.order.name} · _T Mijoz · 2 fura")
		self.assertEqual(self.od.fura_raqamlari, "粤BS1, 粤BS2")

	def test_search_by_plate(self):
		from frappe.desk.search import search_widget

		names = [r[0] for r in search_widget("Order Detail", "粤BS2", page_length=50, as_dict=False)]
		self.assertIn(self.od.name, names)

	def test_meta(self):
		meta = frappe.get_meta("Order Detail")
		self.assertEqual(meta.title_field, "title")
		self.assertTrue(meta.show_title_field_in_link)
		self.assertTrue(frappe.get_meta("Order Detail Fura").get_field("fakt_kelish_sanasi").search_index)

	def test_backfill_patch(self):
		from logistika.patches.v1_1 import order_detail_sarlavha

		frappe.db.set_value("Order Detail", self.od.name, {"title": None, "fura_raqamlari": None}, update_modified=False)
		order_detail_sarlavha.execute()
		self.assertEqual(frappe.db.get_value("Order Detail", self.od.name, "fura_raqamlari"), "粤BS1, 粤BS2")
		self.assertTrue(frappe.db.get_value("Order Detail", self.od.name, "title").endswith("· 2 fura"))

	def test_title_not_in_user_language(self):  # review: saqlanadigan ma'lumot tarjima qilinmaydi
		frappe.local.lang = "ru"
		try:
			od = make_order_detail(self.order.name, furalar=[{"xitoy_mashina_nomeri": "粤BS3"}])
		finally:
			frappe.local.lang = "en"
		self.assertTrue(od.title.endswith("· 1 fura"), od.title)

	def test_long_title_truncated(self):
		frappe.db.set_value("Customer", "_T Mijoz", "customer_name", "X" * 135)
		self.od.save(ignore_permissions=True)
		self.assertLessEqual(len(self.od.title), 140)
