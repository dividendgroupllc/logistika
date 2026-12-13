"""2026-12-12: KZ ortish rejasi va Warehouse Intake pastida jami joy (shtuk — karobka/pallet/qop) soni;
Warehouse Intake'da shu fura yuki nechta paddonda (pallet) turgani yoziladigan joy — formada ham, omborchi telefonida ham."""

import frappe
from logistika.testing import LogistikaTestCase as FrappeTestCase

from logistika.erp_for_logistics import kz_reja, ombor_tarozi, omborchi


def _js(*parts):
	return open(frappe.get_app_path("logistika", "erp_for_logistics", *parts)).read()


class TestJamiJoy(FrappeTestCase):
	def test_plan_total_pieces(self):
		doc = frappe.new_doc("KZ Ortish Rejasi")
		for qty in (50, 40):
			doc.append("yuklar", {"part_name": "_T", "mavjud": 100, "reja_miqdor": qty, "mavjud_tonna": 10, "mavjud_kub": 20})
		kz_reja._validate_rows(doc)
		self.assertEqual(doc.jami_joy, 90)
		self.assertTrue(frappe.get_meta("KZ Ortish Rejasi").get_field("jami_joy").read_only)
		self.assertIn('frm.set_value("jami_joy"', _js("doctype", "kz_ortish_rejasi", "kz_ortish_rejasi.js"))

	def test_intake_total_pieces(self):
		doc = frappe.new_doc("Warehouse Intake")
		for qty, fakt in ((50, 48), (40, 40)):
			doc.append("items", {"part_name": "_T", "quantity": qty, "fakt_qty": fakt, "net_weight": 1000, "volume_cbm": 5})
		ombor_tarozi.validate_intake(doc)
		self.assertEqual(doc.jami_joy, 88)  # tushirilgan (fakt)
		self.assertTrue(frappe.get_meta("Warehouse Intake").get_field("jami_joy").read_only)
		self.assertIn('frm.set_value("jami_joy"', _js("doctype", "warehouse_intake", "warehouse_intake.js"))

	def test_pekin_total_pieces_dona(self):
		"""Ichki deklaratsiya (pekin list): jami joy (karobka) yonida jami dona (shtuk) — "Dona (hujjat uchun)" yig'indisi."""
		from logistika.erp_for_logistics.doctype.order_detail.order_detail import compute_pekin_totals

		doc = frappe.new_doc("Ichki Deklaratsiya")
		for qty, boxes in ((500, 50), (320, 40)):
			doc.append("pekin_list", {"part_name": "_T", "quantity": qty, "total_boxes": boxes, "gross_weight": 100})
		compute_pekin_totals(doc)
		self.assertEqual((doc.jami_dona, doc.jami_joy), (820, 90))
		self.assertTrue(frappe.get_meta("Ichki Deklaratsiya").get_field("jami_dona").read_only)

	def test_intake_pallet_count_field(self):
		f = frappe.get_meta("Warehouse Intake").get_field("paddon_soni")
		self.assertEqual((f.fieldtype, f.read_only), ("Int", 0))
		self.assertIn("paddon_soni", omborchi.EDIT["Warehouse Intake"][0])
		self.assertIn('count: "paddon_soni"', _js("page", "omborchi_telefon", "omborchi_telefon.js"))

	def test_kz_loading_total_pieces(self):
		"""KZ Truck Loading (2026-12-12): pastdagi "Jami"da ortilgan joy (shtuk) yig'indisi — tonna/kub yonida."""
		doc = frappe.new_doc("KZ Truck Loading")
		for fakt in (30, 12):
			doc.append("yuklar", {"part_name": "_T", "fakt_ortilgan": fakt, "quantity": 50, "net_weight": 1000, "volume_cbm": 5})
		ombor_tarozi.validate_loading(doc)
		self.assertEqual(doc.jami_joy, 42)
		f = frappe.get_meta("KZ Truck Loading").get_field("jami_joy")
		self.assertTrue(f.read_only)
		self.assertIn('frm.set_value("jami_joy"', _js("doctype", "kz_truck_loading", "kz_truck_loading.js"))
