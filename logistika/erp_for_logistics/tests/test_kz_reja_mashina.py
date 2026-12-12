"""KZ ortish rejasi — avval reja, keyin mashina (2026-12-09):
- "Yuk qo'shish" oynasi: hamma mijozlarning ombordagi va yo'ldagi (Xitoy furadagi) yuklari bitta
  ro'yxatda; belgilanganlari rejaga qo'shiladi — bitta rejada bir mijozning ombordagi yuki va boshqa
  mijozning yo'ldagi yuki bo'lishi mumkin;
- mashina rejaga Truck Dispatch'dan biriktiriladi ("KZ ortish rejasi" maydoni): rejadagi har mijoz
  Order'iga shu KZ fura o'zi qo'yiladi, rejaga KZ fura va sig'imi yoziladi; omborchi ortishda shu
  rejaning yuklarini oladi."""

import frappe
from frappe.utils import today

from logistika.erp_for_logistics import kz_fura, kz_reja, ombor_ledger
from logistika.erp_for_logistics.doctype.order_detail.test_order_detail import make_declaration, make_order_detail
from logistika.erp_for_logistics.tests import test_kz_reja as base
from logistika.erp_for_logistics.tests.utils import make_order

KOR, TD = "KZ Ortish Rejasi", "Truck Dispatch"
ROAD = "_T KRM YOL1"


class TestKzRejaMashina(base.TestKzReja):
	def setUp(self):
		super().setUp()
		od = self._od(20)  # 1-mijoz: omborda
		self._intake([(od, 100)])
		self.od1 = od.reload()
		self.order2 = make_order(kliyent="_T KRM Mijoz 2")  # 2-mijoz: yo'lda
		self.od2 = make_order_detail(self.order2.name, furalar=[{"xitoy_mashina_nomeri": ROAD}])
		make_declaration(self.od2, base.pekin(8), plate=ROAD)

	def groups(self):
		return {(g["od"], g["plate"]): g for g in kz_reja.available_cargo()}

	def mixed_plan(self):
		g = self.groups()
		rows = g[(self.od1.name, base.base.PLATE)]["rows"] + g[(self.od2.name, ROAD)]["rows"]
		return frappe.get_doc({"doctype": KOR, "sana": today(), "yuklar": rows}).insert(ignore_permissions=True)

	def dispatch_for(self, plan, kz=base.KZ_A, tonna=30):
		return frappe.get_doc(
			{"doctype": TD, "hujjat_sanasi": today(), "ortish_rejasi": plan.name, "mashina_raqami": kz, "tonna": tonna, "kub": 90}
		).insert(ignore_permissions=True)

	def test_cargo_list_has_warehouse_and_road_of_all_clients(self):
		g = self.groups()
		wh, road = g[(self.od1.name, base.base.PLATE)], g[(self.od2.name, ROAD)]
		self.assertEqual((wh["order"], wh["manba"], wh["kliyent"]), (self.order.name, kz_reja.POMBOR, self.order.kliyent))
		self.assertEqual((road["order"], road["manba"], road["kliyent"]), (self.order2.name, kz_reja.PPEKIN, "_T KRM Mijoz 2"))
		self.assertAlmostEqual(wh["tonna"], 20, 3)
		self.assertAlmostEqual(road["tonna"], 8, 3)
		self.assertEqual(road["rejalar"], [])
		plan = self.mixed_plan()
		self.assertEqual(self.groups()[(self.od2.name, ROAD)]["rejalar"], [plan.name])  # boshqa rejada ekani ko'rinadi
		self.assertAlmostEqual(plan.jami_tonna, 28, 3)
		self.assertEqual(sorted(plan.orderlar.split(", ")), sorted([self.order.name, self.order2.name]))

	def test_dispatch_fill_follows_plan_not_whole_china_truck(self):
		"""2026-12-12 (prod TD-2026-00051: 213%, rejada 47%): rejaga bog'langan Truck Dispatch to'lishi — rejadagi yuk
		(Xitoy furaning rejaga olingan qismi), butun Xitoy fura yuki emas."""
		g = self.groups()
		half = [{**r, "reja_miqdor": r["reja_miqdor"] / 2} for r in g[(self.od1.name, base.base.PLATE)]["rows"]]  # 20 t dan 10 t
		plan = frappe.get_doc({"doctype": KOR, "sana": today(), "yuklar": half + g[(self.od2.name, ROAD)]["rows"]}).insert(ignore_permissions=True)
		td = self.dispatch_for(plan)  # 30 t
		self.assertAlmostEqual(td.xitoy_furalar[0].tonna, 10, 3)
		self.assertAlmostEqual(td.boshqa_mijozlar_tonna, 8, 3)
		self.assertAlmostEqual(td.toldirish_foiz, 60, 1)  # (10 + 8) / 30
		sibling = frappe.get_doc(TD, {"order": self.order2.name, "mashina_raqami": base.KZ_A})
		self.assertAlmostEqual(sibling.toldirish_foiz, 60, 1)
		self.assertAlmostEqual(plan.reload().toldirish_foiz, 60, 1)

	def test_cargo_list_shows_warehouse_and_delivery_address(self):  # 2026-12-09
		frappe.db.set_value("Order", self.order2.name, "yetkazish_manzili", "Olmaota, Alatau")
		frappe.db.set_value("Order", self.order.name, "yetkazish_manzili", None)  # manzili yozilmagan eski Order
		g = self.groups()
		wh, road = g[(self.od1.name, base.base.PLATE)], g[(self.od2.name, ROAD)]
		self.assertEqual(wh["ombor"], self.od1.ombor)
		self.assertTrue(wh["ombor"])
		self.assertEqual((road["manzil"], wh["manzil"]), ("Olmaota, Alatau", None))

	def test_dispatch_attached_to_plan_puts_truck_on_every_client(self):
		plan = self.mixed_plan()
		td = self.dispatch_for(plan)
		self.assertEqual(td.order, self.order.name)  # rejadagi birinchi mijoz
		self.assertEqual([r.china_truck for r in td.xitoy_furalar], [base.base.PLATE])
		sibling = frappe.get_doc(TD, {"order": self.order2.name, "mashina_raqami": base.KZ_A})
		self.assertEqual((sibling.ortish_rejasi, sibling.tonna), (plan.name, 30))
		self.assertEqual([r.china_truck for r in sibling.xitoy_furalar], [ROAD])
		plan.reload()
		self.assertEqual((plan.kz_truck, plan.truck_dispatch, plan.kz_tonna), (base.KZ_A, td.name, 30))
		self.assertAlmostEqual(plan.toldirish_foiz, 93.3, 1)
		plan.submit()
		self.assertEqual(sorted(kz_fura.active_orders(base.KZ_A)), sorted([self.order.name, self.order2.name]))
		pulled = ombor_ledger.pull_for_kz_loading(None, base.KZ_A)
		self.assertEqual([(r["china_truck"], r["reja"]) for r in pulled], [(base.base.PLATE, 100)])  # yo'ldagisi hali kelmagan

	def test_driver_change_reaches_siblings(self):
		plan = self.mixed_plan()
		td = self.dispatch_for(plan)
		td.vositachi = "Aka"
		td.tonna = 35
		td.save(ignore_permissions=True)
		sibling = frappe.get_doc(TD, {"order": self.order2.name, "mashina_raqami": base.KZ_A})
		self.assertEqual((sibling.vositachi, sibling.tonna), ("Aka", 35))
		self.assertEqual(frappe.db.get_value(KOR, plan.name, "kz_tonna"), 35)

	def test_one_truck_per_plan_and_truck_number_needed(self):
		plan = self.mixed_plan()
		with self.assertRaises(frappe.ValidationError):
			frappe.get_doc({"doctype": TD, "hujjat_sanasi": today(), "ortish_rejasi": plan.name, "tonna": 30}).insert(ignore_permissions=True)
		self.dispatch_for(plan)
		with self.assertRaises(frappe.ValidationError):
			self.dispatch_for(plan, kz=base.KZ_B)

	def test_plan_form_attaches_truck_from_dispatch(self):
		self.assertTrue(frappe.get_meta(KOR).get_field("truck_dispatch").read_only)
		self.assertEqual(frappe.get_meta(TD).get_field("ortish_rejasi").options, KOR)
		js = open(frappe.get_app_path("logistika", "erp_for_logistics", "doctype", "kz_ortish_rejasi", "kz_ortish_rejasi.js")).read()
		self.assertIn("available_cargo", js)
		self.assertIn("ortish_rejasi", js)


for _name in dir(base.TestKzReja):
	if _name.startswith("test_") and _name not in TestKzRejaMashina.__dict__:
		setattr(TestKzRejaMashina, _name, None)
