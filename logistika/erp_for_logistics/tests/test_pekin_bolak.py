"""Pekin list o'qish (2026-12-10, prod Error Log "Kimi javobidagi JSON buzilgan", PDF bo'lak 2/3): bo'lakda
qator ko'p bo'lsa Kimi javobi oxirigacha kelmaydi (JSON kesiladi). Endi shunday bo'lak ikkiga bo'linib
qayta o'qiladi — qatorlar yo'qolmaydi va takrorlanmaydi."""

import json
from unittest.mock import patch

import frappe
from logistika.testing import LogistikaTestCase as FrappeTestCase

from logistika.erp_for_logistics import pekin_list_import as pli

HEADER = "Part name | Qty | Boxes | N.W."


def body(n):
	return [f"Part-{i} | 10 | 1 | 5" for i in range(n)]


def fake_kimi(limit):
	"""`limit` tadan ko'p qatorli bo'lakka — kesilgan JSON (javob sig'madi)."""
	calls = []

	def kimi(messages, **kwargs):
		text = messages[-1]["content"]
		parts = [line.split(" | ")[0] for line in text.splitlines() if line.startswith("Part-")]
		calls.append(len(parts))
		if len(parts) > limit:
			return '{"rows": [{"part_name": "Part-0", "quantity": 10'
		return json.dumps({"rows": [{"part_name": p, "quantity": 10, "total_boxes": 1, "net_weight": 5} for p in parts]})

	return kimi, calls


class TestPekinBolak(FrappeTestCase):
	def tearDown(self):
		patch.stopall()

	def test_truncated_answer_split_in_half_and_reread(self):
		kimi, calls = fake_kimi(20)
		patch.object(pli, "kimi_chat", side_effect=kimi).start()
		rows = pli._parse_chunk("\n".join([HEADER, *body(40)]), header=HEADER)
		self.assertEqual([r["part_name"] for r in rows], [f"Part-{i}" for i in range(40)])
		self.assertEqual(calls, [40, 20, 20])  # kesilgan javobda qayta urinmasdan bo'linadi

	def test_header_repeated_in_both_halves(self):
		seen = []

		def kimi(messages, **kwargs):
			text = messages[-1]["content"]
			seen.append(text.splitlines()[0])
			if text.count("Part-") > 2:
				return '{"rows": ['
			return json.dumps({"rows": [{"part_name": line.split(" | ")[0], "quantity": 1} for line in text.splitlines() if line.startswith("Part-")]})

		patch.object(pli, "kimi_chat", side_effect=kimi).start()
		rows = pli._parse_chunk("\n".join([HEADER, *body(4)]), header=HEADER)
		self.assertEqual(len(rows), 4)
		self.assertEqual(seen, [HEADER, HEADER, HEADER])

	def test_pdf_page_without_header_split_by_lines(self):
		kimi, calls = fake_kimi(10)
		patch.object(pli, "kimi_chat", side_effect=kimi).start()
		rows = pli._parse_chunk("\n".join(body(30)))
		self.assertEqual(sorted(r["part_name"] for r in rows), sorted(f"Part-{i}" for i in range(30)))

	def test_too_small_chunk_still_fails(self):
		patch.object(pli, "kimi_chat", return_value='{"rows": [').start()
		patch("frappe.log_error").start()
		with self.assertRaises(pli.PekinJsonError):
			pli._parse_chunk("\n".join([HEADER, *body(2)]), header=HEADER)

	def test_parse_text_passes_header_for_tables(self):
		kimi, calls = fake_kimi(15)
		patch.object(pli, "kimi_chat", side_effect=kimi).start()
		rows = pli.parse_text("\n".join([HEADER, *body(25)]))
		self.assertEqual(len(rows), 25)
