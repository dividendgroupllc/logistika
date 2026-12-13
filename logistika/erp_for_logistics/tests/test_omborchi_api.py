"""Omborchi telefon sahifasi API (2026-11-29): fura tanlash → qoralama hujjat, vazn va fakt
sonlarini saqlash, rasm qo'shish, tasdiqlash."""

from unittest.mock import patch

import frappe
from frappe.utils.file_manager import save_file

from logistika.erp_for_logistics import omborchi
from logistika.erp_for_logistics.tests import test_tannarx as base

KZ = base.KZ_A


class TestOmborchiApi(base.TestTannarx):
	def photo(self, doctype, name, label="r.jpg"):
		from io import BytesIO

		from PIL import Image

		buf = BytesIO()
		Image.new("RGB", (4, 4), (len(name) % 255, 10, 20)).save(buf, "JPEG")
		return save_file(label, buf.getvalue(), doctype, name, is_private=1).file_url

	def test_start_intake_pulls_items_and_reuses_draft(self):
		od = self._od(20)
		self.assertIn(base.PLATE, omborchi.home()["trucks"])
		name = omborchi.start_intake(base.PLATE)
		doc = omborchi.get_doc("Warehouse Intake", name)
		self.assertEqual(doc["fura"], base.PLATE)
		self.assertTrue(doc["rows"])
		self.assertEqual(doc["rows"][0]["order"], od.name)
		self.assertEqual(omborchi.start_intake(base.PLATE), name)  # qoralama qayta ochiladi
		self.assertIn(name, [d["name"] for d in omborchi.home()["drafts"]])

	def test_save_values_whitelist_only(self):
		self._od(20)
		name = omborchi.start_intake(base.PLATE)
		row = omborchi.get_doc("Warehouse Intake", name)["rows"][0]
		omborchi.save_values("Warehouse Intake", name, frappe.as_json({"fields": {"kirish_vazni": 41.5, "ombor": "X", "tannarx_je": "Y"}, "rows": {row["name"]: 7}}))
		doc = frappe.get_doc("Warehouse Intake", name)
		self.assertEqual(doc.kirish_vazni, 41.5)
		self.assertNotEqual(doc.ombor, "X")
		self.assertFalse(doc.tannarx_je)
		self.assertEqual(doc.items[0].fakt_qty, 7)

	def test_add_photo_requires_own_attached_file(self):
		self._od(20)
		name = omborchi.start_intake(base.PLATE)
		url = self.photo("Warehouse Intake", name)
		omborchi.add_photo("Warehouse Intake", name, "Kirish", url, 43.2, 76.9)
		photos = omborchi.get_doc("Warehouse Intake", name)["rasmlar"]
		self.assertEqual([(p["bosqich"], p["rasm"]) for p in photos], [("Kirish", url)])
		with self.assertRaises(frappe.ValidationError):
			omborchi.add_photo("Warehouse Intake", name, "Kirish", "/private/files/begona.jpg")
		with self.assertRaises(frappe.ValidationError):
			omborchi.add_photo("Warehouse Intake", name, "Noma'lum", url)

	# 2026-12-13: tushirish va ortishda "Yuk rasmi" — bir yo'la 20–30 tagacha (galereyadan ham).
	def test_bulk_cargo_photos(self):
		self._od(20)
		name = omborchi.start_intake(base.PLATE)
		urls = [self.photo("Warehouse Intake", name, f"y{i}.jpg") for i in range(3)]
		data = omborchi.add_photos("Warehouse Intake", name, omborchi.YUK_RASMI, frappe.as_json([{"url": u, "lat": 43.2, "lng": 76.9} for u in urls]))
		self.assertEqual([p["rasm"] for p in data["rasmlar"] if p["bosqich"] == omborchi.YUK_RASMI], urls)
		self.assertIn(omborchi.YUK_RASMI, omborchi.BOSQICHLAR["KZ Truck Loading"])
		self.assertIn(omborchi.YUK_RASMI, frappe.get_meta("Ombor Rasm").get_field("bosqich").options.split("\n"))
		with self.assertRaises(frappe.ValidationError):
			omborchi.add_photos("Warehouse Intake", name, omborchi.YUK_RASMI, frappe.as_json([{"url": "/private/files/begona.jpg"}]))
		with self.assertRaises(frappe.ValidationError):
			omborchi.add_photos("Warehouse Intake", name, "Noma'lum", frappe.as_json([{"url": urls[0]}]))

	def test_bulk_cargo_photos_limit(self):
		self._od(20)
		name = omborchi.start_intake(base.PLATE)
		urls = [self.photo("Warehouse Intake", name, f"y{i}.jpg") for i in range(3)]
		with patch.object(omborchi, "YUK_RASMI_MAX", 2):
			omborchi.add_photos("Warehouse Intake", name, omborchi.YUK_RASMI, frappe.as_json([{"url": urls[0]}, {"url": urls[1]}]))
			with self.assertRaises(frappe.ValidationError):
				omborchi.add_photos("Warehouse Intake", name, omborchi.YUK_RASMI, frappe.as_json([{"url": urls[2]}]))

	def test_page_uploads_many_cargo_photos(self):
		js = open(frappe.get_app_path("logistika", "erp_for_logistics", "page", "omborchi", "omborchi.js")).read()
		self.assertIn("logistika.erp_for_logistics.omborchi.add_photos", js)
		self.assertIn('class="omb-gallery" accept="image/*" multiple', js)

	def test_submit_intake_then_loading(self):
		od = self._od(20)
		name = omborchi.start_intake(base.PLATE)
		omborchi.submit("Warehouse Intake", name)
		self.assertTrue(frappe.db.exists("Ombor Harakati", {"reference_name": name}))
		frappe.get_doc({"doctype": "Truck Dispatch", "order": od.order, "mashina_raqami": KZ}).insert(ignore_permissions=True)
		self.assertIn({"order": od.order, "kz_truck": KZ}, [{"order": o["order"], "kz_truck": o["kz_truck"]} for o in omborchi.kz_options()])
		kzl = omborchi.start_loading(od.order, KZ)
		data = omborchi.get_doc("KZ Truck Loading", kzl)
		self.assertTrue(data["rows"])
		omborchi.save_values("KZ Truck Loading", kzl, frappe.as_json({"fields": {"bosh_vazn": 15, "chiqish_vazn": 30}, "rows": {r["name"]: r["quantity"] for r in data["rows"]}}))
		data = omborchi.get_doc("KZ Truck Loading", kzl)
		self.assertEqual(data["tarozi_yuk_vazni"], 15)
		self.assertGreater(data["hisob_tonna"], 0)
		omborchi.submit("KZ Truck Loading", kzl)
		self.assertEqual(frappe.db.get_value("KZ Truck Loading", kzl, "docstatus"), 1)

	def test_role_required(self):
		with patch.object(omborchi.frappe, "get_roles", return_value=["Zakaz oluvchi"]):
			with self.assertRaises(frappe.PermissionError):
				omborchi.home()


for _name in dir(base.TestTannarx):
	if _name.startswith("test_") and _name not in TestOmborchiApi.__dict__:
		setattr(TestOmborchiApi, _name, None)
