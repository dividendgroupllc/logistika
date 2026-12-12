"""Ombordan ortish rasmlari (2026-12-10): Xitoy Eksport Paketi va Logistic Documentation formasida shu
order + KZ furaning KZ Truck Loading rasmlari ko'rinadi. LD / paket xodimi ortish hujjatini o'qiy
olmasligi mumkin — yopiq rasm shu hujjat huquqi bilan beriladi (faqat o'sha ortishning rasmi)."""

import base64

import frappe

from logistika.erp_for_logistics import ombor_rasm
from logistika.erp_for_logistics.tests import test_tannarx as base

PNG = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg==")
LD = "Logistic Documentation"
XEP = "Xitoy Eksport Paketi"
LD_USER = "_t_rasm_ilb@test.uz"


class TestOrtishRasmlar(base.TestTannarx):
	def setUp(self):
		super().setUp()
		od = self._od(20)
		self._intake([(od, 100)])
		self.loading = self._loading(od, 100, base.KZ_A)
		self.url = self._photo(self.loading, "_t_ortish.png", "Ortish")
		self.ld = self._ld(base.KZ_A, [])
		self.xep = frappe.db.get_value(XEP, {"order": self.order.name, "kz_truck": base.KZ_A})
		if not self.xep:
			doc = frappe.get_doc({"doctype": XEP, "order": self.order.name, "kz_truck": base.KZ_A})
			doc.flags.ignore_mandatory = True
			self.xep = doc.insert(ignore_permissions=True).name

	def tearDown(self):
		frappe.set_user("Administrator")
		super().tearDown()

	def _photo(self, loading, file_name, bosqich):
		f = frappe.get_doc(
			{"doctype": "File", "file_name": file_name, "content": PNG, "is_private": 1, "attached_to_doctype": loading.doctype, "attached_to_name": loading.name}
		).insert(ignore_permissions=True)
		loading.append("rasmlar", {"bosqich": bosqich, "rasm": f.file_url}).db_insert()
		return f.file_url

	def test_ld_and_package_show_loading_photos(self):
		for doctype, name in ((LD, self.ld.name), (XEP, self.xep)):
			groups = ombor_rasm.ortish_rasmlari(doctype, name)
			self.assertEqual([g["kz_truck_loading"] for g in groups], [self.loading.name], doctype)
			self.assertEqual([r["bosqich"] for r in groups[0]["rasmlar"]], ["Ortish"])
			self.assertEqual(groups[0]["rasmlar"][0]["rasm"], self.url)  # o'qiy oladi — to'g'ridan-to'g'ri

	def test_package_shows_warehouse_loading_weight(self):
		"""2026-12-12: 报关部 (Xitoy eksport brokeri) ombordagi ortish og'irligini ko'rishi kerak — tarozi bo'yicha yuk,
		bo'sh / chiqish vazni va hisob bo'yicha tonna."""
		frappe.db.set_value("KZ Truck Loading", self.loading.name, {"bosh_vazn": 16.94, "chiqish_vazn": 28.8, "tarozi_yuk_vazni": 11.86})
		g = ombor_rasm.ortish_rasmlari(XEP, self.xep)[0]
		self.assertEqual((g["bosh_vazn"], g["chiqish_vazn"], g["tarozi_yuk_vazni"]), (16.94, 28.8, 11.86))
		self.assertEqual(g["jami_tonna"], frappe.db.get_value("KZ Truck Loading", self.loading.name, "jami_tonna"))

	def test_weight_shown_without_photos(self):
		frappe.db.delete("Ombor Rasm", {"parent": self.loading.name})
		frappe.db.set_value("KZ Truck Loading", self.loading.name, "tarozi_yuk_vazni", 11.86)
		g = ombor_rasm.ortish_rasmlari(XEP, self.xep)[0]
		self.assertEqual((g["rasmlar"], g["tarozi_yuk_vazni"]), ([], 11.86))

	def test_other_truck_photos_not_shown(self):
		other = self._ld(base.KZ_B, [])
		self.assertEqual(ombor_rasm.ortish_rasmlari(LD, other.name), [])

	def test_reader_without_loading_access_gets_photo_through_document(self):
		user = LD_USER
		if not frappe.db.exists("User", user):
			frappe.get_doc({"doctype": "User", "email": user, "first_name": "LD", "send_welcome_email": 0, "roles": [{"role": "Ichki logistika bo'limi"}]}).insert(ignore_permissions=True)
		frappe.db.set_value("KZ Truck Loading", self.loading.name, "owner", "Administrator")
		frappe.set_user(user)
		self.assertFalse(frappe.has_permission("KZ Truck Loading", "read", doc=self.loading.name))
		groups = ombor_rasm.ortish_rasmlari(LD, self.ld.name)
		link = groups[0]["rasmlar"][0]["rasm"]
		self.assertIn("ombor_rasm.rasm", link)
		ombor_rasm.rasm(LD, self.ld.name, self.url)
		self.assertEqual(frappe.local.response.filecontent, PNG)
		self.assertEqual(frappe.local.response.type, "download")

	def test_foreign_file_not_served(self):
		with self.assertRaises(frappe.PermissionError):
			ombor_rasm.rasm(LD, self.ld.name, "/private/files/boshqa.png")

	def test_needs_document_read(self):
		frappe.set_user("Guest")
		with self.assertRaises(frappe.PermissionError):
			ombor_rasm.ortish_rasmlari(LD, self.ld.name)

	def test_only_ld_and_package(self):
		with self.assertRaises(frappe.PermissionError):
			ombor_rasm.ortish_rasmlari("Order", self.order.name)

	def test_forms_render_gallery(self):
		for folder in ("logistic_documentation", "xitoy_eksport_paketi"):
			js = open(frappe.get_app_path("logistika", "erp_for_logistics", "doctype", folder, f"{folder}.js")).read()
			self.assertIn("logistika.ombor_rasm.ortish_paneli", js, folder)


# TestTannarx'ning o'z testlari shu yerda qayta ishlamasin.
for _name in [n for n in dir(base.TestTannarx) if n.startswith("test_")]:
	if _name not in vars(TestOrtishRasmlar):
		setattr(TestOrtishRasmlar, _name, None)
