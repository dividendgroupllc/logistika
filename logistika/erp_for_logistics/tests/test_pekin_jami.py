"""Pekin list o'qish barqarorligi (2026-12-13, prod tahlili): bitta PDF har safar har xil o'qilgan
(1/3/4/10/14 qator) — kichik PDF sahifa rasmi bilan ham o'qiladi; hujjatdagi JAMI qatori bilan
solishtiriladi; qator topilmasa bir marta qayta o'qiladi."""

import base64
import json
import sys
from unittest.mock import MagicMock, patch

import frappe
from logistika.testing import LogistikaTestCase as FrappeTestCase

from logistika.erp_for_logistics import kimi_client
from logistika.erp_for_logistics import pekin_list_import as pli


def answer(rows, jami=None):
	data = {"rows": rows}
	if jami is not None:
		data["jami"] = jami
	return json.dumps(data)


ROWS = [
	{"part_name": "A", "total_boxes": 10, "gross_weight": 100, "volume_cbm": 1},
	{"part_name": "B", "total_boxes": 20, "gross_weight": 200, "volume_cbm": 2},
]


class TestPekinJami(FrappeTestCase):
	def tearDown(self):
		patch.stopall()

	def run_parse(self, kind="text", content="nom;joy\nA;10\nB;20"):
		publish = patch("frappe.publish_realtime").start()
		pli.start_pekin_parse(kind, content)
		return [c for c in publish.call_args_list if c.args[0] == pli.DONE_EVENT][0].args[1]

	def test_prompt_asks_for_total_and_heading_name(self):
		self.assertIn('"jami"', pli.SYSTEM_PROMPT)
		self.assertIn("品名", pli.SYSTEM_PROMPT)
		self.assertIn("N/M", pli.SYSTEM_PROMPT)

	def test_total_mismatch_warns(self):
		patch.object(pli, "kimi_chat", return_value=answer(ROWS, {"gross_weight": 400, "total_boxes": 30})).start()
		done = self.run_parse()
		self.assertEqual(len(done["rows"]), 2)
		self.assertEqual(len(done["ogohlantirish"]), 1)
		self.assertIn("400", done["ogohlantirish"][0])
		self.assertIn("300", done["ogohlantirish"][0])

	def test_total_match_no_warning(self):
		patch.object(pli, "kimi_chat", return_value=answer(ROWS, {"gross_weight": 300, "total_boxes": 30, "volume_cbm": 3})).start()
		self.assertEqual(self.run_parse()["ogohlantirish"], [])

	def test_no_total_no_warning(self):
		patch.object(pli, "kimi_chat", return_value=answer(ROWS)).start()
		self.assertEqual(self.run_parse()["ogohlantirish"], [])

	def test_grand_total_wins_over_page_subtotal(self):
		self.assertEqual(pli.total_warnings(ROWS, [{"gross_weight": 100}, {"gross_weight": 300}]), [])
		self.assertEqual(len(pli.total_warnings(ROWS, [{"gross_weight": 100}, {"gross_weight": 500}])), 1)

	def test_rounding_tolerated(self):
		self.assertEqual(pli.total_warnings(ROWS, [{"gross_weight": 300.4, "volume_cbm": 3.004}]), [])

	def test_zero_rows_read_again_once(self):
		kimi = patch.object(pli, "kimi_chat", side_effect=[answer([]), answer(ROWS[:1])]).start()
		done = self.run_parse()
		self.assertEqual([r["part_name"] for r in done["rows"]], ["A"])
		self.assertEqual(kimi.call_count, 2)

	def test_zero_rows_twice_fails(self):
		patch("frappe.log_error").start()
		kimi = patch.object(pli, "kimi_chat", return_value=answer([])).start()
		done = self.run_parse()
		self.assertIn("topilmadi", done["error"])
		self.assertEqual(kimi.call_count, 2)


def text_pdf(pages):
	reader = MagicMock()
	reader.pages = [MagicMock(extract_text=lambda i=i: f"PACKING LIST page {i} A 10 CTNS 100 KG") for i in range(pages)]
	return reader


class TestPekinSahifaRasmi(FrappeTestCase):
	def tearDown(self):
		patch.stopall()

	def test_small_text_pdf_gets_page_images(self):
		patch.object(pli, "PdfReader", return_value=text_pdf(2)).start()
		render = patch.object(pli, "_render_pages", return_value=["IMG0", "IMG1"]).start()
		content = pli._pdf_content(b"%PDF")
		self.assertEqual(content["images"], ["IMG0", "IMG1"])
		self.assertIn("page 1", content["text"])
		self.assertEqual(render.call_args.args[1], [0, 1])

	def test_large_pdf_stays_text(self):
		patch.object(pli, "PdfReader", return_value=text_pdf(pli.RENDER_MAX_PAGES + 1)).start()
		render = patch.object(pli, "_render_pages", return_value=["IMG"]).start()
		self.assertIsInstance(pli._pdf_content(b"%PDF"), str)
		render.assert_not_called()

	def test_without_renderer_stays_text(self):
		patch.object(pli, "PdfReader", return_value=text_pdf(1)).start()
		patch.object(pli, "_render_pages", return_value=[]).start()
		self.assertIsInstance(pli._pdf_content(b"%PDF"), str)

	def test_render_without_library_returns_nothing(self):
		with patch.dict(sys.modules, {"pypdfium2": None}):
			self.assertEqual(pli._render_pages(b"%PDF", [0]), [])

	def test_pages_and_text_sent_together_to_vision_model(self):
		calls = []

		def kimi(messages, **kwargs):
			calls.append((messages, kwargs))
			return answer(ROWS, {"gross_weight": 300})

		patch.object(pli, "kimi_chat", side_effect=kimi).start()
		patch.object(pli, "_pdf_content", return_value={"text": "A 10 CTNS 100 KG", "images": ["IMG0"]}).start()
		publish = patch("frappe.publish_realtime").start()
		pli.start_pekin_parse("pdf", base64.b64encode(b"%PDF").decode())
		done = [c for c in publish.call_args_list if c.args[0] == pli.DONE_EVENT][0].args[1]
		self.assertEqual(len(done["rows"]), 2)
		self.assertEqual(done["ogohlantirish"], [])
		self.assertEqual(len(calls), 1)
		messages, kwargs = calls[0]
		self.assertEqual(kwargs["model"], kimi_client.vision_model())
		parts = messages[-1]["content"]
		self.assertIn("A 10 CTNS 100 KG", parts[0]["text"])
		self.assertEqual(parts[1]["image_url"]["url"], "data:image/jpeg;base64,IMG0")

	def test_vision_failure_falls_back_to_text(self):
		def kimi(messages, **kwargs):
			if kwargs.get("model"):
				raise kimi_client.KimiTimeoutError("vaqt tugadi")
			return answer(ROWS)

		patch.object(pli, "kimi_chat", side_effect=kimi).start()
		rows = pli.parse_document({"text": "A 10 CTNS 100 KG", "images": ["IMG0"]})
		self.assertEqual([r["part_name"] for r in rows], ["A", "B"])
		self.assertTrue(frappe.get_meta("Kimi Settings"))


class TestPekinUmumiyNom(FrappeTestCase):
	"""Mahsulot nomi birlashgan katakda (2026-12-13, Akfalight-5 "塑料件" — 21 qatorga bitta nom): Kimi
	keyingi qatorlarga "〃" qaytaradi — nom oldingi qatordan olinadi."""

	def test_shared_name_copied_from_previous_row(self):
		rows = pli._spread_shared([
			{"part_name": "塑料件", "total_boxes": 102},
			{"part_name": "〃", "total_boxes": 1},
			{"part_name": "〃", "total_boxes": 150},
		])
		self.assertEqual([r["part_name"] for r in rows], ["塑料件", "塑料件", "塑料件"])

	def test_headless_shared_name_kept_for_user(self):
		# Bo'lak boshida (nom oldingi sahifada) — qator yo'qolmasin, xodim nomni o'zi yozadi.
		rows = pli._spread_shared([{"part_name": "〃", "total_boxes": 1}])
		self.assertEqual(rows[0]["part_name"], "〃")
