"""KZ Truck Loading'da "Yo'lga chiqdi" (2026-12-12): fura ortilgach omborchi (yoki Tashqi logistika) shu yerdan
jo'natadi — KZ Transit'dagi tugma bilan bir xil: holat "Yo'lda", jo'nash vaqti, mijozda "Yo'lda (KZ)".
KZ Transit hali ochilmagan bo'lsa — o'zi ochiladi; furadagi har bir mijoz (Order) uchun."""

from unittest.mock import patch

import frappe
from frappe.utils import today

from logistika.erp_for_logistics import kz_gps_tracking
from logistika.erp_for_logistics.doctype.kz_truck_loading import kz_truck_loading as kzl
from logistika.erp_for_logistics.tests import test_tannarx as base
from logistika.erp_for_logistics.tests.test_ld_jarayon import ensure_user

KZ = base.KZ_A
TR = "KZ Transit"


class TestKzlYolgaChiqdi(base.TestTannarx):
	def setUp(self):
		super().setUp()
		self.gps = patch.object(kz_gps_tracking, "refresh_today", return_value=None).start()

	def tearDown(self):
		patch.stopall()
		frappe.set_user("Administrator")
		super().tearDown()

	def loading(self, submit=True):
		od = self._od(20)
		self._intake([(od, 100)])
		od.reload()
		doc = frappe.get_doc(
			{
				"doctype": "KZ Truck Loading", "sana": today(), "order": od.order, "kz_truck": KZ, "ombor": self.ombor,
				"yuklar": [{"order": od.name, "china_truck": base.PLATE, "part_name": "P0", "quantity": 100, "fakt_ortilgan": 100,
					"net_weight": self._row(od).fakt_tonna * 1000, "volume_cbm": self._row(od).fakt_kub}],
			}
		).insert(ignore_permissions=True)
		if submit:
			doc.submit()
		return doc

	def transit(self, doc):
		return frappe.get_doc(TR, {"order": doc.order, "kz_truck": KZ})

	def test_departs_existing_transit(self):
		doc = self.loading()
		frappe.get_doc({"doctype": TR, "sana": today(), "order": doc.order, "kz_truck": KZ}).insert(ignore_permissions=True)
		res = kzl.yolga_chiqdi(doc.name)
		tr = self.transit(doc)
		self.assertEqual(tr.holati, "Yo'lda")
		self.assertTrue(tr.yolga_chiqqan_vaqt)
		self.assertEqual(res["transits"], [tr.name])
		self.gps.assert_called_once_with(tr.name)

	def test_opens_transit_when_missing(self):
		doc = self.loading()
		kzl.yolga_chiqdi(doc.name)
		self.assertEqual(self.transit(doc).holati, "Yo'lda")

	def test_warehouse_keeper_can_depart(self):
		doc = self.loading()
		frappe.set_user(ensure_user("_t_kzl_omb@example.com", "Omborchi"))
		kzl.yolga_chiqdi(doc.name)
		frappe.set_user("Administrator")
		self.assertEqual(self.transit(doc).holati, "Yo'lda")

	def test_needs_right(self):
		doc = self.loading()
		frappe.set_user(ensure_user("_t_kzl_bux@example.com", "Buxgalter yordamchisi"))
		with self.assertRaises(frappe.PermissionError):
			kzl.yolga_chiqdi(doc.name)

	def test_only_after_loading_submitted(self):
		doc = self.loading(submit=False)
		with self.assertRaises(frappe.ValidationError):
			kzl.yolga_chiqdi(doc.name)

	def test_second_press_rejected(self):
		doc = self.loading()
		kzl.yolga_chiqdi(doc.name)
		with self.assertRaisesRegex(frappe.ValidationError, "allaqachon"):
			kzl.yolga_chiqdi(doc.name)

	def test_form_knows_transit_state(self):
		doc = self.loading()
		doc.run_method("onload")
		self.assertEqual(doc.get_onload().get("kz_transit"), [])
		kzl.yolga_chiqdi(doc.name)
		doc = frappe.get_doc("KZ Truck Loading", doc.name)
		doc.run_method("onload")
		self.assertEqual([t["holati"] for t in doc.get_onload()["kz_transit"]], ["Yo'lda"])
		js = open(frappe.get_app_path("logistika", "erp_for_logistics", "doctype", "kz_truck_loading", "kz_truck_loading.js")).read()
		self.assertIn("logistika.erp_for_logistics.doctype.kz_truck_loading.kz_truck_loading.yolga_chiqdi", js)


for _name in dir(base.TestTannarx):
	if _name.startswith("test_") and _name not in TestKzlYolgaChiqdi.__dict__:
		setattr(TestKzlYolgaChiqdi, _name, None)
