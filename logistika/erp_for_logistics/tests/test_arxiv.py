"""Arxivni yuklab olmasdan ochish (2026-12-11): peregruz ma'lumoti (换装信息) ko'pincha .zip / .rar bo'lib keladi —
bosilsa brauzer kompyuterga yuklab olardi. Endi ichidagi fayllar ro'yxati oynada; rasm / PDF shu yerda ochiladi,
Excel — jadval bo'lib ko'rinadi. Fayl huquqi — Frappe File huquqi (biriktirilgan hujjatni o'qiy olsa)."""

import base64
import io
import shutil
import zipfile
from unittest.mock import patch

import frappe
from logistika.testing import LogistikaTestCase as FrappeTestCase

from logistika.erp_for_logistics import arxiv

PNG = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg==")


def xlsx_bytes():
	from openpyxl import Workbook

	wb = Workbook()
	ws = wb.active
	ws.title = "换装"
	ws.append(["车牌", "件数"])
	ws.append(["豫HP0123", 14])
	out = io.BytesIO()
	wb.save(out)
	return out.getvalue()


def zip_bytes(gbk=False):
	out = io.BytesIO()
	with zipfile.ZipFile(out, "w") as z:
		z.writestr("abcd.xlsx" if gbk else "换装信息.xlsx", xlsx_bytes())
		z.writestr("rasm/1.png", PNG)
		z.writestr("izoh.docx", b"docx")
	data = out.getvalue()
	if gbk:  # Windows (Xitoy) arxivchisi: nom GBK'da, UTF-8 belgisi yo'q
		data = data.replace(b"abcd.xlsx", "测试.xlsx".encode("gbk"))
	return data


class TestArxiv(FrappeTestCase):
	def setUp(self):
		frappe.db.savepoint("arxiv")
		self.todo = frappe.get_doc({"doctype": "ToDo", "description": "_t arxiv"}).insert(ignore_permissions=True)

	def tearDown(self):
		frappe.set_user("Administrator")
		frappe.db.rollback(save_point="arxiv")

	def file(self, name, content):
		return (
			frappe.get_doc(
				{"doctype": "File", "file_name": name, "content": content, "is_private": 1, "attached_to_doctype": "ToDo", "attached_to_name": self.todo.name}
			)
			.insert(ignore_permissions=True)
			.file_url
		)

	def test_lists_files_inside(self):
		url = self.file("_t_peregruz.zip", zip_bytes())
		result = arxiv.tarkib(url)
		self.assertEqual([(f["nom"], f["tur"]) for f in result["fayllar"]], [("换装信息.xlsx", "jadval"), ("rasm/1.png", "rasm"), ("izoh.docx", "boshqa")])
		self.assertEqual(result["yuklab_olish"], url)

	def test_chinese_names_from_windows_archives(self):
		url = self.file("_t_gbk.zip", zip_bytes(gbk=True))
		self.assertEqual(arxiv.tarkib(url)["fayllar"][0]["nom"], "测试.xlsx")

	def test_opens_entry_inline(self):
		url = self.file("_t_peregruz.zip", zip_bytes())
		arxiv.ochish(url, 1)
		self.assertEqual(frappe.local.response.filecontent, PNG)
		self.assertEqual(frappe.local.response.filename, "1.png")
		self.assertEqual(frappe.local.response.display_content_as, "inline")

	def test_excel_shown_as_table(self):
		url = self.file("_t_peregruz.zip", zip_bytes())
		sheets = arxiv.jadval(url, 0)["varaqlar"]
		self.assertEqual(sheets[0]["nom"], "换装")
		self.assertEqual(sheets[0]["qatorlar"], [["车牌", "件数"], ["豫HP0123", "14"]])

	def test_only_archives(self):
		url = self.file("_t_rasm.png", PNG)
		with self.assertRaises(frappe.ValidationError):
			arxiv.tarkib(url)

	def test_needs_file_access(self):
		url = self.file("_t_peregruz.zip", zip_bytes())
		frappe.set_user("Guest")
		with self.assertRaises(frappe.PermissionError):
			arxiv.tarkib(url)

	def test_rar_through_bsdtar(self):
		if not shutil.which("bsdtar"):
			self.skipTest("bsdtar yo'q")
		url = self.file("_t_peregruz.rar", zip_bytes())  # bsdtar formatni tarkibidan aniqlaydi
		names = [f["nom"] for f in arxiv.tarkib(url)["fayllar"]]
		self.assertIn("rasm/1.png", names)
		arxiv.ochish(url, names.index("rasm/1.png"))
		self.assertEqual(frappe.local.response.filecontent, PNG)

	def test_rar_without_tool_says_what_to_install(self):
		url = self.file("_t_peregruz.rar", zip_bytes())
		with patch.object(arxiv.shutil, "which", return_value=None):
			with self.assertRaises(frappe.ValidationError) as e:
				arxiv.tarkib(url)
		self.assertIn("libarchive-tools", str(e.exception))

	def test_desk_opens_archives_in_dialog(self):
		from logistika import hooks

		self.assertTrue(any("js/arxiv.js" in js for js in hooks.app_include_js))
		js = open(frappe.get_app_path("logistika", "public", "js", "arxiv.js")).read()
		self.assertIn("arxiv.tarkib", js)
		self.assertIn("arxiv.jadval", js)
