"""Order Detail (2026-12-06): mashina tanlashda ro'yxat bo'sh — faqat "Yangi yaratish" (mavjud raqam o'zi
topiladi); "Bugungi kuzatuv" — yo'ldagi hamma fura uchun bugungi sana/vaqt qatori bitta tugmada."""

import frappe
from logistika.testing import LogistikaTestCase as FrappeTestCase
from frappe.utils import add_days, today

from logistika.erp_for_logistics import quick_create
from logistika.erp_for_logistics.doctype.order_detail import order_detail as od_module
from logistika.erp_for_logistics.doctype.order_detail.test_order_detail import make_order_detail
from logistika.erp_for_logistics.tests.utils import ensure_supplier, make_order, setup_logistika_settings


class TestFuraTanlashKuzatuv(FrappeTestCase):
	def setUp(self):
		frappe.db.savepoint("fura_tanlash")
		self.settings = setup_logistika_settings()
		self.order = make_order(kliyent="_T FT Mijoz")

	def tearDown(self):
		frappe.db.rollback(save_point="fura_tanlash")

	def plate_count(self, plate):
		return frappe.db.count("Supplier", {"xitoy_mashina_nomeri": plate, "supplier_group": self.settings.haydovchi_supplier_group})

	def test_driver_list_is_empty_until_plate_typed(self):
		# 2026-12-14: ro'yxat bo'sh; raqamdan kamida 3 belgi yozilganda mos haydovchilar chiqadi.
		driver = quick_create.create_cn_supplier("粤B 60011", "+8613800138000", "haydovchi")
		self.assertEqual(list(od_module.driver_query("Supplier", "", "name", 0, 20, {})), [])
		self.assertEqual(list(od_module.driver_query("Supplier", "粤B", "name", 0, 20, {})), [])
		found = [r[0] for r in od_module.driver_query("Supplier", "b6001", "name", 0, 20, {})]
		self.assertIn(driver, found)
		self.assertIn(driver, [r[0] for r in od_module.driver_query("Supplier", "粤B 60011", "name", 0, 20, {})])

	def test_driver_search_skips_trucks_on_road(self):
		driver = quick_create.create_cn_supplier("粤B 60012", "+8613800138000", "haydovchi")
		self.assertIn(driver, [r[0] for r in od_module.driver_query("Supplier", "60012", "name", 0, 20, {})])
		make_order_detail(self.order.name, xitoy_haydovchi=driver, xitoy_mashina_nomeri="粤B60012")  # yo'lda (kelmagan)
		self.assertNotIn(driver, [r[0] for r in od_module.driver_query("Supplier", "60012", "name", 0, 20, {})])

	def test_own_row_plate_is_not_treated_as_on_road(self):
		# 2026-12-15 (Akfalight-7-1-1): qatorda raqam bor (AH3780, "Yo'lda"), haydovchi bo'sh — shu Order
		# Detail'ning o'z qatori "yo'lda boshqa joyda" deb rad etilardi; ro'yxatda ham chiqmasdi.
		driver = quick_create.create_cn_supplier("粤B 60021", "+8613800138000", "haydovchi")
		od = make_order_detail(self.order.name, furalar=[{"xitoy_mashina_nomeri": "粤B60021"}])
		found = [r[0] for r in od_module.driver_query("Supplier", "60021", "name", 0, 20, {"order_detail": od.name})]
		self.assertIn(driver, found)
		self.assertEqual(quick_create.create_cn_supplier("粤B 60021", None, "haydovchi", order_detail=od.name), driver)
		other = make_order_detail(self.order.name)
		self.assertNotIn(driver, [r[0] for r in od_module.driver_query("Supplier", "60021", "name", 0, 20, {"order_detail": other.name})])
		with self.assertRaises(frappe.ValidationError):
			quick_create.create_cn_supplier("粤B 60021", None, "haydovchi", order_detail=other.name)

	def test_quick_entry_passes_order_detail(self):
		js = open(frappe.get_app_path("logistika", "public", "js", "logistika_quick_create.js")).read()
		self.assertIn("order_detail: opts.order_detail", js)

	def test_create_new_opens_our_dialog_on_v16(self):
		# 2026-12-14: v16 da frappe._from_link = {field_obj, doc, ...} (v15 da — maydonning o'zi); "+ Yangi
		# yaratish" Supplier'ning standart oynasini ochib yubordi (raqam, telefon, guruh avtomatik emas).
		js = open(frappe.get_app_path("logistika", "public", "js", "logistika_quick_create.js")).read()
		self.assertIn("from.field_obj || from", js)

	def test_create_new_reuses_existing_plate(self):
		first = quick_create.create_cn_supplier("粤B 60001", "+8613800138000", "haydovchi")
		again = quick_create.create_cn_supplier("粤B60001", None, "haydovchi")  # telefon shart emas
		self.assertEqual(again, first)
		self.assertEqual(self.plate_count("粤B60001"), 1)

	def test_create_new_requires_phone_for_new_truck(self):
		with self.assertRaises(frappe.ValidationError):
			quick_create.create_cn_supplier("粤B 60002", None, "haydovchi")

	def test_create_new_rejects_truck_on_road(self):
		driver = quick_create.create_cn_supplier("粤B 60003", "+8613800138000", "haydovchi")
		make_order_detail(self.order.name, furalar=[{"xitoy_haydovchi": driver, "xitoy_mashina_nomeri": "粤B60003"}])
		with self.assertRaises(frappe.ValidationError) as ctx:
			quick_create.create_cn_supplier("粤B 60003", None, "haydovchi")
		self.assertIn("Yo'ldagi furaga qo'shish", str(ctx.exception))

	def test_today_tracking_rows_for_trucks_on_road(self):
		od = make_order_detail(
			self.order.name,
			furalar=[{"xitoy_mashina_nomeri": "_TFTA"}, {"xitoy_mashina_nomeri": "_TFTB"}, {"xitoy_mashina_nomeri": "_TFTC"}],
		)
		frappe.db.set_value("Order Detail Fura", od.furalar[0].name, "fakt_kelish_sanasi", today())  # A omborda
		od.reload()
		od.append("kunlik_kuzatuv", {"fura": "_TFTB", "sana": today(), "qayerdaligi": "Urumchi"})  # B — bugun bor
		od.append("kunlik_kuzatuv", {"fura": "_TFTC", "sana": add_days(today(), -1), "qayerdaligi": "Lanzhou"})  # C — kecha
		od.save(ignore_permissions=True)
		rows = od_module.bugungi_kuzatuv(od.name)
		self.assertEqual([r["fura"] for r in rows], ["_TFTC"])
		self.assertEqual(rows[0]["sana"], today())
		self.assertTrue(rows[0]["vaqt"])
