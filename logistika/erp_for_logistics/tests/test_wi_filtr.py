"""2026-12-12:
1) pekin list (Ichki Deklaratsiya) import qilingach jami tonna va kub yonida jami joy (karobka/pallet/qop) soni ham chiqadi;
2) Warehouse Intake ro'yxatida tepada Order, Ombor va Xitoy fura filtrlari. Fura filtri raqam bilan ham, haydovchi
   kartasining nomi bilan ham qidiradi — oxirgi paytda raqam haydovchi (Supplier) nomiga yozilgan, fura qatorida esa
   kartadagi boshqa raqam turishi mumkin (prod: AS2159 nomli kartada J5418 raqami)."""

import frappe
from logistika.testing import LogistikaTestCase as FrappeTestCase

from logistika.erp_for_logistics.doctype.order_detail.order_detail import compute_pekin_totals
from logistika.erp_for_logistics.doctype.warehouse_intake import warehouse_intake
from logistika.erp_for_logistics.tests.utils import ensure_supplier, setup_logistika_settings

WI = "Warehouse Intake"


def _js(*parts):
	return open(frappe.get_app_path("logistika", "erp_for_logistics", *parts)).read()


class TestPekinJamiJoy(FrappeTestCase):
	def test_total_pieces_counted(self):
		doc = frappe.new_doc("Ichki Deklaratsiya")
		for boxes in (50, 40, 0):
			doc.append("pekin_list", {"part_name": "_T FAN COIL", "total_boxes": boxes, "gross_weight": 1000, "volume_cbm": 10})
		compute_pekin_totals(doc)
		self.assertEqual(doc.jami_joy, 90)
		self.assertTrue(frappe.get_meta("Ichki Deklaratsiya").get_field("jami_joy").read_only)


class TestWiFiltr(FrappeTestCase):
	def setUp(self):
		frappe.db.savepoint("wif")
		setup_logistika_settings()
		group = frappe.db.get_single_value("Logistika Settings", "haydovchi_supplier_group")
		self.card = ensure_supplier("_T WIF AS2159", group)
		frappe.db.set_value("Supplier", self.card, "xitoy_mashina_nomeri", "_TWIFJ5418")
		frappe.get_doc({"doctype": WI, "name": "_T WIF WH1", "sana": frappe.utils.today(), "fura": "_TWIFJ5418", "docstatus": 1}).db_insert()

	def tearDown(self):
		frappe.db.rollback(save_point="wif")

	def test_plate_found_by_plate_part(self):
		self.assertIn("_TWIFJ5418", warehouse_intake.fura_qidiruv("WIFJ54"))

	def test_plate_found_by_driver_card_name(self):
		self.assertIn("_TWIFJ5418", warehouse_intake.fura_qidiruv("wif as2159"))

	def test_unknown_text_finds_nothing(self):
		self.assertEqual(warehouse_intake.fura_qidiruv("_T WIF YOQ RAQAM"), [])

	def test_list_has_order_ombor_and_truck_filters(self):
		self.assertTrue(frappe.get_meta(WI).get_field("ombor").in_standard_filter)
		js = _js("doctype", "warehouse_intake", "warehouse_intake_list.js")
		self.assertIn('doctype: "Warehouse Intake Item"', js)
		self.assertIn("logistika.erp_for_logistics.doctype.warehouse_intake.warehouse_intake.fura_qidiruv", js)
		self.assertIn("get_filters_for_args", js)
