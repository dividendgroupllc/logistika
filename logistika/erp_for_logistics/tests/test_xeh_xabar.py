"""Eksport hujjati yozishmasi (2026-12-08, WeChat o'rniga): paket jadvalidagi har zavod qatorida broker
va ichki logistika (Xitoy eksport hujjati) izoh yozadi, fayl biriktiradi. Qatorda "jami / yangi" soni,
qarshi tomonga qo'ng'iroqcha, "Mening ishim"da yangi xabarlar; Order o'chirilsa xabarlar ham o'chadi."""

import frappe

from logistika.erp_for_logistics import ish_stoli, xeh_paket, xeh_xabar
from logistika.erp_for_logistics import order_ochirish as oo
from logistika.erp_for_logistics.doctype.xitoy_eksport_hujjati import xitoy_eksport_hujjati as xm
from logistika.erp_for_logistics.tests import test_xitoy_eksport as base
from logistika.erp_for_logistics.tests.test_order_ochirish import fresh_request

MSG = "Xitoy Eksport Xabar"
BR, LOG = xeh_xabar.BROKER_SIDE, xeh_xabar.LOG_SIDE


class TestXehXabar(base.TestXitoyEksport):
	def ready(self):
		doc = self.new_doc()
		self.as_(self.log, xm.send_to_broker, doc.name)
		return doc

	def test_both_sides_write_and_attach(self):
		doc = self.ready()
		self.as_(self.broker, xeh_xabar.send, doc.name, "Invoysda og'irlik noto'g'ri")
		fayl = self.file(doc, None, "inv2.txt")
		self.as_(self.log, xeh_xabar.send, doc.name, "Tuzatdim", fayl)
		msgs = self.as_(self.broker, xeh_xabar.messages, doc.name)
		self.assertEqual([(m["tomon"], m["matn"], m["meniki"]) for m in msgs], [(BR, "Invoysda og'irlik noto'g'ri", True), (LOG, "Tuzatdim", False)])
		self.assertEqual(msgs[1]["fayl"], fayl)
		self.assertEqual(msgs[1]["fayl_nomi"], frappe.db.get_value("File", {"file_url": fayl}, "file_name"))
		self.assertTrue(msgs[0]["kim_nomi"])

	def test_unread_counts_until_other_side_opens(self):
		doc = self.ready()
		self.as_(self.broker, xeh_xabar.send, doc.name, "1")
		self.as_(self.broker, xeh_xabar.send, doc.name, "2")
		self.assertEqual(xeh_xabar.counts([doc.name], LOG), {doc.name: {"jami": 2, "yangi": 2}})
		self.assertEqual(xeh_xabar.counts([doc.name], BR), {doc.name: {"jami": 2, "yangi": 0}})
		self.as_(self.broker, xeh_xabar.messages, doc.name)  # o'z xabarini o'qish — hisobga kirmaydi
		self.assertEqual(xeh_xabar.counts([doc.name], LOG)[doc.name]["yangi"], 2)
		self.as_(self.log, xeh_xabar.messages, doc.name)
		self.assertEqual(xeh_xabar.counts([doc.name], LOG)[doc.name]["yangi"], 0)

	def test_empty_message_and_foreign_file_rejected(self):
		doc = self.ready()
		with self.assertRaises(frappe.ValidationError):
			self.as_(self.broker, xeh_xabar.send, doc.name, "   ")
		with self.assertRaises(frappe.ValidationError):
			self.as_(self.broker, xeh_xabar.send, doc.name, "x", "/private/files/begona.txt")
		self.assertFalse(frappe.db.exists(MSG, {"xitoy_eksport_hujjati": doc.name}))

	def test_other_roles_cannot_chat(self):
		doc = self.ready()
		with self.assertRaises(frappe.PermissionError):
			self.as_(self.bux, xeh_xabar.send, doc.name, "salom")
		with self.assertRaises(frappe.PermissionError):
			self.as_(self.bux, xeh_xabar.messages, doc.name)

	def test_other_side_notified(self):
		doc = self.ready()
		self.notify.reset_mock()
		self.as_(self.broker, xeh_xabar.send, doc.name, "Shartnoma kerak")
		users, data = self.notify.call_args[0]
		self.assertIn(self.log, users)
		self.assertNotIn(self.broker, users)
		self.assertIn("Shartnoma kerak", data["subject"])

	def test_board_row_shows_counts(self):
		doc = self.ready()
		paket = xeh_paket.ensure(doc.order, "_T E1", doc.name)
		self.as_(self.broker, xeh_xabar.send, doc.name, "Savol")
		row = self.as_(self.log, xeh_paket.board, paket)[0]
		self.assertEqual(row["xabar"], {"jami": 1, "yangi": 1})
		row = self.as_(self.broker, xeh_paket.board, paket)[0]
		self.assertEqual(row["xabar"], {"jami": 1, "yangi": 0})

	def test_list_shows_package_message_counts(self):
		"""2026-12-09: paketlar ro'yxatidagi 💬 belgisi — paket ichidagi hamma zavod qatorlari yozishmasi."""
		doc = self.ready()
		paket = xeh_paket.ensure(doc.order, "_T E1", doc.name)
		self.as_(self.broker, xeh_xabar.send, doc.name, "1")
		self.as_(self.broker, xeh_xabar.send, doc.name, "2")
		self.assertEqual(self.as_(self.log, xeh_xabar.paket_counts, frappe.as_json([paket]))[paket], {"jami": 2, "yangi": 2})
		self.assertEqual(self.as_(self.broker, xeh_xabar.paket_counts, frappe.as_json([paket]))[paket], {"jami": 2, "yangi": 0})
		with self.assertRaises(frappe.PermissionError):
			self.as_(self.bux, xeh_xabar.paket_counts, frappe.as_json([paket]))
		js = open(frappe.get_app_path("logistika", "erp_for_logistics", "doctype", "xitoy_eksport_paketi", "xitoy_eksport_paketi_list.js")).read()
		self.assertIn("paket_counts", js)
		self.assertIn("comment-count", js)

	def test_mening_ishim_lists_new_messages(self):
		doc = self.ready()
		paket = xeh_paket.ensure(doc.order, "_T E1", doc.name)
		self.as_(self.broker, xeh_xabar.send, doc.name, "Dosmotr bo'ladi")
		lst = next(lst for lst in ish_stoli._ilb()["lists"] if lst.get("key") == "messages")
		row = next(r for r in lst["rows"] if r["cells"][0] == paket)
		self.assertIn("Dosmotr bo'ladi", row["cells"])
		self.assertEqual(row["route"], ["Form", "Xitoy Eksport Paketi", paket])
		lst = next(lst for lst in ish_stoli._br()["lists"] if lst.get("key") == "messages")
		self.assertNotIn(paket, [r["cells"][0] for r in lst["rows"]])

	def test_messages_deleted_with_order(self):
		doc = self.ready()
		self.as_(self.broker, xeh_xabar.send, doc.name, "Savol")
		fresh_request()
		oo.delete_order(doc.order, doc.order)
		self.assertFalse(frappe.db.exists(MSG, {"xitoy_eksport_hujjati": doc.name}))

	def test_package_form_has_chat(self):
		js = open(frappe.get_app_path("logistika", "erp_for_logistics", "doctype", "xitoy_eksport_paketi", "xitoy_eksport_paketi.js")).read()
		self.assertIn("xep-chat", js)
		self.assertIn("erp_for_logistics.xeh_xabar", js)
		self.assertIn("XABAR}.send", js)


for _name in dir(base.TestXitoyEksport):
	if _name.startswith("test_") and _name not in TestXehXabar.__dict__:
		setattr(TestXehXabar, _name, None)
