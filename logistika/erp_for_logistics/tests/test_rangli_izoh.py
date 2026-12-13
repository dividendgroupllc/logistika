"""Rangli ro'yxatlar (2026-12-07): Order'da "Javob kutilmoqda" va "Bekor qilingan" bir xil qizil edi —
endi farqli; har rangli ro'yxat tepasida qaysi rang nimani bildirishi (izoh) chiqadi."""

import re

import frappe
from logistika.testing import LogistikaTestCase as FrappeTestCase


def _read(*parts):
	return open(frappe.get_app_path("logistika", *parts)).read()


class TestRangliIzoh(FrappeTestCase):
	def test_order_waiting_and_cancelled_differ(self):
		js = _read("erp_for_logistics", "doctype", "order", "order_list.js")
		waiting = re.search(r'__\("Javob kutilmoqda"\), "([a-z-]+)"', js).group(1)
		cancelled = re.search(r'__\("Bekor qilingan"\), "([a-z-]+)"', js).group(1)
		self.assertNotEqual(waiting, cancelled)
		self.assertEqual(waiting, "orange")

	def test_order_passes_legend(self):
		js = _read("erp_for_logistics", "doctype", "order", "order_list.js")
		self.assertIn('legend: [', js)
		for label in ("Qoralama", "Tasdiqlangan", "Javob kutilmoqda", "Bekor qilingan"):
			self.assertIn(f'["{label}",', js, label)

	def test_every_rangli_list_renders_legend(self):
		js = _read("public", "js", "rangli_royxat.js")
		self.assertIn("logistika.rangli.legend = function", js)
		self.assertIn("rangli-izoh", js)
		self.assertRegex(js, r"logistika\.rangli\.legend\(listview, ")
