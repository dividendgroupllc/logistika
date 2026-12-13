"""Egasiz (egasi noma'lum) yuk (2026-12-09): omborga egasi noma'lum yuk keldi — omborchi sana, ombor va har yuk
(mahsulot, soni, tonna, rasm — faqat kamera) yozadi; boshqa xodim (zakaz oluvchi / ichki logistika)
keyin qaysi mijozniki ekanini belgilaydi. Omborchi mijozni yoza olmaydi."""

from unittest.mock import patch

import frappe
from logistika.testing import LogistikaTestCase as FrappeTestCase

from logistika.erp_for_logistics import ish_stoli, topshiriq
from logistika.erp_for_logistics.tests.test_xitoy_eksport import ensure_user
from logistika.erp_for_logistics.tests.utils import make_order, setup_logistika_settings

DT = "Egasiz Yuk"


class TestNomalumYuk(FrappeTestCase):
	def setUp(self):
		frappe.db.savepoint("ny")
		setup_logistika_settings()
		if not frappe.db.exists("Ombor", "_T NY Ombor"):
			frappe.get_doc({"doctype": "Ombor", "nomi": "_T NY Ombor", "faol": 1}).insert(ignore_permissions=True)
		self.omborchi = ensure_user("_t_ny_omborchi@example.com", "Omborchi")
		self.zo = ensure_user("_t_ny_zo@example.com", "Zakaz oluvchi")
		self.kliyent = make_order(kliyent="_T NY Mijoz").kliyent
		self.notify = patch.object(topshiriq, "enqueue_create_notification").start()

	def tearDown(self):
		patch.stopall()
		frappe.set_user("Administrator")
		frappe.db.rollback(save_point="ny")

	def _new(self, **extra):
		return frappe.get_doc(
			{
				"doctype": DT,
				"ombor": "_T NY Ombor",
				"yuklar": [{"mahsulot": "Konditsioner", "soni": 10, "tonna": 1.5}, {"mahsulot": "Quvur", "soni": 4, "tonna": 0.5}],
				**extra,
			}
		).insert()

	def test_totals_and_status(self):
		doc = self._new()
		self.assertEqual((doc.jami_soni, doc.jami_tonna, doc.holat), (14, 2.0, "Egasi aniqlanmagan"))
		self.assertTrue(doc.sana)
		doc.kliyent = self.kliyent
		doc.save()
		self.assertEqual(doc.holat, "Egasi aniqlandi")
		self.assertEqual(doc.aniqlagan, "Administrator")

	def test_omborchi_cannot_set_customer(self):
		frappe.set_user(self.omborchi)
		doc = self._new(kliyent=self.kliyent)
		frappe.set_user("Administrator")
		self.assertFalse(frappe.db.get_value(DT, doc.name, "kliyent"))
		frappe.set_user(self.zo)
		doc = frappe.get_doc(DT, doc.name)
		doc.kliyent = self.kliyent
		doc.save()
		frappe.set_user("Administrator")
		self.assertEqual(frappe.db.get_value(DT, doc.name, "holat"), "Egasi aniqlandi")

	def test_staff_notified(self):
		frappe.set_user(self.omborchi)
		self._new()
		frappe.set_user("Administrator")
		users = self.notify.call_args[0][0]
		self.assertIn(self.zo, users)

	def test_mening_ishim_lists_unknown(self):
		doc = self._new()
		lst = next(lst for lst in ish_stoli._zo()["lists"] if lst.get("key") == "unknown")
		self.assertIn(doc.name, [r["cells"][0] for r in lst["rows"]])
		doc.kliyent = self.kliyent
		doc.save()
		lst = next(lst for lst in ish_stoli._zo()["lists"] if lst.get("key") == "unknown")
		self.assertNotIn(doc.name, [r["cells"][0] for r in lst["rows"]])

	def test_photo_from_camera_only(self):
		js = open(frappe.get_app_path("logistika", "erp_for_logistics", "doctype", "egasiz_yuk", "egasiz_yuk.js")).read()
		self.assertIn('capture="environment"', js)
		meta = frappe.get_meta("Egasiz Yuk Qator")
		self.assertTrue(meta.get_field("rasm").read_only)  # oddiy yuklagich (galereya) yopiq
