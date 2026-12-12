"""Pekin list fayli Ichki Deklaratsiyada (2026-12-12): Kimi o'qigan asl fayl (PDF / Excel / CSV) hujjat ichida
saqlanib qoladi — "Pekin list fayli" maydoni va biriktirma; keyin qaysi fayldan o'qilgani ko'rinadi.
Mix zakazda bitta fayl bir nechta pekin listga — har birida. Boshqa foydalanuvchining fayli biriktirilmaydi."""

import json

import frappe

from logistika.erp_for_logistics import pekin_yuklash
from logistika.erp_for_logistics.tests.test_pekin_yuklash import ID, PLATE, TestPekinYuklash, rows


def upload(name="_t_pekin.txt"):
	return frappe.get_doc({"doctype": "File", "file_name": name, "content": f"{name}:{frappe.generate_hash(length=6)}".encode(), "is_private": 1}).insert().file_url


def attached(name):
	return frappe.get_all("File", filters={"attached_to_doctype": ID, "attached_to_name": name, "attached_to_field": "pekin_fayl"}, pluck="file_url")


class TestPekinFayl(TestPekinYuklash):
	def save(self, od, file_url, replace=0, tonnes=4):
		return pekin_yuklash.save(od.name, PLATE, self.z1, json.dumps(rows(tonnes)), replace, "PL-1", file_url=file_url)

	def test_single_upload_keeps_file(self):
		od = self._od()
		url = upload()
		res = self.save(od, url)
		self.assertEqual(frappe.db.get_value(ID, res["name"], "pekin_fayl"), url)
		self.assertEqual(attached(res["name"]), [url])

	def test_replace_keeps_new_file(self):
		od = self._od()
		first = self.save(od, upload("_t_pl1.txt"))
		url2 = upload("_t_pl2.txt")
		self.save(od, url2, replace=1, tonnes=6)
		self.assertEqual(frappe.db.get_value(ID, first["name"], "pekin_fayl"), url2)
		self.assertIn(url2, attached(first["name"]))

	def test_mix_each_list_gets_file(self):
		od = self._mix()
		url = upload("_t_mix.txt")
		res = pekin_yuklash.save_mix(od.name, PLATE, self._mix_rows(("A", 1, self.z1, ""), ("B", 2, self.z2, "1687-3")), file_url=url)
		names = [s["name"] for s in res["saved"]]
		self.assertEqual(len(names), 2)
		for name in names:
			self.assertEqual(frappe.db.get_value(ID, name, "pekin_fayl"), url)
			self.assertEqual(attached(name), [url])

	def test_foreign_file_rejected(self):
		od = self._od()
		url = upload("_t_begona.txt")
		frappe.db.set_value("File", {"file_url": url}, "owner", "Guest")
		with self.assertRaises(frappe.PermissionError):
			self.save(od, url)

	def test_without_file_still_saves(self):
		od = self._od()
		res = self.save(od, None)
		self.assertFalse(frappe.db.get_value(ID, res["name"], "pekin_fayl"))

	def test_form_and_upload_dialogs(self):
		df = frappe.get_meta(ID).get_field("pekin_fayl")
		self.assertEqual((df.fieldtype, df.read_only), ("Attach", 1))
		js = open(frappe.get_app_path("logistika", "public", "js", "pekin_list_import.js")).read()
		self.assertIn("/api/method/upload_file", js)
		self.assertIn("file_url", js)
		od_js = open(frappe.get_app_path("logistika", "erp_for_logistics", "doctype", "order_detail", "order_detail.js")).read()
		self.assertEqual(od_js.count("file_url: file_url"), 2)  # bitta zavod va mix oynasi


for _name in [n for n in dir(TestPekinYuklash) if n.startswith("test_")]:
	if _name not in vars(TestPekinFayl):
		setattr(TestPekinFayl, _name, None)
