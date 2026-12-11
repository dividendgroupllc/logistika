"""LD yozishmasi (2026-12-11): LD'da ishlaydigan hamma (broker, peregruz, ED/CMR, summa xodimi, yozganlar) yozishadi.
- "O'qildi" har odamga alohida: kimdir ochsa — boshqalarda yangi xabar soni turaveradi.
- Kim yozsa — qolgan hamma qatnashchiga qo'ng'iroqcha (o'z hamkasbiga ham).
- Formada o'qilmagan bo'lsa "💬 Yozishma (N)" qizil; "Mening ishim"da "LD yozishmasi — yangi xabarlar"."""

from unittest.mock import patch

import frappe

from logistika.erp_for_logistics import ish_stoli, ld_xabar, topshiriq
from logistika.erp_for_logistics.tests.test_ld_ed_cmr import TestBrokerSumma


class TestLdXabarOqish(TestBrokerSumma):
	def setUp(self):
		super().setUp()
		self.notify = patch.object(topshiriq, "notify_users").start()
		self.addCleanup(patch.stopall)

	def unread(self, user):
		return self.as_(user, ld_xabar.unread_count, self.ld)

	def chat_section(self, user):
		data = self.as_(user, ish_stoli.ish_stoli)
		return next((s for s in data["sections"] if s["key"] == "ld_chat"), None)

	def chat_rows(self, user):
		s = self.chat_section(user)
		return [r for t in s["lists"] for r in t["rows"] if r["cells"][0] == self.ld] if s else []

	def test_each_user_reads_separately(self):
		self.as_(self.broker, ld_xabar.send, self.ld, "Pasport aniq emas")
		self.assertEqual((self.unread(self.edc), self.unread(self.per)), (1, 1))
		self.as_(self.edc, ld_xabar.messages, self.ld)
		self.assertEqual((self.unread(self.edc), self.unread(self.per)), (0, 1))  # peregruz xodimi hali ochmagan
		self.assertEqual(self.unread(self.broker), 0)  # o'z xabari

	def test_colleague_message_is_new_for_others(self):
		self.as_(self.per, ld_xabar.send, self.ld, "Peregruz yangilandi")
		self.assertEqual((self.unread(self.edc), self.unread(self.broker), self.unread(self.per)), (1, 1, 0))

	def test_everyone_but_sender_notified(self):
		self.as_(self.per, ld_xabar.send, self.ld, "Salom")
		users = {u for c in self.notify.call_args_list for u in (c.args[2] or [])}
		self.assertIn(self.edc, users)
		self.assertIn(self.broker, users)
		self.assertNotIn(self.per, users)

	def test_writer_becomes_participant(self):
		from logistika.erp_for_logistics.tests.test_ld_jarayon import ensure_user

		boshqa = ensure_user("_t_ld_chat_boshqa@example.com", "System Manager")
		self.as_(boshqa, ld_xabar.send, self.ld, "Men ham kuzatyapman")
		self.notify.reset_mock()
		self.as_(self.broker, ld_xabar.send, self.ld, "Qabul qildim")
		users = {u for c in self.notify.call_args_list for u in (c.args[2] or [])}
		self.assertIn(boshqa, users)

	def test_my_work_lists_new_messages(self):
		self.as_(self.per, ld_xabar.send, self.ld, "CMR'ni tekshiring")
		rows = self.chat_rows(self.edc)
		self.assertEqual(len(rows), 1)
		self.assertIn("CMR'ni tekshiring", rows[0]["cells"])
		self.assertEqual(rows[0]["tone"], "red")
		self.assertEqual(self.chat_rows(self.per), [])  # yozganning o'zida yo'q
		self.as_(self.edc, ld_xabar.messages, self.ld)
		self.assertEqual(self.chat_rows(self.edc), [])

	def test_broker_sees_new_messages_in_my_work(self):
		self.as_(self.edc, ld_xabar.send, self.ld, "Invoice almashtirildi")
		self.assertEqual(len(self.chat_rows(self.broker)), 1)

	def test_broker_may_open_my_work(self):
		"""Faqat "Tashqi broker" rolidagi foydalanuvchi "Mening ishim"ni ocha oladi (yangi xabarlar shu yerda)."""
		from logistika.erp_for_logistics import ld_ruxsat
		from logistika.erp_for_logistics.tests.test_ld_broker_chat import FakeRequest

		self.assertTrue(ld_ruxsat._only_broker(self.broker))
		frappe.local.request = FakeRequest("/api/method/logistika.erp_for_logistics.ish_stoli.ish_stoli")
		try:
			self.as_(self.broker, ld_ruxsat.guard_request)  # rad etilmaydi
		finally:
			frappe.local.request = None

	def test_chat_button_red_when_unread(self):
		js = open(frappe.get_app_path("logistika", "erp_for_logistics", "doctype", "logistic_documentation", "logistic_documentation.js")).read()
		body = js.split("function chat_button", 1)[1].split("\nfunction ", 1)[0]
		self.assertIn("btn-danger", body)
		self.assertNotIn("btn-warning", body)


# TestBrokerSumma'ning o'z testlari shu yerda qayta ishlamasin.
for _name in [n for n in dir(TestBrokerSumma) if n.startswith("test_")]:
	if _name not in vars(TestLdXabarOqish):
		setattr(TestLdXabarOqish, _name, None)
