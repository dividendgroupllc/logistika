"""Pekin list yuklash: brauzer zavod ustunini tanlamasa (null) — Frappe uni "" qilib yuboradi;
start_pekin_parse yiqilmasligi kerak (prod, 2026-12-03/04: JSONDecodeError)."""

from logistika.testing import LogistikaTestCase as FrappeTestCase

from logistika.erp_for_logistics.pekin_list_import import _supplier_column


class TestPekinUstun(FrappeTestCase):
	def test_empty_or_broken_value_means_no_column(self):
		for value in ("", "null", "undefined", "   ", "{buzilgan", None):
			self.assertIsNone(_supplier_column(value), repr(value))

	def test_chosen_column_is_kept(self):
		value = '{"index": 3, "title": " Zavod  nomi ", "samples": ["A", "B"]}'
		self.assertEqual(_supplier_column(value), {"index": 3, "title": "Zavod nomi", "samples": ["A", "B"]})
