"""Truck Dispatch hujjatlari (2026-12-12): prava, tex passport, skat va ruxsat bitta faylda keladi — bitta joyga
yuklanadi. LD va Xitoy Eksport Paketi formasida shu order + KZ furaning Truck Dispatch hujjatlari havola bo'lib
chiqadi; Truck Dispatch'ni o'qiy olmaydigan xodimga yopiq fayl shu LD / paket huquqi bilan beriladi."""

import frappe

from logistika.erp_for_logistics import td_hujjat
from logistika.erp_for_logistics.tests import test_tannarx as base

PDF = b"_t prava, tex passport, skat, ruxsat"
LD = "Logistic Documentation"
XEP = "Xitoy Eksport Paketi"
TD = "Truck Dispatch"
LD_USER = "_t_tdh_ilb@test.uz"


class TestTdHujjat(base.TestTannarx):
	def setUp(self):
		super().setUp()
		self.ld = self._ld(base.KZ_A, [])
		self.xep = frappe.db.get_value(XEP, {"order": self.order.name, "kz_truck": base.KZ_A})
		if not self.xep:
			doc = frappe.get_doc({"doctype": XEP, "order": self.order.name, "kz_truck": base.KZ_A})
			doc.flags.ignore_mandatory = True
			self.xep = doc.insert(ignore_permissions=True).name
		self.td = frappe.db.get_value(TD, {"order": self.order.name, "mashina_raqami": base.KZ_A})
		if not self.td:
			doc = frappe.get_doc({"doctype": TD, "name": "_T TDH TD1", "hujjat_sanasi": frappe.utils.today(), "order": self.order.name, "mashina_raqami": base.KZ_A})
			doc.db_insert()
			self.td = doc.name
		f = frappe.get_doc(
			{"doctype": "File", "file_name": "_t_tdh.txt", "content": PDF, "is_private": 1, "attached_to_doctype": TD, "attached_to_name": self.td}
		).insert(ignore_permissions=True)
		self.url = f.file_url
		frappe.db.set_value(TD, self.td, {"hujjatlar_fayl": self.url, "prava": None, "teh_passport": None, "skat_hujjat": None, "ruxsat_guvohnomasi": None})

	def tearDown(self):
		frappe.set_user("Administrator")
		super().tearDown()

	def test_single_upload_field(self):
		meta = frappe.get_meta(TD)
		self.assertEqual(meta.get_field("hujjatlar_fayl").fieldtype, "Attach")
		for old in ("prava", "teh_passport", "skat_hujjat", "ruxsat_guvohnomasi"):
			self.assertEqual(meta.get_field(old).depends_on, f"eval:doc.{old}", old)  # eski — faqat to'ldirilgan bo'lsa

	def test_ld_and_package_show_dispatch_documents(self):
		for doctype, name in ((LD, self.ld.name), (XEP, self.xep)):
			res = td_hujjat.hujjatlar(doctype, name)
			self.assertEqual(res["truck_dispatch"], self.td, doctype)
			self.assertEqual([f["url"] for f in res["fayllar"]], [self.url], doctype)  # o'qiy oladi — to'g'ridan-to'g'ri

	def test_reader_without_dispatch_access_gets_file_through_document(self):
		if not frappe.db.exists("User", LD_USER):
			frappe.get_doc({"doctype": "User", "email": LD_USER, "first_name": "LD", "send_welcome_email": 0, "roles": [{"role": "Ichki logistika bo'limi"}]}).insert(
				ignore_permissions=True
			)
		frappe.db.set_value(TD, self.td, "owner", "Administrator")
		frappe.set_user(LD_USER)
		if frappe.has_permission(TD, "read", doc=self.td):
			self.skipTest("bu rol Truck Dispatch'ni o'qiydi")
		link = td_hujjat.hujjatlar(LD, self.ld.name)["fayllar"][0]["url"]
		self.assertIn("td_hujjat.fayl", link)
		td_hujjat.fayl(LD, self.ld.name, self.url)
		self.assertEqual(frappe.safe_decode(frappe.local.response.filecontent), frappe.safe_decode(PDF))

	def test_foreign_file_not_served(self):
		with self.assertRaises(frappe.PermissionError):
			td_hujjat.fayl(LD, self.ld.name, "/private/files/boshqa.pdf")

	def test_needs_document_read(self):
		frappe.set_user("Guest")
		with self.assertRaises(frappe.PermissionError):
			td_hujjat.hujjatlar(LD, self.ld.name)

	def test_plan_copies_single_file(self):
		from logistika.erp_for_logistics import kz_reja

		self.assertIn("hujjatlar_fayl", kz_reja.SHARED_TD_FIELDS)

	def test_forms_render_panel_and_broker_allowed(self):
		from logistika.erp_for_logistics import ld_ruxsat

		for folder in ("logistic_documentation", "xitoy_eksport_paketi"):
			js = open(frappe.get_app_path("logistika", "erp_for_logistics", "doctype", folder, f"{folder}.js")).read()
			self.assertIn("logistika.td_hujjat.panel", js, folder)
		self.assertIn("logistika.erp_for_logistics.td_hujjat.", ld_ruxsat.ALLOWED_PREFIXES)

	# 2026-12-14: fayl ostida 10 tagacha rasm (Truck Dispatch Rasm) — LD / paketda fayl bilan birga.
	def _photo(self, i):
		from io import BytesIO

		from PIL import Image

		buf = BytesIO()
		Image.new("RGB", (4, 4), (i * 40, 10, 20)).save(buf, "PNG")
		self.photo_bytes = getattr(self, "photo_bytes", []) + [buf.getvalue()]
		return frappe.get_doc(
			{"doctype": "File", "file_name": f"_t_tdh_{i}.png", "content": buf.getvalue(), "is_private": 1, "attached_to_doctype": TD, "attached_to_name": self.td}
		).insert(ignore_permissions=True).file_url

	def test_photos_shown_with_documents(self):
		urls = [self._photo(i) for i in range(2)]
		for i, url in enumerate(urls, 1):
			frappe.get_doc({"doctype": "Truck Dispatch Rasm", "parent": self.td, "parenttype": TD, "parentfield": "hujjat_rasmlari", "idx": i, "rasm": url}).db_insert()
		res = td_hujjat.hujjatlar(LD, self.ld.name)
		self.assertEqual([f["url"] for f in res["fayllar"]], [self.url, *urls])
		self.assertEqual(res["fayllar"][1]["label"], "Rasm 1")
		td_hujjat.fayl(LD, self.ld.name, urls[1])  # paket / LD huquqi bilan ham beriladi
		self.assertEqual(frappe.local.response.filecontent, self.photo_bytes[1])

	def test_at_most_ten_photos(self):
		from logistika.erp_for_logistics.doctype.truck_dispatch.truck_dispatch import MAX_RASM

		self.assertEqual(MAX_RASM, 10)
		self.assertEqual(frappe.get_meta(TD).get_field("hujjat_rasmlari").options, "Truck Dispatch Rasm")
		doc = frappe.get_doc(TD, self.td)
		for i in range(11):
			doc.append("hujjat_rasmlari", {"rasm": f"/private/files/_t_{i}.jpg"})
		with self.assertRaises(frappe.ValidationError):
			doc.validate_rasmlar()

	def test_form_has_multi_photo_upload(self):
		js = open(frappe.get_app_path("logistika", "erp_for_logistics", "doctype", "truck_dispatch", "truck_dispatch.js")).read()
		self.assertIn("allow_multiple: true", js)
		self.assertIn('logistika.ombor_rasm.galereya(frm, "hujjat_rasmlari")', js)


for _name in [n for n in dir(base.TestTannarx) if n.startswith("test_")]:
	if _name not in vars(TestTdHujjat):
		setattr(TestTdHujjat, _name, None)
