# Frappe v16 (2026-12-13): has_permission hook None qaytarsa — rad (v15'da "e'tirozim yo'q" edi).
# Prodda v16'ga o'tilgach LD va har qanday fayl System Manager'ga ham 403 berdi. Hook'lar rad
# qilmaganda aniq True qaytarishi kerak.

import frappe
from logistika.testing import LogistikaTestCase as FrappeTestCase

from logistika.erp_for_logistics import ld_ruxsat


class TestRuxsatV16(FrappeTestCase):
	def test_ld_hook_returns_true_for_internal_user(self):
		doc = frappe._dict(doctype=ld_ruxsat.DOCTYPE, broker=None)
		self.assertIs(ld_ruxsat.has_permission(doc, "read", user="Administrator"), True)

	def test_file_hook_returns_true_for_ordinary_file(self):
		doc = frappe._dict(doctype="File", attached_to_doctype="Order", attached_to_name="X", file_url="/private/files/a.pdf")
		self.assertIs(ld_ruxsat.file_permission(doc, "read", user="Administrator"), True)

	def test_file_hook_true_for_unattached_file(self):
		doc = frappe._dict(doctype="File", attached_to_doctype=None, attached_to_name=None, file_url="/files/b.png")
		self.assertIs(ld_ruxsat.file_permission(doc, "read", user="Administrator"), True)
