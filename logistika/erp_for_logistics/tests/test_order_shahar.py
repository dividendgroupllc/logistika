"""Order (2026-12-11): qaysi shaharga borishi majburiy ("Yetkazish manzili"); Xitoyda yuk qayerdan yuklanishi — matn.
Eski (tasdiqlangan, shahri yozilmagan) Order'lar boshqa maydonlari o'zgartirilganda to'xtab qolmaydi."""

import frappe
from logistika.testing import LogistikaTestCase as FrappeTestCase

from logistika.erp_for_logistics.tests.utils import make_order, setup_logistika_settings


class TestOrderShahar(FrappeTestCase):
	def setUp(self):
		frappe.db.savepoint("order_shahar")
		setup_logistika_settings()

	def tearDown(self):
		frappe.db.rollback(save_point="order_shahar")

	def test_city_required(self):
		for bosh in ("", "   "):
			with self.assertRaises(frappe.ValidationError):
				make_order(kliyent="_T Shahar Mijoz", yetkazish_manzili=bosh, submit=False)

	def test_city_saved(self):
		self.assertEqual(make_order(kliyent="_T Shahar Mijoz", yetkazish_manzili="Toshkent").yetkazish_manzili, "Toshkent")

	def test_old_submitted_order_without_city_still_editable(self):
		order = make_order(kliyent="_T Shahar Mijoz")
		frappe.db.set_value("Order", order.name, "yetkazish_manzili", None)
		doc = frappe.get_doc("Order", order.name)
		doc.xavfli_yuk = 1
		doc.save(ignore_permissions=True)  # xato bermaydi
		doc.yetkazish_manzili = "Samarqand"  # keyin to'ldirsa bo'ladi
		doc.save(ignore_permissions=True)
		self.assertEqual(frappe.db.get_value("Order", order.name, "yetkazish_manzili"), "Samarqand")

	def test_form_marks_city_and_loading_place(self):
		meta = frappe.get_meta("Order")
		city = meta.get_field("yetkazish_manzili")
		self.assertIn("shahar", city.label.lower())
		self.assertTrue(city.allow_on_submit)
		self.assertTrue(city.mandatory_depends_on)  # formada yulduzcha (*)
		joy = meta.get_field("yuklash_joyi")
		self.assertEqual(joy.fieldtype, "Data")
		self.assertTrue(joy.allow_on_submit)
		self.assertEqual(make_order(kliyent="_T Shahar Mijoz", yuklash_joyi="Foshan, Nanzhuang").yuklash_joyi, "Foshan, Nanzhuang")

	def test_map_point_in_collapsible_section(self):
		"""2026-12-11: xaritadan belgilanadigan joy (Yetkazish nuqtasi) — yopiladigan bo'limda, forma ixcham."""
		meta = frappe.get_meta("Order")
		names = [f.fieldname for f in meta.fields]
		section = meta.fields[names.index("yetkazish_nuqtasi") - 1]
		self.assertEqual(section.fieldtype, "Section Break")
		self.assertTrue(section.collapsible)
		self.assertTrue(section.label)
