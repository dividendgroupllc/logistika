"""LD tashqi broker (2026-12-10):
1) Settings'da "Tranzit summasini yozuvchi" tanlansa — broker faqat "Tayyor" + turini (Акт перегруза /
   Тир карнет) bosadi; summani shu xodim keyin yozadi (LD xarajati → kontragentga qarz, tannarx JE).
   Tanlanmagan bo'lsa — broker summani o'zi yozadi (avvalgidek).
2) LD ichida broker va bizning xodimlar orasida yozishma (Xitoy eksport hujjatidagi kabi)."""

from unittest.mock import patch

import frappe
from logistika.testing import LogistikaTestCase as FrappeTestCase

from logistika.erp_for_logistics import ld_ruxsat, ld_xabar, topshiriq
from logistika.erp_for_logistics.tests.test_ld_ed_cmr import LD, TestBrokerSumma, ld_module


class FakeRequest:
	def __init__(self, path):
		self.path = path
		self.method = "POST"


class TestLdBrokerSummaXodimi(TestBrokerSumma):
	def setUp(self):
		from logistika.erp_for_logistics.tests.test_ld_jarayon import ensure_user

		super().setUp()
		self.kassir = ensure_user("_t_ld_summa@example.com", "Tashqi logistika bo'limi")
		frappe.db.set_single_value("Logistika Settings", "ld_tranzit_summa_xodimi", self.kassir)
		frappe.clear_document_cache("Logistika Settings", "Logistika Settings")
		frappe.db.set_value(LD, self.ld, "valyuta", "USD")
		self.notify = patch.object(topshiriq, "notify_users").start()

	def summa(self, user, value):
		return self.as_(user, ld_module().set_transit_summa, self.ld, value)

	def test_broker_only_marks_ready_then_summa_user_writes_amount(self):
		self.done(self.broker, "Тир карнет")
		doc = frappe.get_doc(LD, self.ld)
		self.assertEqual((doc.status, doc.tr_hujjat_turi), ("Yakunlandi", "Тир карнет"))
		self.assertEqual(doc.xarajatlar, [])
		self.assertFalse(doc.tannarx_je)
		self.assertTrue(any(self.kassir in (c.args[2] or []) for c in self.notify.call_args_list))
		with self.assertRaises(frappe.PermissionError):
			self.summa(self.broker, 150)
		self.summa(self.kassir, 150)
		doc.reload()
		self.assertEqual([(r.harajat_turi, r.summa, r.izoh) for r in doc.xarajatlar], [(self.acc.dokument_leaf, 150, "Тир карнет")])
		self.assertEqual(doc.kontragent, self.supplier)
		self.assertTrue(doc.tannarx_je)
		self.summa(self.kassir, 200)  # tuzatish — qator almashadi, ikki marta yozilmaydi
		doc.reload()
		self.assertEqual([r.summa for r in doc.xarajatlar], [200])

	def test_summa_only_after_broker_ready(self):
		with self.assertRaisesRegex(frappe.ValidationError, "holat"):
			self.summa(self.kassir, 150)
		self.done(self.broker, "Акт перегруза")
		with self.assertRaisesRegex(frappe.ValidationError, "Summani"):
			self.summa(self.kassir, 0)

	def test_summa_task_in_my_work(self):
		from logistika.erp_for_logistics import ish_stoli

		def tasks():
			frappe.set_user(self.kassir)
			try:
				return [r for rows in ish_stoli._ld_tasks("summa").values() for r in rows if r["cells"][0] == self.ld]
			finally:
				frappe.set_user("Administrator")

		self.assertEqual(tasks(), [])
		self.done(self.broker, "Тир карнет")
		self.assertEqual(len(tasks()), 1)
		self.summa(self.kassir, 150)
		self.assertEqual(tasks(), [])

	def test_without_summa_user_broker_must_write_amount(self):
		frappe.db.set_single_value("Logistika Settings", "ld_tranzit_summa_xodimi", None)
		frappe.clear_document_cache("Logistika Settings", "Logistika Settings")
		with self.assertRaisesRegex(frappe.ValidationError, "Summani"):
			self.done(self.broker, "Тир карнет")
		self.done(self.broker, "Тир карнет", 150)
		self.assertTrue(frappe.db.get_value(LD, self.ld, "tannarx_je"))

	def test_onload_tells_form_who_writes_summa(self):
		doc = self.as_(self.broker, frappe.get_doc, LD, self.ld)
		self.as_(self.broker, doc.run_method, "onload")
		self.assertTrue(doc.get_onload().get("ld_summa_alohida"))

	# ---------- yozishma ----------
	def test_chat_between_broker_and_our_staff(self):
		sent = self.as_(self.broker, ld_xabar.send, self.ld, "Haydovchi pasporti aniq emas")
		self.assertTrue(sent["name"])
		self.assertTrue(any(self.edc in (c.args[2] or []) for c in self.notify.call_args_list))
		msgs = self.as_(self.edc, ld_xabar.messages, self.ld)
		self.assertEqual([(m["tomon"], m["meniki"], m["matn"]) for m in msgs], [("Broker", False, "Haydovchi pasporti aniq emas")])
		self.assertTrue(frappe.db.get_value("LD Xabar", sent["name"], "oqildi"))  # ichki xodim ochdi
		fayl = self.file("pasport.pdf")
		self.as_(self.edc, ld_xabar.send, self.ld, None, fayl)
		msgs = self.as_(self.broker, ld_xabar.messages, self.ld)
		self.assertEqual([(m["tomon"], m["meniki"]) for m in msgs], [("Broker", True), ("Bizning xodim", False)])
		self.assertEqual(msgs[1]["fayl"], fayl)
		# broker yozishmadagi faylni ocha oladi (boshqa yopiq LD fayllari kabi to'silmaydi)
		file_doc = frappe.get_doc("File", {"file_url": fayl, "attached_to_name": self.ld})
		self.assertIs(self.as_(self.broker, ld_ruxsat.file_permission, file_doc), True)  # v16: None = rad
		self.assertEqual(self.as_(self.edc, ld_xabar.unread_count, self.ld), 0)

	def test_chat_rules(self):
		with self.assertRaises(frappe.ValidationError):
			self.as_(self.broker, ld_xabar.send, self.ld, "  ")
		with self.assertRaises(frappe.ValidationError):  # boshqa hujjatning fayli
			self.as_(self.edc, ld_xabar.send, self.ld, None, "/private/files/begona.pdf")
		frappe.db.set_value(LD, self.ld, "broker", None)
		with self.assertRaisesRegex(frappe.ValidationError, "brokerga"):
			self.as_(self.edc, ld_xabar.send, self.ld, "salom")

	def test_read_only_broker_can_attach_file_to_chat(self):
		# Tashqi brokerda LD'ga faqat o'qish huquqi — oddiy upload_file yozish huquqini so'raydi.
		url = self.as_(self.broker, ld_xabar.save_file, self.ld, "akt.txt", b"akt matni")
		f = frappe.get_doc("File", {"file_url": url})
		self.assertEqual((f.attached_to_doctype, f.attached_to_name, f.is_private), (LD, self.ld, 1))
		self.as_(self.broker, ld_xabar.send, self.ld, None, url)
		self.assertEqual(frappe.db.get_value("LD Xabar", {"logistic_documentation": self.ld}, "fayl"), url)
		frappe.db.set_value(LD, self.ld, "broker", None)
		with self.assertRaises(frappe.ValidationError):
			self.as_(self.edc, ld_xabar.save_file, self.ld, "x.txt", b"x")

	def test_broker_may_call_chat_methods(self):
		frappe.local.request = FakeRequest("/api/method/logistika.erp_for_logistics.ld_xabar.send")
		try:
			self.as_(self.broker, ld_ruxsat.guard_request)  # rad etilmaydi
		finally:
			frappe.local.request = None


# TestBrokerSumma'ning o'z testlari shu yerda qayta ishlamasin.
for _name in [n for n in dir(TestBrokerSumma) if n.startswith("test_")]:
	if _name not in vars(TestLdBrokerSummaXodimi):
		setattr(TestLdBrokerSummaXodimi, _name, None)


class TestPeregruzArxiv(FrappeTestCase):
	"""2026-12-10: 换装信息 (peregruz ma'lumoti) ko'pincha arxivda (.rar / .zip) keladi — yuklash
	oynasi uni "noto'g'ri fayl turi" deb tashlab yuborardi."""

	def test_peregruz_upload_accepts_archives(self):
		js = open(frappe.get_app_path("logistika", "erp_for_logistics", "doctype", "logistic_documentation", "logistic_documentation.js")).read()
		self.assertIn("const PEREGRUZ_FAYL", js)
		decl = js.split("const PEREGRUZ_FAYL", 1)[1].split(";", 1)[0]
		for ext in (".rar", ".zip", ".7z", ".pdf", ".xlsx"):
			self.assertIn(f'"{ext}"', decl)
		# qatorga, hammasiga va belgilanganlarga (2026-12-11) peregruz yuklash — hammasi arxiv qabul qiladi
		self.assertEqual(js.count("allowed_file_types: PEREGRUZ_FAYL"), 3)
		self.assertNotIn('allowed_file_types: [".pdf"', js)
