"""Pekin listlar sahifasi (2026-12-10): Ichki logistika bo'limi xodimi uchun — Order Detail bo'yicha
guruhlangan (Akfalight-4 → bosilsa uning furalari va har furadagi yuklangan pekin listlar). Pekin listi
bor furaga ham yana pekin list qo'shiladi (bitta zavodning bir nechta pekin listi bo'ladi)."""

import frappe
from logistika.testing import LogistikaTestCase as FrappeTestCase

from logistika.erp_for_logistics import pekin_listlar
from logistika.erp_for_logistics.doctype.order_detail.test_order_detail import make_order_detail, pekin_rows
from logistika.erp_for_logistics.tests.utils import make_order, setup_logistika_settings

F1, F2 = "_T PL F1", "_T PL F2"


def declaration(od, plate, raqam, *weights):
	return frappe.get_doc(
		{"doctype": "Ichki Deklaratsiya", "order_detail": od.name, "xitoy_mashina_nomeri": plate, "pekin_raqami": raqam, "pekin_list": pekin_rows(*weights)}
	).insert(ignore_permissions=True)


class TestPekinListlar(FrappeTestCase):
	def setUp(self):
		frappe.db.savepoint("pekin_listlar")
		setup_logistika_settings()
		self.od = make_order_detail(make_order().name, furalar=[{"xitoy_mashina_nomeri": F1}, {"xitoy_mashina_nomeri": F2}])
		self.d1 = declaration(self.od, F1, "_T-PL-001", (1000, 2))
		self.d2 = declaration(self.od, F1, "_T-PL-002", (500, 1), (250, 1))

	def tearDown(self):
		frappe.db.rollback(save_point="pekin_listlar")

	def group(self, **kw):
		return next((g for g in pekin_listlar.get_data(**kw)["groups"] if g["order_detail"] == self.od.name), None)

	def set_holat(self, plate, holat):
		frappe.db.set_value("Order Detail Fura", {"parent": self.od.name, "xitoy_mashina_nomeri": plate}, "fura_holati", holat)

	def test_order_detail_groups_trucks_and_their_pekin_lists(self):
		g = self.group()
		self.assertEqual((g["order"], g["kliyent"], g["pekin_soni"], g["bosh_furalar"]), (self.od.order, self.od.kliyent, 2, 1))
		self.assertEqual([f["fura"] for f in g["furalar"]], [F1, F2])
		f1, f2 = g["furalar"]
		self.assertEqual([p["name"] for p in f1["pekin"]], [self.d1.name, self.d2.name])
		self.assertEqual([(p["raqam"], p["qatorlar"]) for p in f1["pekin"]], [("_T-PL-001", 1), ("_T-PL-002", 2)])
		self.assertAlmostEqual(f1["tonna"], 1.75)
		self.assertAlmostEqual(g["tonna"], 1.75)
		self.assertEqual(f2["pekin"], [])

	def test_active_filter_hides_finished_order_details(self):
		declaration(self.od, F2, "_T-PL-003", (100, 1))
		self.set_holat(F1, "KZ'ga ortildi")
		self.set_holat(F2, "KZ'ga ortildi")
		self.assertIsNone(self.group(holat="faol"))
		self.assertIsNotNone(self.group(holat="hammasi"))
		self.set_holat(F2, "Yo'lda")
		self.assertIsNotNone(self.group(holat="faol"))

	def test_search_by_truck_factory_number_or_client(self):
		self.assertIsNotNone(self.group(qidiruv="pl-002"))
		self.assertIsNotNone(self.group(qidiruv=F2.lower()))
		self.assertIsNone(self.group(qidiruv="_t yo'q narsa"))

	def test_requires_pekin_list_read_permission(self):
		frappe.set_user("Guest")
		try:
			with self.assertRaises(frappe.PermissionError):
				pekin_listlar.get_data()
		finally:
			frappe.set_user("Administrator")

	def test_upload_flag_follows_role(self):
		self.assertIn("pekin_yuklash", pekin_listlar.get_data())

	# ---------- yangi pekin list: pekin listi bor furaga ham ----------
	def test_truck_with_pekin_list_still_offered_while_on_the_way(self):
		from logistika.erp_for_logistics.api import order_detail_plates, undeclared_order_details

		self.assertEqual(order_detail_plates(self.od.name), [F2, F1])  # pekin listsiz birinchi
		declaration(self.od, F2, "_T-PL-003", (100, 1))
		names = [r[0] for r in undeclared_order_details("Order Detail", self.od.name, "name", 0, 20, {})]
		self.assertEqual(names, [self.od.name])
		self.set_holat(F1, "KZ'ga ortildi")
		self.assertEqual(order_detail_plates(self.od.name), [F2])
		self.set_holat(F2, "Omborda")
		self.assertEqual(order_detail_plates(self.od.name), [])
		self.assertEqual([r[0] for r in undeclared_order_details("Order Detail", self.od.name, "name", 0, 20, {})], [])

	def test_page_and_entry_points(self):
		page = frappe.get_doc("Page", "pekin-listlar")
		self.assertEqual({r.role for r in page.roles} >= {"Ichki logistika bo'limi", "System Manager"}, True)
		od_js = open(frappe.get_app_path("logistika", "erp_for_logistics", "doctype", "order_detail", "order_detail.js")).read()
		self.assertIn("logistika.pekin_open", od_js)
		list_js = open(frappe.get_app_path("logistika", "erp_for_logistics", "doctype", "ichki_deklaratsiya", "ichki_deklaratsiya_list.js")).read()
		self.assertIn('"pekin-listlar"', list_js)
