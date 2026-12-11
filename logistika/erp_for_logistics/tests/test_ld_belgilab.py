"""LD zavod qatorlari (2026-12-11): peregruz va mijoz invoice'i ham belgilangan qatorlarga birdan (Xitoy
eksport paketi kabi) — ikki-uch zavodga bitta fayl. Har qator qoidasi o'sha: peregruz — jo'natilguncha,
invoice — peregruzi bor qatorga."""

import frappe

from logistika.erp_for_logistics.tests.test_ld_qatorlar import JarayonBase


class TestLdBelgilab(JarayonBase):
	def test_peregruz_to_selected_rows(self):
		url = self.file("umumiy.pdf")
		result = self.q(self.per, "attach_selected", "peregruz", url, frappe.as_json(self.rows))
		self.assertEqual(result["rows"], 2)
		self.assertEqual(self.row(0).peregruz, self.row(1).peregruz)
		self.assertTrue(self.row(0).peregruz)
		self.q(self.per, "send_all")
		self.assertEqual((self.row(0).peregruz_sent, self.row(1).peregruz_sent), (1, 1))

	def test_peregruz_only_to_picked_rows(self):
		self.q(self.per, "attach_selected", "peregruz", self.file("bir.pdf"), [self.rows[1]])
		self.assertFalse(self.row(0).peregruz)
		self.assertTrue(self.row(1).peregruz)

	def test_sent_peregruz_not_replaced(self):
		self.send(0)
		with self.assertRaises(frappe.ValidationError):
			self.q(self.per, "attach_selected", "peregruz", self.file("yana.pdf"), self.rows)

	def test_invoice_to_selected_rows(self):
		self.send(0)
		self.send(1)
		url = self.file("inv.pdf")
		self.q(self.per, "attach_selected", "invoice", url, self.rows)
		self.assertEqual((self.row(0).invoice, self.row(1).invoice), (url, url))

	def test_invoice_needs_peregruz(self):
		self.send(0)
		with self.assertRaises(frappe.ValidationError):
			self.q(self.per, "attach_selected", "invoice", self.file("inv.pdf"), self.rows)

	def test_peregruz_needs_peregruz_user(self):
		with self.assertRaises(frappe.PermissionError):
			self.q(self.edc, "attach_selected", "peregruz", self.file("p.pdf"), self.rows)

	def test_form_offers_checkboxes_for_peregruz_and_invoice(self):
		js = open(frappe.get_app_path("logistika", "erp_for_logistics", "doctype", "logistic_documentation", "logistic_documentation.js")).read()
		self.assertIn("function row_pickable", js)
		self.assertIn('pick_btn("peregruz"', js)
		self.assertIn('pick_btn("invoice"', js)


class TestLdJadvalTugmalari(JarayonBase):
	"""2026-12-11: hamma qatorga CMR yuklangach — "CMR tayyor", keyin "Tashqi brokerga jo'natish" zavodlar jadvali
	ustida ham (CMR yuklangan joyda; tepadagi tugmalar bilan bir xil metod)."""

	def test_table_offers_ready_and_broker_buttons(self):
		js = open(frappe.get_app_path("logistika", "erp_for_logistics", "doctype", "logistic_documentation", "logistic_documentation.js")).read()
		self.assertIn('data-act="ed_cmr_ready"', js)
		self.assertIn('data-act="to_broker"', js)
		self.assertIn('run(frm, "mark_ed_cmr_ready")', js.split("function row_action", 1)[1])
		self.assertIn('run(frm, "send_to_broker")', js.split("function row_action", 1)[1])


for _name in [n for n in dir(JarayonBase) if n.startswith("test_")]:
	if _name not in vars(TestLdJadvalTugmalari):
		setattr(TestLdJadvalTugmalari, _name, None)
