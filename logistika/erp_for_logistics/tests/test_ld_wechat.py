"""LD zavod qatorlari (2026-12-11): mijoz Telegram'ga ulanmagan — xodim peregruzni o'zi WeChat'da tashlaydi,
formada "WeChat'da yuborildi" deb belgilaydi va qator keyingi bosqichga o'tadi (Telegram'siz). Mijoz invoice'ini
CMR qiladigan xodim (ED/CMR) ham yuklay oladi."""

import frappe

from logistika.erp_for_logistics.tests.test_ld_qatorlar import JarayonBase

LD = "Logistic Documentation"


class TestLdWechat(JarayonBase):
	def setUp(self):
		super().setUp()
		self.chats.return_value = []  # mijozda Telegram yo'q

	def peregruz(self, i):
		self.q(self.per, "attach_row_file", self.rows[i], "peregruz", self.file(f"p{i}.pdf"))

	# ---------- WeChat'da yuborildi ----------
	def test_mark_sent_moves_row_without_telegram(self):
		self.peregruz(0)
		self.q(self.per, "mark_row_sent", self.rows[0])
		self.assertEqual((self.row(0).peregruz_sent, self.row(1).peregruz_sent), (1, 0))
		self.assertEqual(self.status(), "Mijozdan invoice va pekin list kutilyapti")
		self.sent.assert_not_called()
		self.invoice(0)  # endi invoice yuklanadi
		self.assertTrue(self.row(0).invoice)

	def test_mark_sent_covers_shared_peregruz(self):
		self.q(self.per, "attach_selected", "peregruz", self.file("umumiy.pdf"), self.rows)
		self.q(self.per, "mark_row_sent", self.rows[0])
		self.assertEqual((self.row(0).peregruz_sent, self.row(1).peregruz_sent), (1, 1))

	def test_mark_sent_needs_peregruz(self):
		with self.assertRaises(frappe.ValidationError):
			self.q(self.per, "mark_row_sent", self.rows[0])

	def test_mark_sent_twice_rejected(self):
		self.peregruz(0)
		self.q(self.per, "mark_row_sent", self.rows[0])
		with self.assertRaises(frappe.ValidationError):
			self.q(self.per, "mark_row_sent", self.rows[0])

	def test_mark_sent_only_peregruz_user(self):
		self.peregruz(0)
		with self.assertRaises(frappe.PermissionError):
			self.q(self.edc, "mark_row_sent", self.rows[0])

	def test_mark_sent_leaves_trace(self):
		self.peregruz(0)
		self.q(self.per, "mark_row_sent", self.rows[0])
		comments = frappe.get_all("Comment", filters={"reference_doctype": LD, "reference_name": self.ld, "comment_type": "Info"}, pluck="content")
		self.assertTrue(any("WeChat" in (c or "") for c in comments))

	# ---------- hammasi / belgilanganlar birdan (2026-12-11) ----------
	def test_mark_all_sent_at_once(self):
		self.peregruz(0)
		self.peregruz(1)  # har xil fayl — ikkalasi ham
		result = self.q(self.per, "mark_rows_sent")
		self.assertEqual(result["rows"], 2)
		self.assertEqual((self.row(0).peregruz_sent, self.row(1).peregruz_sent), (1, 1))
		self.sent.assert_not_called()

	def test_mark_selected_sent(self):
		self.peregruz(0)
		self.peregruz(1)
		self.q(self.per, "mark_rows_sent", frappe.as_json([self.rows[1]]))
		self.assertEqual((self.row(0).peregruz_sent, self.row(1).peregruz_sent), (0, 1))

	def test_mark_all_shared_file_once(self):
		self.q(self.per, "attach_selected", "peregruz", self.file("umumiy.pdf"), self.rows)
		self.assertEqual(self.q(self.per, "mark_rows_sent")["rows"], 2)
		comments = frappe.get_all("Comment", filters={"reference_doctype": LD, "reference_name": self.ld, "comment_type": "Info"}, pluck="content")
		self.assertEqual(len([c for c in comments if "WeChat" in (c or "")]), 1)  # bitta fayl — bitta yozuv

	def test_mark_all_needs_peregruz(self):
		with self.assertRaises(frappe.ValidationError):
			self.q(self.per, "mark_rows_sent")

	def test_mark_all_only_peregruz_user(self):
		self.peregruz(0)
		with self.assertRaises(frappe.PermissionError):
			self.q(self.edc, "mark_rows_sent")

	def test_form_knows_client_has_no_telegram(self):
		doc = frappe.get_doc(LD, self.ld)
		doc.run_method("onload")
		self.assertTrue(doc.get_onload().get("ld_telegram_yoq"))
		self.chats.return_value = ["111"]
		doc = frappe.get_doc(LD, self.ld)
		doc.run_method("onload")
		self.assertFalse(doc.get_onload().get("ld_telegram_yoq"))

	# ---------- invoice — ED/CMR xodimi ham ----------
	def test_ed_cmr_user_uploads_invoice(self):
		self.peregruz(0)
		self.q(self.per, "mark_row_sent", self.rows[0])
		url = self.file("inv.pdf")
		self.q(self.edc, "attach_row_file", self.rows[0], "invoice", url)
		self.assertEqual(self.row(0).invoice, url)

	def test_ed_cmr_user_uploads_invoice_to_selected(self):
		self.q(self.per, "attach_selected", "peregruz", self.file("umumiy.pdf"), self.rows)
		self.q(self.per, "mark_row_sent", self.rows[0])
		url = self.file("inv.pdf")
		self.q(self.edc, "attach_selected", "invoice", url, self.rows)
		self.assertEqual((self.row(0).invoice, self.row(1).invoice), (url, url))

	def test_other_user_cannot_upload_invoice(self):
		self.peregruz(0)
		self.q(self.per, "mark_row_sent", self.rows[0])
		with self.assertRaises(frappe.PermissionError):
			self.q(self.co, "attach_row_file", self.rows[0], "invoice", self.file("inv.pdf"))

	def test_ed_cmr_user_still_cannot_upload_peregruz(self):
		with self.assertRaises(frappe.PermissionError):
			self.q(self.edc, "attach_row_file", self.rows[0], "peregruz", self.file("p.pdf"))

	def test_form_offers_wechat_button_and_invoice_to_ed_cmr(self):
		js = open(frappe.get_app_path("logistika", "erp_for_logistics", "doctype", "logistic_documentation", "logistic_documentation.js")).read()
		self.assertIn("mark_row_sent", js)
		self.assertIn('"mark_rows_sent"', js)
		self.assertIn('data-act="wechat_all"', js)
		self.assertIn('data-act="pick_wechat"', js)
		self.assertIn("ld_telegram_yoq", js)
		self.assertIn("function can_invoice", js)


# JarayonBase / LdQatorBase testlari shu yerda qayta ishlamasin.
for _name in [n for n in dir(JarayonBase) if n.startswith("test_")]:
	if _name not in vars(TestLdWechat):
		setattr(TestLdWechat, _name, None)
