"""2026-12-09: Truck Dispatch'da GPS ID qo'lda kiritilmaydi (omborchi ortishda kiritadi va u
Truck Dispatch'ga ko'chiriladi); omborchi rasmni faqat kameradan oladi (galereya/fayl emas)."""

import frappe
from logistika.testing import LogistikaTestCase as FrappeTestCase


class TestKameraGps(FrappeTestCase):
	def test_truck_dispatch_gps_not_entered_by_hand(self):
		df = frappe.get_meta("Truck Dispatch").get_field("gps_device_id")
		self.assertTrue(df.hidden)
		self.assertTrue(df.read_only)

	def test_omborchi_photo_only_from_camera(self):
		js = open(frappe.get_app_path("logistika", "erp_for_logistics", "page", "omborchi_telefon", "omborchi_telefon.js")).read()
		tag = next(line for line in js.splitlines() if "omb-camera" in line and "<input" in line)
		self.assertIn('capture="environment"', tag)
		self.assertNotIn("multiple", tag)  # iPhone'da multiple bo'lsa galereya menyusi ochiladi
		self.assertIn("lastModified", js)  # eski (galereyadagi) rasm rad etiladi
