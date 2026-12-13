"""Mix zakaz — zavod ustunini foydalanuvchi tanlaydi (2026-12-02): Excel'dan ustunlar (sarlavha +
namunalar) olinadi, tanlangan ustun Kimi'ga aniq aytiladi, shu ustundagi birlashgan matnli kataklar
qatorlarga tarqatiladi ("〃")."""

import base64
from unittest.mock import patch

import frappe
from logistika.testing import LogistikaTestCase as FrappeTestCase

from logistika.erp_for_logistics import pekin_list_import as pli
from logistika.erp_for_logistics.tests.test_pekin_sheet import xlsx

HEAD = ["Date in", "Name", "", "Unit", "Box /Bag", "Gross weight", "m3", "Factory", "Chinese supplier contact", ""]
ROWS = [
	["Loading List 10.11.2026 Mix Truck"],
	HEAD,
	["1/Nov", "RD fan", "空调电机", "pc", 33, 11157, 39.88, "Artel Konditsioner", "Allen 15205633388", "东曼"],
	["4/Nov", "Welding Rod", "焊条", "pcs", 1, 620, 0.38, "Artel Konditsioner", "Aimee +86-18067257167", "佳晟"],
	["1/Nov", "Termiz filter", "空气过滤器", "pcs", 1, 38, 0.42, "TP Konditsioner", None, None],
	["1/Nov", "fans", "风机配件", "pcs", 32, 1675, 12.8, "TP Konditsioner", None, None],
]
MERGE = {"packing": ["I4:I6", "J4:J6", "A1:J1"]}


def content():
	return base64.b64encode(xlsx([("packing", ROWS)], merge=MERGE)).decode()


class TestZavodUstuni(FrappeTestCase):
	def tearDown(self):
		patch.stopall()
		frappe.local.pekin_supplier = None

	def test_columns_with_samples_and_guess(self):
		res = pli.excel_columns(content(), "xlsx")
		cols = {c["index"]: c for c in res["columns"]}
		self.assertEqual(cols[8]["title"], "Chinese supplier contact")
		self.assertEqual(cols[8]["samples"][:2], ["Allen 15205633388", "Aimee +86-18067257167"])
		self.assertEqual(cols[9]["title"], "")  # sarlavhasiz ustun ham tanlanadi
		self.assertEqual(cols[9]["samples"][:2], ["东曼", "佳晟"])
		self.assertEqual(res["guess"], 8)

	def test_chosen_column_merged_cells_spread(self):
		text = pli._excel_text(base64.b64decode(content()), "xlsx", supplier_index=9)
		lines = text.splitlines()
		self.assertTrue(lines[-1].endswith("〃"))  # "fans" qatori — 佳晟 katagining davomi
		self.assertNotIn("〃", pli._excel_text(base64.b64decode(content()), "xlsx").splitlines()[-1])

	def test_hint_sent_to_kimi(self):
		seen = []

		def record(messages, **kwargs):
			seen.append(messages[0]["content"])
			return '{"rows": [{"part_name": "RD fan", "quantity": 33, "supplier": "东曼"}]}'

		patch.object(pli, "kimi_chat", side_effect=record).start()
		frappe.local.pekin_supplier = {"index": 9, "title": "", "samples": ["东曼", "佳晟"]}
		rows = pli._parse_chunk("x")
		self.assertIn("10-ustun", seen[0])
		self.assertIn("东曼", seen[0])
		self.assertEqual(rows[0]["supplier"], "东曼")
		frappe.local.pekin_supplier = None
		pli._parse_chunk("x")
		self.assertNotIn("10-ustun", seen[1])
