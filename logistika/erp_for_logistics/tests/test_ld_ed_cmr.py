"""LD (2026-12-09, spec docs/superpowers/specs/2026-12-09-ld-ed-cmr-broker-design.md):
- ED har zavod qatorida; ED/CMR belgilangan qatorlarga birdan (Xitoy eksport paketi kabi), almashtirish
  va o'chirish — CMR "CMR tayyor"gacha, ED "ED tayyor"gacha (2026-12-11: ED oxirida, test_ld_ed_keyin);
  ED'ni mijoz qilsa — talab yo'q; broker ED'ni ko'rmaydi."""

import frappe

from logistika.erp_for_logistics.tests.test_ld_qatorlar import LD, JarayonBase

ROW = "LD CO Zavod"


def ld_module():
	from logistika.erp_for_logistics.doctype.logistic_documentation import logistic_documentation

	return logistic_documentation


class TestLdEdCmr(JarayonBase):
	def _ready_rows(self):
		for i in (0, 1):
			self.send(i)
			self.invoice(i)

	def ed(self, i):
		return frappe.db.get_value(ROW, self.rows[i], "ed")

	def test_ed_to_selected_rows(self):
		self._ready_rows()
		url = self.file("ed.pdf")
		result = self.q(self.edc, "attach_selected", "ed", url, frappe.as_json(self.rows))
		self.assertEqual(result["rows"], 2)
		self.assertEqual([self.ed(0), self.ed(1)], [url, url])
		cmr = self.file("cmr.pdf")
		self.q(self.edc, "attach_selected", "cmr", cmr, [self.rows[1]])
		self.assertEqual((self.row(0).cmr, self.row(1).cmr), (None, cmr))

	def test_selected_needs_invoice_and_active(self):
		self.send(0)
		self.invoice(0)
		with self.assertRaises(frappe.ValidationError):
			self.q(self.edc, "attach_selected", "ed", self.file("ed.pdf"), self.rows)  # 2-qatorda invoice yo'q
		self.send(1)
		self.invoice(1)
		frappe.db.set_value(ROW, self.rows[1], "ichki_deklaratsiya", None)  # ortilmagan (chiqgan) qator
		with self.assertRaises(frappe.ValidationError):
			self.q(self.edc, "attach_selected", "ed", self.file("ed.pdf"), [self.rows[1]])
		with self.assertRaises(frappe.ValidationError):
			self.q(self.edc, "attach_selected", "co", self.file("co.pdf"), [self.rows[0]])

	# 2026-12-11 (prod LD-2026-00029): "tayyor" bosilganda xato aniq aytsin: qaysi hujjat, qaysi zavodda;
	# jadval tepasida ham ko'rinsin. ED "CMR tayyor"ni to'xtatmaydi (u oxirida, alohida "ED tayyor").
	def test_ready_error_names_missing_document(self):
		from logistika.erp_for_logistics import ld_qatorlar

		self._ready_rows()
		self.q(self.edc, "attach_selected", "cmr", self.file("cmr.pdf"), [self.rows[1]])
		with self.assertRaises(frappe.ValidationError) as e:
			ld_qatorlar.require_rows_ready(frappe.get_doc(LD, self.ld))
		msg = str(e.exception)
		self.assertIn("CMR: ", msg)
		self.assertNotIn("ED: ", msg)
		self.assertNotIn("Invoice: ", msg)
		row = frappe.db.get_value(ROW, self.rows[0], ["zavod", "pekin_raqami", "ichki_deklaratsiya"], as_dict=True)
		self.assertIn(ld_qatorlar._label(row), msg)  # qaysi zavod (pekin list)

	def test_form_shows_what_blocks_ready(self):
		js = open(frappe.get_app_path("logistika", "erp_for_logistics", "doctype", "logistic_documentation", "logistic_documentation.js")).read()
		self.assertIn("Tayyor deyish uchun yetishmaydi", js)

	def test_only_ed_cmr_user(self):
		self._ready_rows()
		with self.assertRaises(frappe.PermissionError):
			self.q(self.per, "attach_selected", "ed", self.file("ed.pdf"), self.rows)

	def test_clear_and_replace_until_ready(self):
		self._ready_rows()
		self.q(self.edc, "attach_selected", "ed", self.file("ed.pdf"), self.rows)
		self.q(self.edc, "attach_selected", "cmr", self.file("cmr.pdf"), self.rows)
		self.q(self.edc, "clear_row_file", self.rows[0], "ed")
		self.assertFalse(self.ed(0))
		self.q(self.edc, "attach_row_file", self.rows[0], "ed", self.file("ed2.pdf"))
		self.assertTrue(self.ed(0))
		self.as_(self.edc, ld_module().mark_ed_cmr_ready, self.ld)
		with self.assertRaises(frappe.ValidationError):
			self.q(self.edc, "clear_row_file", self.rows[0], "cmr")
		self.q(self.edc, "attach_selected", "ed", self.file("ed3.pdf"), self.rows)  # ED — "ED tayyor"gacha ochiq
		with self.assertRaises(frappe.ValidationError):
			self.q(self.edc, "attach_row_file", self.rows[0], "cmr", self.file("c3.pdf"))

	def test_ed_ready_needs_row_ed_when_ours(self):
		self._ready_rows()
		self.q(self.edc, "attach_selected", "cmr", self.file("cmr.pdf"), self.rows)
		self.as_(self.edc, ld_module().mark_ed_cmr_ready, self.ld)  # ED'siz
		self.q(self.edc, "attach_selected", "ed", self.file("ed.pdf"), [self.rows[0]])
		with self.assertRaises(frappe.ValidationError):
			self.as_(self.edc, ld_module().mark_ed_ready, self.ld)
		self.q(self.edc, "attach_selected", "ed", self.file("ed1.pdf"), [self.rows[1]])
		self.as_(self.edc, ld_module().mark_ed_ready, self.ld)
		self.assertEqual(frappe.db.get_value(LD, self.ld, "ed_tayyor"), 1)

	def test_ready_without_ed_when_client_does_it(self):
		frappe.db.set_value("Order", self.order2.name, "ed_cmr_bizda", 0)
		self._ready_rows()
		self.q(self.edc, "attach_selected", "cmr", self.file("cmr.pdf"), self.rows)
		rows = self.q(self.edc, "form_rows")
		self.assertEqual({r["ed_kerak"] for r in rows}, {False})
		self.assertTrue(all(r["yashil"] for r in rows))
		self.as_(self.edc, ld_module().mark_ed_cmr_ready, self.ld)

	def test_broker_cannot_see_row_ed(self):
		from logistika.erp_for_logistics import ld_ruxsat
		from logistika.erp_for_logistics.tests.test_ld_jarayon import ensure_user

		self._ready_rows()
		url = self.file("ed.pdf")
		self.q(self.edc, "attach_selected", "ed", url, self.rows)
		broker = ensure_user("_t_ld_broker@example.com", "Tashqi broker")
		frappe.db.set_value(LD, self.ld, "broker", broker)
		self.assertEqual({r["ed"] for r in self.q(broker, "form_rows")}, {None})
		file = frappe._dict(attached_to_doctype=LD, attached_to_name=self.ld, file_url=url)
		self.assertFalse(ld_ruxsat.file_permission(file, user=broker))

	def test_unloaded_list_blocks_ready(self):
		from logistika.erp_for_logistics import ld_qatorlar

		self._ready_rows()
		self.q(self.edc, "attach_selected", "ed", self.file("ed.pdf"), self.rows)
		self.q(self.edc, "attach_selected", "cmr", self.file("cmr.pdf"), self.rows)
		decl = frappe.db.get_value(ROW, self.rows[1], "ichki_deklaratsiya")
		frappe.db.sql("delete from `tabLD CO Zavod` where name = %s", self.rows[1])  # keyin ortilgan, qatori hali yo'q
		with self.assertRaises(frappe.ValidationError) as e:
			ld_qatorlar.require_rows_ready(frappe.get_doc(LD, self.ld))
		self.assertTrue(decl)
		self.assertIn("CMR", str(e.exception))


class TestCoOlibTashlandi(JarayonBase):
	"""CO 2026-12-09 dan yuritilmaydi: jarayon, forma, Settings, Order, Ish stoli va Boshqaruvdan chiqdi."""

	def test_no_co_step(self):
		m = ld_module()
		self.assertFalse(hasattr(m, "mark_co_ready"))
		self.assertNotIn("co", m.STEPS)
		self.assertNotIn("co", m.EDITABLE)

	def test_co_fields_hidden(self):
		for doctype, field in ((LD, "co"), (LD, "co_tayyor"), (ROW, "co"), ("Logistika Settings", "ld_co_xodimi"), ("Order", "co_bizda")):
			self.assertTrue(frappe.get_meta(doctype).get_field(field).hidden, f"{doctype}.{field}")

	def test_co_not_uploadable(self):
		frappe.db.set_value(LD, self.ld, "status", "ED va CMR qilinyapti")
		with self.assertRaises(frappe.ValidationError):
			self.q(self.co, "attach_row_file", self.rows[0], "co", self.file("co.pdf"))

	def test_steps_and_desk_without_co(self):
		from logistika.erp_for_logistics import hujjat_belgisi, ish_stoli

		self.assertEqual(set(hujjat_belgisi.ld_steps(self.order2.name)), {"ed", "tranzit"})
		self.assertNotIn("co", ish_stoli.STEP_FIELDS)
		self.assertEqual(ish_stoli._ld_tasks("co"), {})


class TestBrokerSumma(JarayonBase):
	"""Broker tranzit hujjatini yuklamaydi: "Tayyor" + Акт перегруза / Тир карнет + summa → LD
	xarajati (Settings'dagi xizmat hisobi) → tashqi broker kontragentiga qarz, tannarx JE."""

	def setUp(self):
		from logistika.erp_for_logistics.tests.test_ld_jarayon import ensure_user
		from logistika.erp_for_logistics.tests.utils import ensure_supplier, ensure_supplier_group

		super().setUp()
		self.broker = ensure_user("_t_ld_broker@example.com", "Tashqi broker")
		self.supplier = ensure_supplier("_T LD Tashqi Broker", ensure_supplier_group("_T LD Brokerlar"))
		frappe.db.set_single_value(
			"Logistika Settings",
			{
				"ld_tashqi_broker": self.broker,
				"tashqi_broker_kontragenti": self.supplier,
				"ld_akt_peregruz_hisobi": self.acc.dokument_leaf,
				"ld_tir_karnet_hisobi": self.acc.dokument_leaf,
			},
		)
		for i in (0, 1):
			self.send(i)
			self.invoice(i)
		self.q(self.edc, "attach_selected", "ed", self.file("ed.pdf"), self.rows)
		self.q(self.edc, "attach_selected", "cmr", self.file("cmr.pdf"), self.rows)
		self.as_(self.edc, ld_module().mark_ed_cmr_ready, self.ld)
		self.as_(self.edc, ld_module().send_to_broker, self.ld)

	def done(self, user, *args):
		return self.as_(user, ld_module().broker_done, self.ld, *args)

	def test_done_adds_cost_and_je(self):
		frappe.db.set_value(LD, self.ld, "valyuta", "USD")  # summa — LD valyutasida (standart CNY)
		self.done(self.broker, "Тир карнет", 150)
		doc = frappe.get_doc(LD, self.ld)
		self.assertEqual((doc.status, doc.tr_hujjat_turi, doc.kontragent), ("Yakunlandi", "Тир карнет", self.supplier))
		self.assertEqual([(r.harajat_turi, r.summa, r.izoh) for r in doc.xarajatlar], [(self.acc.dokument_leaf, 150, "Тир карнет")])
		self.assertTrue(doc.tannarx_je)
		credit = frappe.get_all(
			"Journal Entry Account", filters={"parent": doc.tannarx_je, "party": self.supplier}, fields=["credit_in_account_currency"]
		)
		self.assertAlmostEqual(sum(c.credit_in_account_currency for c in credit), 150, 2)

	def test_needs_type_amount_and_account(self):
		with self.assertRaises(frappe.ValidationError):
			self.done(self.broker, "Boshqa tur", 150)
		with self.assertRaises(frappe.ValidationError):
			self.done(self.broker, "Тир карнет", 0)
		frappe.db.set_single_value("Logistika Settings", "ld_akt_peregruz_hisobi", None)
		with self.assertRaises(frappe.ValidationError):
			self.done(self.broker, "Акт перегруза", 100)
		self.assertEqual(frappe.db.get_value(LD, self.ld, "status"), "Tranzitniy oformleniya qilinyapti")

	def test_twice_rejected(self):
		self.done(self.broker, "Акт перегруза", 90)
		with self.assertRaises(frappe.ValidationError):
			self.done(self.broker, "Акт перегруза", 90)
		self.assertEqual(len(frappe.get_doc(LD, self.ld).xarajatlar), 1)

	def test_only_broker(self):
		with self.assertRaises(frappe.PermissionError):
			self.done(self.edc, "Тир карнет", 150)


class TestLdForma(JarayonBase):
	def test_form_script_has_bulk_actions(self):
		js = open(frappe.get_app_path("logistika", "erp_for_logistics", "doctype", "logistic_documentation", "logistic_documentation.js")).read()
		for needed in ("attach_selected", "clear_row_file", "broker_done", "summa"):
			self.assertIn(needed, js)
		for gone in ("mark_co_ready", "prepare_broker_upload", "co_open"):
			self.assertNotIn(gone, js)


class TestLdTuzatish(TestBrokerSumma):
	"""Yakuniy tekshiruv topilmalari (2026-12-09)."""

	def test_returned_ld_lets_fix_ed_cmr(self):
		settings = frappe.get_single("Logistika Settings")
		settings.set("ld_qaytarish_sabablari", [{"sabab": "CMR xato"}])
		settings.save(ignore_permissions=True)
		self.as_(self.broker, ld_module().request_documents, self.ld, "CMR xato")
		self.q(self.edc, "clear_row_file", self.rows[0], "cmr")
		self.q(self.edc, "attach_selected", "cmr", self.file("cmr2.pdf"), [self.rows[0]])
		self.as_(self.edc, ld_module().resend_to_broker, self.ld)
		self.assertEqual(frappe.db.get_value(LD, self.ld, "status"), "Tranzitniy oformleniya qilinyapti")

	def test_returned_ld_lets_replace_invoice(self):
		"""2026-12-11: broker "Invoice imzosiz" deb qaytarsa — ED/CMR xodimi invoice'ni almashtirib qayta jo'natadi;
		brokerga qaytgach invoice yana qulf."""
		settings = frappe.get_single("Logistika Settings")
		settings.set("ld_qaytarish_sabablari", [{"sabab": "Invoice imzosiz"}])
		settings.save(ignore_permissions=True)
		self.as_(self.broker, ld_module().request_documents, self.ld, "Invoice imzosiz")
		self.q(self.edc, "attach_row_file", self.rows[0], "invoice", self.file("inv-signed.pdf"))
		url = self.file("inv-all.pdf")
		self.q(self.edc, "attach_selected", "invoice", url, self.rows)
		self.assertEqual(frappe.db.get_value(ROW, self.rows[0], "invoice"), url)
		self.as_(self.edc, ld_module().resend_to_broker, self.ld)
		self.assertEqual(frappe.db.get_value(LD, self.ld, "status"), "Tranzitniy oformleniya qilinyapti")
		with self.assertRaises(frappe.ValidationError):
			self.q(self.edc, "attach_row_file", self.rows[0], "invoice", self.file("inv-late.pdf"))
		js = open(frappe.get_app_path("logistika", "erp_for_logistics", "doctype", "logistic_documentation", "logistic_documentation.js")).read()
		self.assertNotIn("!x.invoice || !frm.doc.ed_cmr_tayyor", js)  # formada ham qaytarilganda ochiq

	def test_empty_slot_filled_after_ready(self):
		""""Tayyor"dan keyin ortilgan pekin list qatori — bo'sh ED/CMR yuklanadi, to'lganlari o'zgarmaydi."""
		frappe.db.set_value(LD, self.ld, "status", "ED va CMR qilinyapti")  # tayyor, hali brokerga ketmagan
		frappe.db.set_value(ROW, self.rows[1], {"ed": None, "cmr": None})
		self.q(self.edc, "attach_row_file", self.rows[1], "ed", self.file("ed-late.pdf"))
		self.q(self.edc, "attach_selected", "cmr", self.file("cmr-late.pdf"), [self.rows[1]])
		with self.assertRaises(frappe.ValidationError):
			self.q(self.edc, "attach_row_file", self.rows[0], "cmr", self.file("cmr-x.pdf"))

	def test_header_ed_covers_rows(self):
		"""Eski oqim: ED sarlavhada yuklangan qatorli LD — qatorlardan ED so'ralmaydi."""
		from logistika.erp_for_logistics import ld_qatorlar

		frappe.db.set_value(ROW, self.rows[0], "ed", None)
		frappe.db.set_value(LD, self.ld, "ed", self.file("ed-head.pdf"))
		ld_qatorlar.require_rows_ready(frappe.get_doc(LD, self.ld))

	def test_broker_sees_ld_currency(self):
		doc = frappe.get_doc(LD, self.ld)
		doc.run_method("onload")
		self.assertEqual(doc.get_onload("ld_valyuta"), doc.valyuta)

	def test_row_ed_closed_field(self):
		self.assertEqual(frappe.get_meta(ROW).get_field("ed").permlevel, 2)

	def test_existing_fee_row_not_doubled(self):
		frappe.db.set_value(LD, self.ld, "valyuta", "USD")
		doc = frappe.get_doc(LD, self.ld)
		doc.append("xarajatlar", {"harajat_turi": self.acc.dokument_leaf, "summa": 100, "izoh": "qo'lda"})
		doc.flags.status_transition = True
		doc.save(ignore_permissions=True)
		self.done(self.broker, "Тир карнет", 150)
		self.assertEqual([r.summa for r in frappe.get_doc(LD, self.ld).xarajatlar], [150])

	def test_ed_must_be_private(self):
		from frappe.utils.file_manager import save_file

		frappe.db.set_value(LD, self.ld, {"status": "ED va CMR qilinyapti", "ed_cmr_tayyor": 0})
		public = save_file("ochiq.txt", b"ochiq-ed", LD, self.ld, is_private=0).file_url
		with self.assertRaises(frappe.ValidationError):
			self.q(self.edc, "attach_selected", "ed", public, [self.rows[0]])
		with self.assertRaises(frappe.ValidationError):
			self.q(self.edc, "attach_selected", "ed", self.file("e.pdf"), "not-json")


for _name in [n for n in dir(TestBrokerSumma) if n.startswith("test_")]:
	setattr(TestLdTuzatish, _name, None)  # TestBrokerSumma testlari ikki marta ishlamasin
