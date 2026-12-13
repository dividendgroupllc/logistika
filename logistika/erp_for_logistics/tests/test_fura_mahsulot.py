"""Mahsulot nomi — har fura qatorida, birinchi ustun (2026-12-03); Order Detail sarlavhasidagi
"Mahsulot nomi" qatorlardan yig'iladi (hisobot, mini app, tarix shu maydonni o'qiydi)."""

import frappe
from logistika.testing import LogistikaTestCase as FrappeTestCase

from logistika.erp_for_logistics import quick_create
from logistika.erp_for_logistics.doctype.order_detail.test_order_detail import make_order_detail
from logistika.erp_for_logistics.tests.utils import make_order, setup_logistika_settings


class TestFuraMahsulot(FrappeTestCase):
	def setUp(self):
		frappe.db.savepoint("fura_mahsulot")
		setup_logistika_settings()
		self.order = make_order(kliyent="_T FM Mijoz")

	def tearDown(self):
		frappe.db.rollback(save_point="fura_mahsulot")

	def test_product_is_in_truck_row(self):
		# 2026-12-06 (spec 4.3): jadval ustunlari TZ bo'yicha; mahsulot qator formasining "Mashina" bo'limida.
		meta = frappe.get_meta("Order Detail Fura")
		names = [f.fieldname for f in meta.fields]
		self.assertLess(names.index("mahsulot_nomi"), names.index("sec_sana"))
		grid = [(f.fieldname, f.columns) for f in meta.fields if f.in_list_view]
		self.assertEqual(
			grid,
			[("xitoy_haydovchi", 2), ("truck_type", 1), ("zavoddan_chiqish_sanasi", 1), ("kelish_sanasi", 1), ("fakt_kelish_sanasi", 1),
			 ("fura_holati", 1), ("tonna", 1), ("xitoy_fura_summasi", 2)],
		)
		self.assertTrue(frappe.get_meta("Order Detail").get_field("mahsulot_nomi").read_only)

	def test_header_collects_row_products(self):
		od = make_order_detail(
			self.order.name,
			furalar=[
				{"mahsulot_nomi": "Aux", "xitoy_mashina_nomeri": "粤B10001", "xitoy_fura_telefon": "+8613800138000"},
				{"mahsulot_nomi": "Gree", "xitoy_mashina_nomeri": "粤B10002", "xitoy_fura_telefon": "+8613800138000"},
				{"mahsulot_nomi": "Aux", "xitoy_mashina_nomeri": "粤B10003", "xitoy_fura_telefon": "+8613800138000"},
			],
		)
		self.assertEqual(od.mahsulot_nomi, "Aux, Gree")

	def test_empty_row_product_from_order(self):
		frappe.db.set_value("Order", self.order.name, "mahsulot_nomi", "Midea")
		od = make_order_detail(self.order.name)
		self.assertEqual((od.furalar[0].mahsulot_nomi, od.mahsulot_nomi), ("Midea", "Midea"))

	def test_patch_copies_header_to_rows(self):
		from logistika.patches.v1_1 import fura_mahsulot

		od = make_order_detail(self.order.name)
		frappe.db.set_value("Order Detail Fura", od.furalar[0].name, "mahsulot_nomi", None)
		frappe.db.set_value("Order Detail", od.name, "mahsulot_nomi", "Eski nom")
		fura_mahsulot.execute()
		self.assertEqual(frappe.db.get_value("Order Detail Fura", od.furalar[0].name, "mahsulot_nomi"), "Eski nom")

	def test_driver_needs_only_name_and_phone(self):
		# Haydovchi nomi — mashina raqami (2026-12-03): raqam berilmasa nomning o'zi.
		name = quick_create.create_cn_supplier("粤B 40001", "+8613800138000", "haydovchi")
		self.assertEqual(frappe.db.get_value("Supplier", name, "xitoy_mashina_nomeri"), "粤B40001")  # 2026-12-06: tozalanadi
		with_plate = quick_create.create_cn_supplier("_T FM Haydovchi 2", "+8613800138001", "haydovchi", "粤B 30001")
		self.assertEqual(frappe.db.get_value("Supplier", with_plate, "xitoy_mashina_nomeri"), "粤B30001")


	def test_plate_filled_from_driver(self):
		driver = quick_create.create_cn_supplier("粤B 50001", "+8613800138002", "haydovchi")
		od = make_order_detail(self.order.name, furalar=[{"mahsulot_nomi": "Aux", "xitoy_haydovchi": driver, "xitoy_fura_telefon": "+8613800138002"}])
		self.assertEqual(od.furalar[0].xitoy_mashina_nomeri, "粤B50001")

	def test_row_needs_driver_or_plate(self):
		with self.assertRaises(frappe.ValidationError):
			make_order_detail(self.order.name, furalar=[{"mahsulot_nomi": "Aux", "xitoy_fura_telefon": "+8613800138002"}])

	def test_plate_field_is_automatic(self):
		meta = frappe.get_meta("Order Detail Fura")
		self.assertTrue(meta.get_field("xitoy_mashina_nomeri").read_only)
		self.assertFalse(meta.get_field("xitoy_mashina_nomeri").reqd)
