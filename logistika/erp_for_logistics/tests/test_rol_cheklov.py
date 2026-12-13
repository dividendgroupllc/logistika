"""Ichki logistika (Peregruz danniy xodimi) cheklovlari (2026-12-08): Order'ga o'tolmaydi (link bosilsa ham);
Order Detail'da faqat "Umumiy" va "Pekin list yuklash". Pekin list yuklash tugmasi Order Detail kirituvchida
(Xitoy Ichki Logistikasi) chiqmaydi. Xitoy Eksport Paketi qo'lda yaratilmaydi (avtomatik qoralama)."""

import frappe
from logistika.testing import LogistikaTestCase as FrappeTestCase

from logistika.erp_for_logistics import rol_cheklov
from logistika.erp_for_logistics.tests.test_ld_jarayon import ensure_user

ILB, XIL, ZO = "Ichki logistika bo'limi", "Xitoy Ichki Logistikasi", "Zakaz oluvchi"


def _js(*path):
	return open(frappe.get_app_path("logistika", *path)).read()


class TestRolCheklov(FrappeTestCase):
	def setUp(self):
		frappe.db.savepoint("rol_ch")

	def tearDown(self):
		frappe.set_user("Administrator")
		frappe.db.rollback(save_point="rol_ch")

	def test_ilb_only_user_locked_out_of_order(self):
		flags = rol_cheklov.flags(ensure_user("_t_rch_ilb@example.com", ILB))
		self.assertEqual(flags, {"order_yopiq": True, "od_faqat_umumiy": True, "pekin_yuklash": True})

	def test_order_detail_entry_user_has_no_pekin_button(self):
		flags = rol_cheklov.flags(ensure_user("_t_rch_xil@example.com", XIL))
		self.assertEqual(flags, {"order_yopiq": False, "od_faqat_umumiy": False, "pekin_yuklash": False})

	def test_ilb_with_order_role_keeps_order(self):
		user = ensure_user("_t_rch_ilbzo@example.com", ILB, ZO)
		self.assertFalse(rol_cheklov.flags(user)["order_yopiq"])

	def test_administrator_sees_everything(self):
		self.assertEqual(rol_cheklov.flags("Administrator"), {"order_yopiq": False, "od_faqat_umumiy": False, "pekin_yuklash": True})

	def test_boot_carries_flags(self):
		from logistika.boot import extend_bootinfo

		frappe.set_user(ensure_user("_t_rch_ilb@example.com", ILB))
		bootinfo = frappe._dict()
		extend_bootinfo(bootinfo)
		self.assertTrue(bootinfo.logistika_rol["order_yopiq"])

	def test_order_route_guard_included(self):
		from logistika import hooks

		self.assertIn("js/order_yopiq.js", " ".join(hooks.app_include_js))
		js = _js("public", "js", "order_yopiq.js")
		self.assertIn("order_yopiq", js)
		self.assertIn('"Order"', js)

	def test_order_detail_form_respects_flags(self):
		js = _js("erp_for_logistics", "doctype", "order_detail", "order_detail.js")
		self.assertIn("rol.pekin_yuklash", js)
		self.assertIn("rol.od_faqat_umumiy", js)
		for tab in ("tab_furalar", "tab_pekin", "tab_kuzatuv", "tab_hujjatlar"):
			self.assertIn(f'"{tab}"', js)

	def test_export_packet_not_created_by_hand(self):
		self.assertEqual(frappe.get_meta("Xitoy Eksport Paketi").in_create, 1)
