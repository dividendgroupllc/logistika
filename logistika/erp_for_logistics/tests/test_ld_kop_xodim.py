"""LD qadamini bir nechta xodim bajaradi (2026-12-13): Logistika Settings'dagi asosiy xodimdan tashqari
"Qo'shimcha LD xodimlari" jadvalida qadam + foydalanuvchi qatorlari."""

import frappe
from logistika.testing import LogistikaTestCase as FrappeTestCase

from logistika.erp_for_logistics import ish_stoli, ish_stoli_ilb
from logistika.erp_for_logistics.doctype.logistic_documentation import logistic_documentation as m
from logistika.erp_for_logistics.tests.test_ld_jarayon import TL, ensure_user

ED = "ED va CMR xodimi"


class TestLdKopXodim(FrappeTestCase):
	def setUp(self):
		from logistika.erp_for_logistics.tests.utils import setup_logistika_settings

		frappe.db.savepoint("ld_kop_xodim")
		setup_logistika_settings()
		self.per = ensure_user("_t_ldk_peregruz@example.com", TL)
		self.edc = ensure_user("_t_ldk_edcmr@example.com", TL)
		self.edc2 = ensure_user("_t_ldk_edcmr2@example.com", TL)
		self.other = ensure_user("_t_ldk_boshqa@example.com", TL)
		self.settings(self.edc, [{"qadam": ED, "user": self.edc2}])

	def tearDown(self):
		frappe.set_user("Administrator")
		frappe.db.rollback(save_point="ld_kop_xodim")

	def settings(self, ed_user, rows):
		s = frappe.get_single("Logistika Settings")
		s.update({"ld_peregruz_xodimi": self.per, "ld_ed_cmr_xodimi": ed_user})
		s.set("ld_qadam_xodimlari", rows)
		s.save(ignore_permissions=True)

	def test_schema(self):
		self.assertEqual(frappe.get_meta("Logistika Settings").get_field("ld_qadam_xodimlari").options, "LD Qadam Xodimi")
		child = frappe.get_meta("LD Qadam Xodimi")
		self.assertTrue(child.istable)
		self.assertEqual(child.get_field("qadam").options.split("\n"), [m.STEPS[k][1] for k in ("peregruz", "ed_cmr", "summa")])
		self.assertEqual(child.get_field("user").options, "User")

	def test_step_users_include_extra_rows(self):
		self.assertEqual(m.step_users("ed_cmr"), [self.edc, self.edc2])
		self.assertEqual(m.step_users("peregruz"), [self.per])
		self.assertEqual(m.step_user("ed_cmr"), self.edc)

	def test_extra_user_without_primary(self):
		self.settings(None, [{"qadam": ED, "user": self.edc2}])
		self.assertEqual(m.step_users("ed_cmr"), [self.edc2])
		self.assertEqual(m.step_user("ed_cmr"), self.edc2)

	def test_extra_user_can_do_step(self):
		doc = frappe._dict(broker=None)
		frappe.set_user(self.edc2)
		m.require_step(doc, "ed_cmr")
		frappe.set_user(self.other)
		with self.assertRaises(frappe.PermissionError):
			m.require_step(doc, "ed_cmr")

	def test_all_step_users_notified(self):
		self.assertEqual(m._step_users("peregruz", "ed_cmr"), [self.per, self.edc, self.edc2])

	def test_extra_user_sees_own_queue(self):
		self.assertEqual(ish_stoli._my_steps(self.edc2), ["ed_cmr"])
		self.assertEqual(ish_stoli._my_steps(self.other), [])

	def test_holder_lists_every_user(self):
		holder = ish_stoli_ilb._ld_holder(frappe._dict(status=m.TAYYORLASH), frappe.get_single("Logistika Settings"))
		for user in (self.edc, self.edc2):
			self.assertIn(frappe.utils.get_fullname(user), holder)

	def test_form_knows_every_user(self):
		from logistika.erp_for_logistics.tests.utils import make_order

		from logistika.erp_for_logistics.tests.test_ld_jarayon import make_ld

		doc = make_ld(make_order(kliyent="_T LDK Mijoz").name, "_T LDK KZ1")
		doc.run_method("onload")
		self.assertEqual(doc.get_onload().ld_users["ed_cmr"], [self.edc, self.edc2])
