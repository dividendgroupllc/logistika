"""PDF yuklash (2026-12-14): Frappe yuklangan PDF'da JavaScript bor-yo'qligini pypdf bilan tekshiradi; PDF
biroz nostandart bo'lsa (skaner / WeChat) pypdf yiqiladi va yuklash 500 beradi (LD-2026-00039 CMR). Endi
o'qib bo'lmagan PDF xom baytlar bo'yicha tekshiriladi: /JS yoki /JavaScript bo'lsa — rad, aks holda yuklanadi."""

import frappe
from frappe.utils.file_manager import save_file

from logistika.testing import LogistikaTestCase as FrappeTestCase

BROKEN = b"%PDF-1.4\n1 0 obj<<>>endobj\n%" + b"x" * 2000 + b"\ntrailer<<>>\n%%EOF\n"  # startxref yo'q


class TestPdfYuklash(FrappeTestCase):
	def setUp(self):
		frappe.db.savepoint("pdf_yuklash")

	def tearDown(self):
		frappe.db.rollback(save_point="pdf_yuklash")

	def test_unreadable_pdf_without_js_uploads(self):
		f = save_file("buzuq-cmr.pdf", BROKEN + frappe.generate_hash().encode(), None, None, is_private=1)
		self.assertTrue(frappe.db.exists("File", f.name))

	def test_unreadable_pdf_with_js_rejected(self):
		bad = BROKEN.replace(b"1 0 obj<<>>", b"1 0 obj<</S/JavaScript/JS(app.alert(1))>>")
		with self.assertRaises(frappe.ValidationError):
			save_file("js-cmr.pdf", bad, None, None, is_private=1)
