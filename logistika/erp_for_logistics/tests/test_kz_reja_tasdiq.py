"""KZ ortish rejasi (2026-12-11): rejani bir xodim tuzadi va mashinasiz tasdiqlab yuboradi; keyin boshqa xodim
(Tashqi logistika) shu rejaga Truck Dispatch biriktiradi — rejadagi "🚛 Truck Dispatch yaratish" tugmasi bilan
yoki Truck Dispatch'da rejani tanlab. Tasdiqlangan rejaga KZ fura, Truck Dispatch va sig'im yoziladi."""

import frappe

from logistika.erp_for_logistics import kz_reja, ombor_ledger
from logistika.erp_for_logistics.tests import test_kz_reja as base
from logistika.erp_for_logistics.tests.test_kz_reja_mashina import KOR, TD, TestKzRejaMashina


def _js(*parts):
	return open(frappe.get_app_path("logistika", "erp_for_logistics", "doctype", *parts)).read()


class TestKzRejaTasdiq(TestKzRejaMashina):
	def submitted_plan(self):
		plan = self.mixed_plan()
		plan.submit()
		return plan

	def test_plan_submitted_without_truck(self):
		plan = self.submitted_plan()
		self.assertEqual((plan.docstatus, plan.holat), (1, kz_reja.REJA))
		self.assertFalse(plan.kz_truck)
		self.assertFalse(plan.truck_dispatch)

	def test_dispatch_attached_to_submitted_plan(self):
		plan = self.submitted_plan()
		td = self.dispatch_for(plan)
		plan.reload()
		self.assertEqual((plan.kz_truck, plan.truck_dispatch, plan.kz_tonna), (base.KZ_A, td.name, 30))
		self.assertAlmostEqual(plan.toldirish_foiz, 93.3, 1)
		sibling = frappe.get_doc(TD, {"order": self.order2.name, "mashina_raqami": base.KZ_A})
		self.assertEqual(sibling.ortish_rejasi, plan.name)
		pulled = ombor_ledger.pull_for_kz_loading(None, base.KZ_A)  # omborchi ortishda reja yuklari
		self.assertEqual([(r["china_truck"], r["reja"]) for r in pulled], [(base.base.PLATE, 100)])

	def test_second_truck_rejected_for_submitted_plan(self):
		plan = self.submitted_plan()
		self.dispatch_for(plan)
		with self.assertRaises(frappe.ValidationError):
			self.dispatch_for(plan, kz=base.KZ_B)

	def test_forms_offer_dispatch_for_submitted_plan(self):
		td_js = _js("truck_dispatch", "truck_dispatch.js")
		self.assertNotIn('frm.set_query("ortish_rejasi", () => ({ filters: { docstatus: 0 } }))', td_js)
		self.assertIn('["truck_dispatch", "is", "not set"]', td_js)
		kor_js = _js("kz_ortish_rejasi", "kz_ortish_rejasi.js")
		self.assertIn("Truck Dispatch yaratish", kor_js)


for _name in [n for n in dir(TestKzRejaMashina) if n.startswith("test_")]:
	if _name not in vars(TestKzRejaTasdiq):
		setattr(TestKzRejaTasdiq, _name, None)
