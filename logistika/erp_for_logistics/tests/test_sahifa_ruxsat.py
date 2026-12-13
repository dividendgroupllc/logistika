"""Yuklar kuzatuvi — kim ko'radi (2026-12-11): rollar Logistika Settings'dan (System Manager) qo'shiladi va olib
tashlanadi. Manba — Frappe'ning Custom Role'i (standart "Role Permission for Page and Report" bilan bir xil);
sahifaning o'zida faqat System Manager. Server ham shu ruxsatni tekshiradi (oldin kodda qattiq ro'yxat edi —
standart oynadan qo'shilgan rol sahifani ochardi, lekin ma'lumot olmasdi)."""

import frappe
from logistika.testing import LogistikaTestCase as FrappeTestCase

from logistika.erp_for_logistics import sahifa_ruxsat as sr
from logistika.erp_for_logistics import yuklar_kuzatuvi as yk
from logistika.erp_for_logistics.tests.test_ortish_pekin import ensure_user

OMBORCHI = "_t_ruxsat_omborchi@test.uz"
ZAKAZ = "_t_ruxsat_zakaz@test.uz"
TEST_ROLE = "_T Ruxsat Rol"


def ensure_role(name):
	if not frappe.db.exists("Role", name):
		frappe.get_doc({"doctype": "Role", "role_name": name, "desk_access": 1}).insert(ignore_permissions=True)
	return name


class TestSahifaRuxsat(FrappeTestCase):
	def setUp(self):
		frappe.db.savepoint("sahifa_ruxsat")
		self.omborchi = ensure_user(OMBORCHI, "Omborchi")
		self.zakaz = ensure_user(ZAKAZ, "Zakaz oluvchi")

	def tearDown(self):
		frappe.set_user("Administrator")
		frappe.db.rollback(save_point="sahifa_ruxsat")
		frappe.clear_cache()

	def can_use(self, user):
		frappe.set_user(user)
		try:
			yk.rows()
			return True
		except frappe.PermissionError:
			return False
		finally:
			frappe.set_user("Administrator")

	def test_added_role_gets_access(self):
		sr.saqlash(["Omborchi"])
		self.assertTrue(self.can_use(self.omborchi))
		self.assertFalse(self.can_use(self.zakaz))

	def test_removed_role_loses_access(self):
		sr.saqlash(["Omborchi", "Zakaz oluvchi"])
		self.assertTrue(self.can_use(self.zakaz))
		sr.saqlash(["Omborchi"])
		self.assertFalse(self.can_use(self.zakaz))

	def test_role_from_standard_tool_respected(self):
		role = ensure_role(TEST_ROLE)
		user = ensure_user("_t_ruxsat_wanhuy@test.uz", role)
		frappe.get_doc({"doctype": "Custom Role", "page": sr.PAGE, "roles": [{"role": role}]}).insert(ignore_permissions=True)
		frappe.clear_cache()
		self.assertTrue(self.can_use(user))

	def test_settings_lists_selected_and_all_roles(self):
		sr.saqlash(["Omborchi"])
		data = sr.rollar()
		self.assertEqual(set(data["tanlangan"]), {"System Manager", "Omborchi"})
		self.assertIn("Zakaz oluvchi", data["hammasi"])
		self.assertNotIn("Guest", data["hammasi"])

	def test_system_manager_always_kept(self):
		sr.saqlash([])
		self.assertEqual(sr.rollar()["tanlangan"], ["System Manager"])

	def test_only_system_manager_changes(self):
		frappe.set_user(self.omborchi)
		with self.assertRaises(frappe.PermissionError):
			sr.saqlash(["Omborchi"])
		with self.assertRaises(frappe.PermissionError):
			sr.rollar()

	def test_unknown_role_rejected(self):
		with self.assertRaises(frappe.ValidationError):
			sr.saqlash(["_T Bunday rol yo'q"])

	def test_page_itself_only_system_manager(self):
		roles = {r.role for r in frappe.get_doc("Page", sr.PAGE).roles}
		self.assertEqual(roles, {"System Manager"})

	def test_patch_keeps_current_access(self):
		from logistika.patches.v1_1 import yuklar_kuzatuvi_rollari

		role = ensure_role(TEST_ROLE)
		frappe.db.delete("Custom Role", {"page": sr.PAGE})
		frappe.get_doc({"doctype": "Custom Role", "page": sr.PAGE, "roles": [{"role": role}]}).insert(ignore_permissions=True)
		yuklar_kuzatuvi_rollari.execute()
		self.assertTrue(set(yuklar_kuzatuvi_rollari.ESKI_ROLLAR) | {role} <= set(sr.custom_roles()))

	def test_settings_form_has_button(self):
		js = open(frappe.get_app_path("logistika", "erp_for_logistics", "doctype", "logistika_settings", "logistika_settings.js")).read()
		self.assertIn("sahifa_ruxsat.rollar", js)
		self.assertIn("sahifa_ruxsat.saqlash", js)
