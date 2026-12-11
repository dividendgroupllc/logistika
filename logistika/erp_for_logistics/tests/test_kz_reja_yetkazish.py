"""KZ ortish rejasi (2026-12-11): yuk qayerga va qachon borishi ko'rinib tursin.
- Reja sarlavhasi: "Qayerga boradi" (Order shahri; bir nechta mijoz — hammasi) va "Mijozga yetkazish sanasi"
  (bir nechta — eng yaqini); bir nechta mijozda har Order bo'yicha ro'yxat. Ro'yxat ko'rinishida ham.
- Yuklar jadvalida har qatorda — o'sha mijozning shahri va sanasi.
- "Rejaga yuk qo'shish" oynasida shahar bilan birga yetkazish sanasi.
- Order'da shahar/sana o'zgarsa — rejalar ham yangilanadi; eski rejalar — patch."""

import frappe
from frappe.utils import add_days, getdate, today

from logistika.erp_for_logistics.tests import test_kz_reja as base
from logistika.erp_for_logistics.tests.test_kz_reja_mashina import KOR, ROAD, TestKzRejaMashina


class TestKzRejaYetkazish(TestKzRejaMashina):
	def setUp(self):
		super().setUp()
		self.d1, self.d2 = getdate(add_days(today(), 10)), getdate(add_days(today(), 5))
		frappe.db.set_value("Order", self.order.name, {"yetkazish_manzili": "Toshkent", "yetkazish_sanasi": self.d1})
		frappe.db.set_value("Order", self.order2.name, {"yetkazish_manzili": "Olmaota", "yetkazish_sanasi": self.d2})

	def single_plan(self):
		rows = self.groups()[(self.od1.name, base.base.PLATE)]["rows"]
		return frappe.get_doc({"doctype": KOR, "sana": today(), "yuklar": rows}).insert(ignore_permissions=True)

	def test_plan_shows_where_and_when(self):
		plan = self.mixed_plan()
		self.assertEqual(plan.yetkazish_manzili, "Toshkent, Olmaota")
		self.assertEqual(getdate(plan.yetkazish_sanasi), self.d2)  # eng yaqini
		self.assertIn(self.order.name, plan.yetkazish)
		self.assertIn("Olmaota", plan.yetkazish)
		by_od = {r.order: (r.yetkazish_manzili, getdate(r.yetkazish_sanasi)) for r in plan.yuklar}
		self.assertEqual(by_od[self.od1.name], ("Toshkent", self.d1))
		self.assertEqual(by_od[self.od2.name], ("Olmaota", self.d2))

	def test_single_client_plan(self):
		plan = self.single_plan()
		self.assertEqual((plan.yetkazish_manzili, getdate(plan.yetkazish_sanasi)), ("Toshkent", self.d1))
		self.assertFalse(plan.yetkazish)  # bitta mijoz — ro'yxat kerak emas

	def test_order_change_updates_plan(self):
		plan = self.mixed_plan()
		order = frappe.get_doc("Order", self.order2.name)
		order.yetkazish_manzili = "Shymkent"
		order.save(ignore_permissions=True)
		plan.reload()
		self.assertEqual(plan.yetkazish_manzili, "Toshkent, Shymkent")
		self.assertEqual({r.yetkazish_manzili for r in plan.yuklar if r.order == self.od2.name}, {"Shymkent"})

	def test_cargo_dialog_shows_date(self):
		self.assertEqual(getdate(self.groups()[(self.od2.name, ROAD)]["sana"]), self.d2)
		js = open(frappe.get_app_path("logistika", "erp_for_logistics", "doctype", "kz_ortish_rejasi", "kz_ortish_rejasi.js")).read()
		self.assertIn("g.sana", js)

	def test_patch_fills_old_plans(self):
		from logistika.patches.v1_1 import kz_reja_yetkazish

		plan = self.mixed_plan()
		frappe.db.set_value(KOR, plan.name, {"yetkazish_manzili": None, "yetkazish_sanasi": None})
		frappe.db.sql(f"update `tab{KOR} Item` set yetkazish_manzili = null where parent = %s", plan.name)
		kz_reja_yetkazish.execute()
		plan.reload()
		self.assertEqual(plan.yetkazish_manzili, "Toshkent, Olmaota")
		self.assertTrue(all(r.yetkazish_manzili for r in plan.yuklar))

	def test_form_warns_when_order_has_no_city_or_date(self):
		"""Prod KOR-2026-00010: eski Order'da shahar ham, sana ham yo'q — maydonlar bo'sh (yashirin), sababi ko'rinmasdi."""
		frappe.db.set_value("Order", self.order2.name, {"yetkazish_manzili": None, "yetkazish_sanasi": None})
		plan = self.mixed_plan()
		plan.run_method("onload")
		missing = plan.get_onload().get("yetkazish_yoq")
		self.assertEqual([m["order"] for m in missing], [self.order2.name])
		self.assertEqual(set(missing[0]["yoq"]), {"shahar", "sana"})
		frappe.db.set_value("Order", self.order2.name, {"yetkazish_manzili": "Olmaota", "yetkazish_sanasi": self.d2})
		plan = frappe.get_doc(KOR, plan.name)
		plan.run_method("onload")
		self.assertFalse(plan.get_onload().get("yetkazish_yoq"))
		js = open(frappe.get_app_path("logistika", "erp_for_logistics", "doctype", "kz_ortish_rejasi", "kz_ortish_rejasi.js")).read()
		self.assertIn("yetkazish_yoq", js)

	def test_form_and_list_show_destination(self):
		meta, item = frappe.get_meta(KOR), frappe.get_meta(f"{KOR} Item")
		for f in ("yetkazish_manzili", "yetkazish_sanasi"):
			self.assertTrue(meta.get_field(f).in_list_view)
			self.assertTrue(meta.get_field(f).read_only)
			self.assertTrue(item.get_field(f).in_list_view)
		width = sum(f.columns or 2 for f in item.fields if f.in_list_view)
		self.assertLessEqual(width, 10)  # jadvalda hamma ustun sig'adi


# TestKzRejaMashina / TestKzReja testlari shu yerda qayta ishlamasin.
for _name in [n for n in dir(TestKzRejaMashina) if n.startswith("test_")]:
	if _name not in vars(TestKzRejaYetkazish):
		setattr(TestKzRejaYetkazish, _name, None)
