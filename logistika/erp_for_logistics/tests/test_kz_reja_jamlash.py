"""KZ ortish rejasi (2026-12-09): avval reja — tanlangan Order'larning yo'ldagi Xitoy furalaridagi
(pekin list) va ombordagi yuklari jamlanadi, jami tonna va kub chiqadi; shunga qarab keyin Truck
Dispatch (KZ fura) biriktiriladi. Rejada yuk qayerdan chiqishi — Settings'dagi tamojnya / ombor
joylaridan (xitoycha nomi bilan)."""

import frappe
from frappe.utils import today

from logistika.erp_for_logistics import kz_reja
from logistika.erp_for_logistics.tests import test_kz_reja as base

KOR = "KZ Ortish Rejasi"
JOYLAR = [
	{"nomi": "Horgos tamojnya", "nomi_xitoycha": "霍尔果斯海关", "turi": "Tamojnya"},
	{"nomi": "Ombor 1", "nomi_xitoycha": "1号仓库", "turi": "Ombor"},
]


class TestKzRejaJamlash(base.TestKzReja):
	def setUp(self):
		super().setUp()
		settings = frappe.get_single("Logistika Settings")
		settings.set("yuk_chiqish_joylari", JOYLAR)
		settings.save(ignore_permissions=True)

	def free_plan(self, **extra):
		rows = kz_reja.plan_rows(orders=frappe.as_json([self.order.name]))
		return frappe.get_doc({"doctype": KOR, "sana": today(), "yuklar": rows, **extra}).insert(ignore_permissions=True)

	def test_plan_without_truck_sums_order_goods(self):
		self.multi((10, 12, 15))
		doc = self.free_plan(chiqish_joyi="Horgos tamojnya")
		self.assertEqual(sorted(r.china_truck for r in doc.yuklar), [base.P1, base.P2, base.P3])
		self.assertEqual({r.manba for r in doc.yuklar}, {kz_reja.PPEKIN})
		self.assertAlmostEqual(doc.jami_tonna, 37)
		self.assertAlmostEqual(doc.jami_kub, 111)
		self.assertFalse(doc.kz_truck)
		doc.submit()  # 2026-12-11: mashinasiz tasdiqlanadi — Truck Dispatch keyin (test_kz_reja_tasdiq)
		self.assertEqual(doc.holat, kz_reja.REJA)

	def test_dispatch_attached_after_plan(self):
		self.multi((10, 12, 15))
		doc = self.free_plan(chiqish_joyi="Horgos tamojnya")
		td = self.dispatch(base.KZ_A, 40)
		doc.truck_dispatch = td.name
		doc.save()
		self.assertEqual((doc.kz_truck, doc.kz_tonna), (base.KZ_A, 40))
		self.assertAlmostEqual(doc.toldirish_foiz, 92.5)
		doc.submit()
		self.assertEqual(doc.holat, kz_reja.REJA)

	def test_submit_requires_departure_point(self):
		# 2026-12-16 (guruh, Letra_Li): Settings'da joylar ro'yxati bo'lsa — "Yuk qayerdan chiqadi" majburiy;
		# qoralama ("Mening ishim"dan tuzilgan reja) joysiz saqlanadi, tasdiqda so'raladi.
		self.multi((10, 12, 15))
		doc = self.free_plan()
		with self.assertRaises(frappe.ValidationError):
			doc.submit()
		doc.reload()
		doc.chiqish_joyi = "Horgos tamojnya"
		doc.submit()
		self.assertEqual(doc.docstatus, 1)
		js = open(frappe.get_app_path("logistika", "erp_for_logistics", "doctype", "kz_ortish_rejasi", "kz_ortish_rejasi.js")).read()
		self.assertIn('toggle_reqd("chiqish_joyi"', js)

	def test_departure_point_from_settings_with_chinese_name(self):
		self.assertEqual([p["nomi"] for p in kz_reja.departure_points()], ["Horgos tamojnya", "Ombor 1"])
		self.multi((10, 12, 15))
		doc = self.free_plan(chiqish_joyi="Horgos tamojnya")
		self.assertEqual(doc.chiqish_joyi_xitoycha, "霍尔果斯海关")
		with self.assertRaises(frappe.ValidationError):
			self.free_plan(chiqish_joyi="Begona joy")


for _name in dir(base.TestKzReja):
	if _name.startswith("test_") and _name not in TestKzRejaJamlash.__dict__:
		setattr(TestKzRejaJamlash, _name, None)
