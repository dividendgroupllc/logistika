"""Pekin list: joy (qadoq) soni majburiy, qadoq turi; Kimi joy va qadoq turini o'qiydi (2026-12-05)."""

import frappe
from logistika.testing import LogistikaTestCase as FrappeTestCase

from logistika.erp_for_logistics import pekin_list_import as pli
from logistika.erp_for_logistics.doctype.order_detail.test_order_detail import make_declaration, make_order_detail
from logistika.erp_for_logistics.tests.utils import make_order, setup_logistika_settings


class TestPekinJoy(FrappeTestCase):
	def setUp(self):
		frappe.db.savepoint("pjoy")
		setup_logistika_settings()
		self.od = make_order_detail(make_order().name)

	def tearDown(self):
		frappe.db.rollback(save_point="pjoy")

	def test_new_row_without_joy_rejected(self):
		with self.assertRaises(frappe.ValidationError) as ctx:
			make_declaration(self.od, [{"part_name": "A", "quantity": 5, "total_boxes": 0}])
		self.assertIn("1", str(ctx.exception))

	def test_untouched_legacy_row_without_joy_allowed(self):
		decl = make_declaration(self.od, [{"part_name": "A", "quantity": 5, "total_boxes": 2}])
		frappe.db.set_value("Internal Logistics Item", decl.pekin_list[0].name, "total_boxes", 0)
		decl.reload()
		decl.pekin_raqami = "INV-OLD"
		decl.save(ignore_permissions=True)
		self.assertEqual(frappe.db.get_value("Ichki Deklaratsiya", decl.name, "pekin_raqami"), "INV-OLD")

	def test_qadoq_turi_defaults_karobka(self):
		decl = make_declaration(self.od, [{"part_name": "A", "quantity": 5, "total_boxes": 2}])
		self.assertEqual(frappe.db.get_value("Internal Logistics Item", decl.pekin_list[0].name, "qadoq_turi"), "Karobka")

	def test_clean_row_pieces_only_becomes_dona(self):
		row = pli._clean_row({"part_name": "A", "quantity": 5})
		self.assertEqual(row["total_boxes"], 5)
		self.assertEqual(row["qadoq_turi"], "Dona")
		self.assertEqual(row["quantity"], 5)

	def test_clean_row_boxes_only_keeps_pieces_empty(self):
		row = pli._clean_row({"part_name": "A", "total_boxes": 8})
		self.assertEqual(row["total_boxes"], 8)
		self.assertNotIn("quantity", row)

	def test_clean_row_qadoq_turi_validated(self):
		self.assertEqual(pli._clean_row({"part_name": "A", "total_boxes": 2, "qadoq_turi": "Pallet"})["qadoq_turi"], "Pallet")
		self.assertNotIn("qadoq_turi", pli._clean_row({"part_name": "A", "total_boxes": 2, "qadoq_turi": "xyz"}))

	def test_prompt_asks_for_qadoq_turi(self):
		self.assertIn("qadoq_turi", pli.SYSTEM_PROMPT)
		self.assertNotIn("pallet soni emas", pli.SCAN_PROMPT)
