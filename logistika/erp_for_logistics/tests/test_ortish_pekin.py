"""KZ furaga ortish (2026-12-10): formada shu furaga ortilgan yuklarning pekin listlari ko'rinadi —
faqat ombor xarajatini yozuvchiga (permlevel 1: prod'da wanhuy), omborchiga emas. U Ichki
Deklaratsiya'ni o'qiy olmaydi, shuning uchun qatorlar shu yerdan beriladi. Rasmlar bosilsa ochiladi."""

import frappe

from logistika.erp_for_logistics.doctype.kz_truck_loading import kz_truck_loading as kztl
from logistika.erp_for_logistics.doctype.order_detail.test_order_detail import fura
from logistika.erp_for_logistics.tests import test_tannarx as base

XARAJATCHI = "_t_ortish_xarajat@test.uz"
OMBORCHI = "_t_ortish_omborchi@test.uz"


def ensure_user(email, role):
	if not frappe.db.exists("User", email):
		frappe.get_doc(
			{"doctype": "User", "email": email, "first_name": email.split("@")[0], "send_welcome_email": 0, "roles": [{"role": role}]}
		).insert(ignore_permissions=True)
	return email


class TestOrtishPekin(base.TestTannarx):
	def setUp(self):
		super().setUp()
		self.od = self._od(20)
		self._intake([(self.od, 100)])
		self.loading = self._loading(self.od, 100, base.KZ_A)
		self.decl = fura(self.od.reload()).ichki_deklaratsiya

	def tearDown(self):
		frappe.set_user("Administrator")
		super().tearDown()

	def as_user(self, email, role):
		frappe.set_user(ensure_user(email, role))

	def test_cost_user_sees_pekin_lists_of_loaded_cargo(self):
		self.as_user(XARAJATCHI, "Buxgalter yordamchisi")
		lists = kztl.pekin_listlar(self.loading.name)
		self.assertEqual([p["name"] for p in lists], [self.decl])
		p = lists[0]
		self.assertEqual((p["order_detail"], p["fura"]), (self.od.name, base.PLATE))
		self.assertTrue(p["qatorlar"])
		self.assertIn("part_name", p["qatorlar"][0])
		self.assertAlmostEqual(p["tonna"], 20, places=3)
		self.assertFalse(p["ochish"])  # Ichki Deklaratsiya'ni o'qiy olmaydi — qatorlar oynada

	def test_omborchi_does_not_see_pekin_lists(self):
		self.as_user(OMBORCHI, "Omborchi")
		with self.assertRaises(frappe.PermissionError):
			kztl.pekin_listlar(self.loading.name)

	def test_reader_of_declaration_can_open_it(self):
		self.assertTrue(kztl.pekin_listlar(self.loading.name)[0]["ochish"])

	def test_form_shows_gallery_and_pekin_panel(self):
		js = open(frappe.get_app_path("logistika", "erp_for_logistics", "doctype", "kz_truck_loading", "kz_truck_loading.js")).read()
		self.assertIn("kz_truck_loading.pekin_listlar", js)
		self.assertIn("logistika.ombor_rasm.galereya", js)
		wi = open(frappe.get_app_path("logistika", "erp_for_logistics", "doctype", "warehouse_intake", "warehouse_intake.js")).read()
		self.assertIn("logistika.ombor_rasm.galereya", wi)
		shared = open(frappe.get_app_path("logistika", "public", "js", "ombor_rasm.js")).read()
		self.assertIn("frappe.ui.Dialog", shared)
		from logistika import hooks

		self.assertTrue(any("js/ombor_rasm.js" in js for js in hooks.app_include_js))


# TestTannarx'ning o'z testlari shu yerda qayta ishlamasin.
for _name in [n for n in dir(base.TestTannarx) if n.startswith("test_")]:
	if _name not in vars(TestOrtishPekin):
		setattr(TestOrtishPekin, _name, None)
