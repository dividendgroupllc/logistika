"""Pekin list o'qish jurnali (2026-12-02): har o'qish uchun yozuv — navbatga qo'yilgan, boshlangan,
tugagan vaqt, fayl turi va hajmi, bo'laklar soni, har bo'lak necha soniya, qayta urinishlar va
xato. O'qish cho'zilsa — prod'dan qaysi bosqichda turgani ko'rinadi."""

import json
from unittest.mock import patch

import frappe
from logistika.testing import LogistikaTestCase as FrappeTestCase

from logistika.erp_for_logistics import pekin_list_import
from logistika.erp_for_logistics.kimi_client import KimiTimeoutError

JURNAL = "Pekin Oqish Jurnali"
ANSWER = json.dumps({"rows": [{"part_name": "Radiator", "quantity": 10, "total_boxes": 2, "gross_weight": 100, "volume_cbm": 1}]})


def _text(lines=80):
	return "part_name,quantity,total_boxes,gross_weight,volume_cbm\n" + "\n".join(f"Radiator model {i:04d} long name,10,2,100,1" for i in range(lines))


class TestPekinJurnal(FrappeTestCase):
	def setUp(self):
		frappe.set_user("Administrator")
		patch.object(frappe, "publish_realtime").start()
		self.addCleanup(patch.stopall)

	def _run(self, token):
		pekin_list_import.start_pekin_parse("text", _text(), token=token)
		return frappe.get_doc(JURNAL, {"token": token})

	def test_successful_read_is_logged_per_chunk(self):
		with patch.object(pekin_list_import, "kimi_chat", return_value=ANSWER):
			log = self._run("jurnalok0001")
		self.assertEqual((log.holat, log.fayl_turi, log.bolaklar, log.joriy_bolak, log.qatorlar), ("Tayyor", "text", 2, 2, 2))
		self.assertEqual(log.foydalanuvchi, "Administrator")
		self.assertTrue(log.navbatga_qoyildi and log.boshlandi and log.tugadi)
		self.assertGreaterEqual(log.davomiylik, 0)
		self.assertGreaterEqual(log.navbat_kutish, 0)
		self.assertIn("belgi", log.hajm)
		self.assertIn("1/2:", log.tafsilot)
		self.assertIn("2/2:", log.tafsilot)

	def test_failed_read_keeps_retries_and_error(self):
		with patch.object(pekin_list_import, "kimi_chat", side_effect=KimiTimeoutError("Kimi javob bermadi (vaqt tugadi)")):
			log = self._run("jurnalxato01")
		self.assertEqual((log.holat, log.joriy_bolak), ("Xato", 1))
		self.assertIn("vaqt tugadi", log.xato)
		self.assertIn("qayta urinish", log.tafsilot)
		self.assertTrue(log.tugadi)

	def test_queued_entry_before_worker_starts(self):
		with patch("frappe.enqueue"):
			pekin_list_import.start_pekin_parse("excel", "AAAA", file_extension="xlsx", token="jurnalnavbat")
		log = frappe.get_doc(JURNAL, {"token": "jurnalnavbat"})
		self.assertEqual((log.holat, log.fayl_turi), ("Navbatda", "excel (xlsx)"))
		self.assertFalse(log.boshlandi)

	def test_kimi_rate_limit_wait_is_logged(self):
		from unittest.mock import MagicMock

		from logistika.erp_for_logistics import kimi_client

		busy = MagicMock(ok=False, status_code=429, text="rate_limit_reached_error: retry after 3 seconds")
		ok = MagicMock(ok=True, status_code=200, text="")
		ok.json.return_value = {"choices": [{"message": {"content": ANSWER}}]}
		with (
			patch.object(kimi_client, "_get_settings", return_value=("k", "http://kimi", "m")),
			patch.object(kimi_client, "_post", side_effect=[busy, ok, ok]),
			patch.object(kimi_client.time, "sleep"),
		):
			log = self._run("jurnalband01")
		self.assertEqual(log.holat, "Tayyor")
		self.assertIn("Kimi band", log.tafsilot)
