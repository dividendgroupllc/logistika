"""LD qatorli rejim (2026-12-03, spec docs/superpowers/specs/2026-12-03-ld-xeh-zavod-qatorlari-design.md):
har pekin list (zavod invoice'i) — bitta qator, o'z peregruz/invoice/CMR/CO fayllari bilan."""

from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import today

from logistika.erp_for_logistics.ombor_ledger import pull_for_kz_loading
from logistika.erp_for_logistics.tests import test_ld_zavodlar as tl
from logistika.erp_for_logistics.tests import test_tannarx as base
from logistika.erp_for_logistics.tests import test_zavodlar as tz

LD = "Logistic Documentation"


class LdQatorBase(FrappeTestCase):
	setUp, tearDown = base.TestTannarx.setUp, base.TestTannarx.tearDown
	_row, _arrive, _zavod, _two, _decl = tl.TestLdZavodlar._row, tz.TestZavodlar._arrive, tz.TestZavodlar._zavod, tz.TestZavodlar._two, tz.TestZavodlar._decl
	_load = tl.TestLdZavodlar._load

	def _submit_loading(self):
		self._arrive()
		frappe.get_doc(
			{"doctype": "Truck Dispatch", "hujjat_sanasi": today(), "order": self.order2.name, "mashina_raqami": base.KZ_A, "tonna": 25, "kub": 90}
		).insert(ignore_permissions=True)
		loading = frappe.get_doc({"doctype": "KZ Truck Loading", "sana": today(), "kz_truck": base.KZ_A, "yuklar": pull_for_kz_loading(kz_truck=base.KZ_A)})
		for row in loading.yuklar:
			row.fakt_ortilgan = row.ombor_fakt
		loading.insert(ignore_permissions=True)
		loading.submit()
		return frappe.get_doc(LD, {"order": self.order2.name, "kz_truck": base.KZ_A})

	def _load_two_lists(self):
		"""Bir zavodning ikki pekin listi + ikkinchi zavod."""
		patch("logistika.erp_for_logistics.bosqich_xabar._queue").start()
		self.addCleanup(patch.stopall)
		od = self._two()
		self.d1 = self._decl(od, 5, self.z1)
		self.d1b = frappe.get_doc(
			{"doctype": "Ichki Deklaratsiya", "order_detail": od.name, "xitoy_mashina_nomeri": tz.PLATE, "xitoy_postavshik": self.z1, "pekin_raqami": "INV-2", "pekin_list": base.pekin(2)}
		)
		self.d1b.pekin_list[0].part_name = "P-ikkinchi"
		self.d1b.insert(ignore_permissions=True)
		self.d2 = self._decl(od, 7, self.z2)
		return self._submit_loading()


class TestLdQatorSxema(LdQatorBase):
	def test_auto_ld_has_row_per_pekin_list(self):
		ld = self._load()
		self.assertEqual(ld.qatorli, 1)
		self.assertEqual([(r.zavod, r.ichki_deklaratsiya) for r in ld.co_zavodlar], [(self.z1, self.d1.name), (self.z2, self.d2.name)])

	def test_two_lists_one_factory_two_rows(self):
		ld = self._load_two_lists()
		self.assertEqual(
			[(r.zavod, r.ichki_deklaratsiya, r.pekin_raqami) for r in ld.co_zavodlar],
			[(self.z1, self.d1.name, None), (self.z1, self.d1b.name, "INV-2"), (self.z2, self.d2.name, None)],
		)

	def test_rows_locked_by_hand(self):
		ld = self._load()
		ld.co_zavodlar[0].invoice = "/private/files/inv.pdf"
		with self.assertRaises(frappe.ValidationError):
			ld.save(ignore_permissions=True)
		ld.reload()
		ld.qatorli = 0
		with self.assertRaises(frappe.ValidationError):
			ld.save(ignore_permissions=True)

	def test_legacy_ld_keeps_factory_rows(self):
		self._load()
		legacy = frappe.get_doc({"doctype": LD, "order": self.order2.name, "kz_truck": "_T LDQ boshqa"}).insert(ignore_permissions=True)
		self.assertEqual(legacy.qatorli, 0)
		self.assertEqual([(r.zavod, r.ichki_deklaratsiya) for r in legacy.co_zavodlar], [(self.z1, None), (self.z2, None)])

	def test_patch_marks_empty_drafts(self):
		from logistika.patches.v1_1 import ld_qatorli

		ld = self._load()
		frappe.db.set_value(LD, ld.name, "qatorli", 0)
		frappe.db.sql("delete from `tabLD CO Zavod` where parent = %s", ld.name)
		frappe.get_doc({"doctype": "LD CO Zavod", "parent": ld.name, "parenttype": LD, "parentfield": "co_zavodlar", "zavod": self.z2, "co": "/private/files/co-2.pdf", "idx": 1}).db_insert()
		started = frappe.get_doc({"doctype": LD, "order": self.order2.name, "kz_truck": "_T LDQ eski", "peregruz_hujjat": None}).insert(ignore_permissions=True)
		frappe.db.set_value(LD, started.name, "peregruz_hujjat", "/private/files/p.pdf")
		ld_qatorli.execute()
		ld.reload()
		self.assertEqual(ld.qatorli, 1)
		self.assertEqual([(r.ichki_deklaratsiya, r.co) for r in ld.co_zavodlar], [(self.d1.name, None), (self.d2.name, "/private/files/co-2.pdf")])
		self.assertEqual(frappe.db.get_value(LD, started.name, "qatorli"), 0)


TL = "Tashqi logistika bo'limi"


class JarayonBase(LdQatorBase):
	"""Ikki zavodli qatorli LD + LD xodimlari va Telegram mock'lari."""

	def setUp(self):
		from logistika.erp_for_logistics import ld_telegram, topshiriq
		from logistika.erp_for_logistics.tests.test_ld_jarayon import ensure_user

		LdQatorBase.setUp(self)
		self.per = ensure_user("_t_ld_peregruz@example.com", TL)
		self.edc = ensure_user("_t_ld_edcmr@example.com", TL)
		self.co = ensure_user("_t_ld_co@example.com", TL)
		settings = frappe.get_single("Logistika Settings")
		settings.update({"ld_peregruz_xodimi": self.per, "ld_ed_cmr_xodimi": self.edc, "ld_co_xodimi": self.co})
		settings.save(ignore_permissions=True)
		patch("frappe.publish_realtime").start()
		patch.object(topshiriq, "enqueue_create_notification").start()
		patch("frappe.db.commit").start()
		self.chats = patch.object(ld_telegram, "get_order_chat_ids", return_value=["111"]).start()
		self.sent = patch.object(ld_telegram, "send_document", return_value=True).start()
		patch.object(ld_telegram, "send_message", return_value=True).start()
		self.ld = self._load().name
		self.rows = [r.name for r in frappe.get_doc(LD, self.ld).co_zavodlar]

	def tearDown(self):
		patch.stopall()
		frappe.set_user("Administrator")
		LdQatorBase.tearDown(self)  # noqa

	def as_(self, user, fn, *args, **kwargs):
		frappe.set_user(user)
		try:
			return fn(*args, **kwargs)
		finally:
			frappe.set_user("Administrator")

	def q(self, user, method, *args, **kwargs):
		from logistika.erp_for_logistics import ld_qatorlar

		return self.as_(user, getattr(ld_qatorlar, method), self.ld, *args, **kwargs)

	def file(self, name):
		from frappe.utils.file_manager import save_file

		name = name.replace(".pdf", ".txt")  # Frappe .pdf tarkibini tekshiradi
		return save_file(name, f"{name}:{frappe.generate_hash(length=6)}".encode(), LD, self.ld, is_private=1).file_url

	def status(self):
		return frappe.db.get_value(LD, self.ld, "status")

	def row(self, i):
		return frappe.db.get_value("LD CO Zavod", self.rows[i], ["peregruz", "peregruz_sent", "invoice", "cmr", "co"], as_dict=True)

	def send(self, i):
		self.q(self.per, "attach_row_file", self.rows[i], "peregruz", self.file(f"p{i}.pdf"))
		self.q(self.per, "send_row", self.rows[i])

	def invoice(self, i):
		self.q(self.per, "attach_row_file", self.rows[i], "invoice", self.file(f"inv{i}.pdf"))


class TestLdQatorJarayon(JarayonBase):
	"""Qator: peregruz → jo'natish → invoice → CMR; LD holati qatorlardan."""

	def test_send_row_moves_to_invoice_waiting(self):
		self.send(0)
		self.assertEqual(self.row(0).peregruz_sent, 1)
		self.assertEqual(self.row(1).peregruz_sent, 0)
		self.assertEqual(self.status(), "Invoice kutilmoqda")
		self.assertIn(self.z1, self.sent.call_args.kwargs.get("caption") or self.sent.call_args.args[2])

	def test_send_all_sends_rows_with_peregruz(self):
		self.q(self.per, "attach_row_file", self.rows[0], "peregruz", self.file("p0.pdf"))
		self.q(self.per, "attach_row_file", self.rows[1], "peregruz", self.file("p1.pdf"))
		self.q(self.per, "send_all")
		self.assertEqual([self.row(0).peregruz_sent, self.row(1).peregruz_sent], [1, 1])
		with self.assertRaises(frappe.ValidationError):  # jo'natilgan qator peregruzi almashmaydi
			self.q(self.per, "attach_row_file", self.rows[0], "peregruz", self.file("p0b.pdf"))

	def test_invoice_needs_sent_row(self):
		with self.assertRaises(frappe.ValidationError):
			self.invoice(0)

	def test_invoice_all_rows_moves_to_preparing(self):
		self.send(0)
		self.send(1)
		self.invoice(0)
		self.assertEqual(self.status(), "Invoice kutilmoqda")
		self.invoice(1)
		self.assertEqual(self.status(), "Hujjatlar tayyorlanmoqda")

	def test_cmr_needs_row_invoice(self):
		self.send(0)
		with self.assertRaises(frappe.ValidationError):
			self.q(self.edc, "attach_row_file", self.rows[0], "cmr", self.file("c0.pdf"))
		self.invoice(0)
		self.q(self.edc, "attach_row_file", self.rows[0], "cmr", self.file("c0.pdf"))
		self.assertTrue(self.row(0).cmr)

	def _all_invoices(self):
		for i in (0, 1):
			self.send(i)
			self.invoice(i)

	def test_ed_cmr_ready_needs_every_row_cmr(self):
		from logistika.erp_for_logistics.doctype.logistic_documentation import logistic_documentation as ld_module

		self._all_invoices()
		doc = frappe.get_doc(LD, self.ld)
		doc.ed = self.file("ed.pdf")
		self.as_(self.edc, doc.save)
		self.q(self.edc, "attach_row_file", self.rows[0], "cmr", self.file("c0.pdf"))
		with self.assertRaises(frappe.ValidationError):
			self.as_(self.edc, ld_module.mark_ed_cmr_ready, self.ld)
		self.q(self.edc, "attach_row_file", self.rows[1], "cmr", self.file("c1.pdf"))
		self.as_(self.edc, ld_module.mark_ed_cmr_ready, self.ld)
		self.assertEqual(frappe.db.get_value(LD, self.ld, "ed_cmr_tayyor"), 1)

	def test_invoice_replace_only_by_staff_before_ready(self):
		self._all_invoices()
		self.invoice(0)  # almashtirish — ED/CMR tayyor bo'lguncha mumkin
		frappe.db.set_value(LD, self.ld, "ed_cmr_tayyor", 1)
		with self.assertRaises(frappe.ValidationError):
			self.invoice(0)

	def test_only_step_user(self):
		self._all_invoices()
		with self.assertRaises(frappe.PermissionError):
			self.q(self.co, "attach_row_file", self.rows[0], "cmr", self.file("c0.pdf"))

	def test_legacy_buttons_rejected(self):
		from logistika.erp_for_logistics.doctype.logistic_documentation import logistic_documentation as ld_module

		with self.assertRaises(frappe.ValidationError):
			self.as_(self.per, ld_module.upload_invoice, self.ld, self.file("inv.pdf"))

	def test_row_peregruz_pdf_only_that_list(self):
		info = self.q(self.per, "row_peregruz_rows", self.rows[0])
		self.assertEqual({r["part_name"] for r in info["rows"]}, {f"P-{self.z1}"})
		res = self.q(self.per, "make_row_peregruz_pdf", self.rows[0], frappe.as_json(info["rows"]))
		self.assertEqual(self.row(0).peregruz, res["file_url"])


class TestLdQatorMijoz(JarayonBase):
	"""Mijoz invoice'ni qatorga (kabinet, bot); broker va mijoz qator fayllarini ko'rishi."""

	def setUp(self):
		JarayonBase.setUp(self)
		self.kliyent = frappe.db.get_value("Order", self.order2.name, "kliyent")
		self.send(0)
		self.send(1)

	def save(self, row, customers=None, name="inv.pdf"):
		from logistika.erp_for_logistics import pekin_invoice
		from logistika.erp_for_logistics.tests.test_telegram import pdf_bytes

		with patch("logistika.erp_for_logistics.pekin_invoice._advance_status"):
			return pekin_invoice.save_pekin_invoice(self.ld, customers or [self.kliyent], name, pdf_bytes(), row=row)

	def test_client_uploads_invoice_to_row(self):
		url = self.save(self.rows[1])
		self.assertEqual(self.row(1).invoice, url)
		self.assertTrue(url.startswith("/private/files/"))
		self.assertFalse(self.row(0).invoice)
		self.save(self.rows[0])
		self.assertEqual(self.status(), "Hujjatlar tayyorlanmoqda")

	def test_client_row_rules(self):
		with self.assertRaises(frappe.PermissionError):
			self.save(self.rows[0], customers=["_T Begona Mijoz"])
		with self.assertRaises(frappe.ValidationError):
			self.save(None)  # qatorli LD — qator majburiy
		with self.assertRaises(frappe.PermissionError):
			self.save("boshqa-qator")
		self.save(self.rows[0])
		with self.assertRaises(frappe.ValidationError):
			self.save(self.rows[0])  # ikkinchi marta — yo'q

	def test_awaiting_lists_rows(self):
		from logistika.mini_app.stages import awaiting_pekin_invoice

		self.save(self.rows[0])
		pending = awaiting_pekin_invoice([self.order2.name])
		self.assertEqual([(p["name"], p["row"], p["zavod"]) for p in pending], [(self.ld, self.rows[1], self.z2)])

	def test_bot_buttons_per_row_and_attach(self):
		from logistika.api import telegram_webhook as wh
		from logistika.erp_for_logistics.tests.test_telegram import pdf_bytes

		message = {"document": {"file_id": "F1", "file_name": "invoice.pdf", "file_size": 10}}
		with patch.object(wh, "_chat_customers", return_value=[self.kliyent]), patch.object(wh, "chat_language", return_value="uz"), patch.object(wh, "send_message") as send:
			self.assertTrue(wh._offer_invoice_targets("555", message))
			buttons = [b for row in send.call_args.kwargs["reply_markup"]["inline_keyboard"] for b in row]
			self.assertEqual([b["callback_data"].rsplit(":", 1)[1] for b in buttons], self.rows)
			self.assertIn(self.z2, buttons[1]["text"])
			self.assertTrue(all(len(b["callback_data"].encode()) <= 64 for b in buttons))
			with patch.object(wh, "download_incoming_file", return_value=(pdf_bytes(), "f.pdf")), patch("logistika.erp_for_logistics.pekin_invoice._advance_status"):
				wh._attach_invoice("555", buttons[1]["callback_data"])
		self.assertTrue(self.row(1).invoice)
		self.assertFalse(self.row(0).invoice)

	def test_broker_sees_row_invoice_not_peregruz(self):
		from logistika.erp_for_logistics import ld_ruxsat
		from logistika.erp_for_logistics.tests.test_ld_jarayon import ensure_user

		broker = ensure_user("_t_ld_broker@example.com", "Tashqi broker")
		frappe.db.set_value(LD, self.ld, "broker", broker)
		url = self.save(self.rows[0])
		file = lambda u: frappe._dict(attached_to_doctype=LD, attached_to_name=self.ld, file_url=u)  # noqa: E731
		self.assertIsNone(ld_ruxsat.file_permission(file(url), user=broker))
		self.assertFalse(ld_ruxsat.file_permission(file(self.row(0).peregruz), user=broker))

	def test_client_sees_sent_row_peregruz_and_invoice(self):
		from logistika.mini_app.documents import visible_documents, visible_file_url

		ctx = frappe._dict(customers=[self.kliyent])
		with patch("logistika.mini_app.documents.own_orders", return_value=[self.order2.name]):
			self.save(self.rows[0])
			items = {(d["doctype"], d["name"], d["field"]) for d in visible_documents(ctx)}
			self.assertIn(("LD CO Zavod", self.rows[0], "peregruz"), items)
			self.assertIn(("LD CO Zavod", self.rows[0], "invoice"), items)
			self.assertNotIn(("LD CO Zavod", self.rows[0], "cmr"), items)
			self.assertEqual(visible_file_url(ctx, "LD CO Zavod", self.rows[0], "invoice"), self.row(0).invoice)
			self.assertIsNone(visible_file_url(ctx, "LD CO Zavod", self.rows[0], "co"))


class TestLdQatorTuzatish(JarayonBase):
	"""Yakuniy tekshiruv topilmalari (2026-12-03)."""

	def test_broker_can_load_form_rows(self):
		from logistika.erp_for_logistics import ld_ruxsat
		from logistika.erp_for_logistics.tests.test_ld_jarayon import ensure_user

		broker = ensure_user("_t_ld_broker@example.com", "Tashqi broker")

		def hit(method):
			frappe.local.request = frappe._dict(path=f"/api/method/{method}")
			try:
				self.as_(broker, ld_ruxsat.guard_request)
			finally:
				del frappe.local.request

		hit("logistika.erp_for_logistics.ld_qatorlar.form_rows")
		with self.assertRaises(frappe.PermissionError):
			hit("logistika.erp_for_logistics.ld_qatorlar.attach_row_file")

	def test_staff_invoice_without_telegram(self):
		self.chats.return_value = []  # mijozda Telegram yo'q — jo'natib bo'lmaydi
		self.q(self.per, "attach_row_file", self.rows[0], "peregruz", self.file("p0.pdf"))
		self.q(self.per, "send_row", self.rows[0])
		self.assertEqual(self.row(0).peregruz_sent, 0)
		self.invoice(0)  # xodim invoice'ni o'zi yuklaydi
		self.assertTrue(self.row(0).invoice)
		with self.assertRaises(frappe.ValidationError):
			self.invoice(1)  # peregruzsiz qator — hali yo'q

	def test_row_writers_lock_parent(self):
		from logistika.erp_for_logistics import ld_telegram
		from logistika.erp_for_logistics.tests.test_telegram import pdf_bytes
		from logistika.erp_for_logistics import pekin_invoice

		self.q(self.per, "attach_row_file", self.rows[0], "peregruz", self.file("p0.pdf"))
		with patch("frappe.get_doc", wraps=frappe.get_doc) as get_doc:
			ld_telegram.deliver_ld_row(self.ld, self.rows[0])
		self.assertTrue(any(c.args[:1] == (LD,) and c.kwargs.get("for_update") for c in get_doc.call_args_list))
		kliyent = frappe.db.get_value("Order", self.order2.name, "kliyent")
		with patch("frappe.get_doc", wraps=frappe.get_doc) as get_doc, patch("logistika.erp_for_logistics.pekin_invoice._advance_status"):
			pekin_invoice.save_pekin_invoice(self.ld, [kliyent], "i.pdf", pdf_bytes(), row=self.rows[0])
		self.assertTrue(any(c.args[:1] == (LD,) and c.kwargs.get("for_update") for c in get_doc.call_args_list))

	def test_co_ready_ignores_unloaded_rows(self):
		from logistika.erp_for_logistics import ld_qatorlar
		from logistika.erp_for_logistics.doctype.logistic_documentation import logistic_documentation as ld_module

		frappe.db.set_value(LD, self.ld, "status", "Hujjatlar tayyorlanmoqda")
		self.q(self.co, "attach_row_file", self.rows[0], "co", self.file("co0.pdf"))
		first = frappe.db.get_value("LD CO Zavod", self.rows[0], "ichki_deklaratsiya")
		with patch.object(ld_qatorlar, "active_names", return_value={first}):
			self.as_(self.co, ld_module.mark_co_ready, self.ld)
		self.assertEqual(frappe.db.get_value(LD, self.ld, "co_tayyor"), 1)

	def test_labels_distinct_without_number(self):
		from logistika.erp_for_logistics import ld_qatorlar

		rows = frappe.get_doc(LD, self.ld).co_zavodlar
		rows[1].zavod = rows[0].zavod  # bir zavod, raqamsiz ikki pekin list
		labels = {ld_qatorlar._label(r) for r in rows}
		self.assertEqual(len(labels), 2)


class TestLdQatorKechOrtish(LdQatorBase):
	def test_late_list_synced_and_blocks_ready(self):
		"""Keyin (Peregruz bilan) ortilgan pekin list — LD qatoriga o'zi qo'shiladi; qatori bo'lmasa ham
		"tayyor" tekshiruvi uni yetishmaydi deb hisoblaydi."""
		from logistika.erp_for_logistics import kz_fura, ld_qatorlar, ld_zavodlar

		ld = self._load()
		loading = frappe.get_last_doc("KZ Truck Loading", filters={"kz_truck": base.KZ_A, "docstatus": 1})
		frappe.db.sql("delete from `tabLD CO Zavod` where parent = %s and ichki_deklaratsiya = %s", (ld.name, self.d2.name))
		ld.reload()
		self.assertEqual([r.ichki_deklaratsiya for r in ld.co_zavodlar], [self.d1.name])
		with self.assertRaises(frappe.ValidationError) as e:
			ld_qatorlar.require_rows_ready(ld)  # d2 ortilgan, qatori yo'q
		self.assertIn(self.z2, str(e.exception))
		kz_fura.ensure_lds(loading)  # mavjud qatorli LD qayta sinxronlanadi (Peregruz ham chaqiradi)
		ld.reload()
		self.assertEqual([r.ichki_deklaratsiya for r in ld.co_zavodlar], [self.d1.name, self.d2.name])


class TestLdPeregruzFayl(JarayonBase):
	"""Peregruz — xodim yuklagan hujjat; rasm bo'lsa PDF'ga aylantiriladi (mijozga PDF ketadi)."""

	def test_image_peregruz_becomes_pdf(self):
		import io

		from frappe.utils.file_manager import save_file
		from PIL import Image

		buf = io.BytesIO()
		Image.new("RGB", (40, 30), (200, 10, 10)).save(buf, format="PNG")
		url = save_file("peregruz.png", buf.getvalue(), LD, self.ld, is_private=1).file_url
		self.q(self.per, "attach_row_file", self.rows[0], "peregruz", url)
		saved = self.row(0).peregruz
		self.assertTrue(saved.endswith(".pdf"), saved)
		content = frappe.get_doc("File", {"file_url": saved}).get_content()
		self.assertTrue(content.startswith(b"%PDF"))
		self.q(self.per, "send_row", self.rows[0])
		self.assertTrue(self.sent.call_args.args[1].endswith(".pdf"))

	def _docx(self):
		from frappe.utils.file_manager import save_file

		return save_file("peregruz.docx", b"PK\x03\x04 word " + frappe.generate_hash(length=6).encode(), LD, self.ld, is_private=1).file_url

	def test_word_peregruz_converted_with_office(self):
		from logistika.erp_for_logistics import ld_qatorlar
		from logistika.erp_for_logistics.tests.test_telegram import pdf_bytes

		with patch.object(ld_qatorlar, "_office_to_pdf", return_value=pdf_bytes()) as conv:
			self.q(self.per, "attach_row_file", self.rows[0], "peregruz", self._docx())
		conv.assert_called_once()
		self.assertTrue(self.row(0).peregruz.endswith(".pdf"))

	def test_word_peregruz_kept_without_office(self):
		from logistika.erp_for_logistics import ld_qatorlar

		url = self._docx()
		with patch.object(ld_qatorlar, "_office_to_pdf", return_value=None):
			self.q(self.per, "attach_row_file", self.rows[0], "peregruz", url)
		self.assertEqual(self.row(0).peregruz, url)  # LibreOffice yo'q — fayl o'zi yuboriladi

	def test_pdf_peregruz_sent_as_is(self):
		from frappe.utils.file_manager import save_file

		from logistika.erp_for_logistics.tests.test_telegram import pdf_bytes

		url = save_file("peregruz.pdf", pdf_bytes(), LD, self.ld, is_private=1).file_url
		self.q(self.per, "attach_row_file", self.rows[0], "peregruz", url)
		self.assertEqual(self.row(0).peregruz, url)


class TestLdUmumiyPeregruz(JarayonBase):
	"""Bir nechta pekin list bitta furada — bitta umumiy peregruz (2026-12-03)."""

	def test_one_peregruz_for_all_rows_sent_once(self):
		url = self.file("umumiy.pdf")
		self.q(self.per, "attach_peregruz_all", url)
		self.assertEqual([self.row(0).peregruz, self.row(1).peregruz], [url, url])
		self.q(self.per, "send_all")
		self.assertEqual(self.sent.call_count, 1)  # bitta fayl — bir marta
		caption = self.sent.call_args.kwargs.get("caption")
		self.assertIn(self.z1, caption)
		self.assertIn(self.z2, caption)
		self.assertEqual([self.row(0).peregruz_sent, self.row(1).peregruz_sent], [1, 1])

	def test_send_row_with_shared_file_marks_all(self):
		url = self.file("umumiy.pdf")
		self.q(self.per, "attach_peregruz_all", url)
		self.q(self.per, "send_row", self.rows[0])
		self.assertEqual(self.sent.call_count, 1)
		self.assertEqual([self.row(0).peregruz_sent, self.row(1).peregruz_sent], [1, 1])

	def test_all_skips_sent_rows(self):
		self.send(0)
		url = self.file("umumiy.pdf")
		self.q(self.per, "attach_peregruz_all", url)
		self.assertNotEqual(self.row(0).peregruz, url)  # jo'natilgani o'zgarmaydi
		self.assertEqual(self.row(1).peregruz, url)

	def test_client_sees_shared_peregruz_once(self):
		from logistika.mini_app.documents import visible_documents

		self.q(self.per, "attach_peregruz_all", self.file("umumiy.pdf"))
		self.q(self.per, "send_all")
		ctx = frappe._dict(customers=[frappe.db.get_value("Order", self.order2.name, "kliyent")])
		with patch("logistika.mini_app.documents.own_orders", return_value=[self.order2.name]):
			items = [d for d in visible_documents(ctx) if d["doctype"] == "LD CO Zavod" and d["field"] == "peregruz"]
		self.assertEqual(len(items), 1)
		self.assertIn(self.z1, items[0]["zavod"])
		self.assertIn(self.z2, items[0]["zavod"])

	def test_one_invoice_and_cmr_for_all(self):
		self.q(self.per, "attach_peregruz_all", self.file("umumiy.pdf"))
		self.q(self.per, "send_all")
		inv = self.file("inv.pdf")
		self.q(self.per, "attach_file_all", "invoice", inv)
		self.assertEqual([self.row(0).invoice, self.row(1).invoice], [inv, inv])
		self.assertEqual(self.status(), "Hujjatlar tayyorlanmoqda")
		cmr = self.file("cmr.pdf")
		with self.assertRaises(frappe.PermissionError):
			self.q(self.per, "attach_file_all", "cmr", cmr)  # CMR — ED/CMR xodimi
		self.q(self.edc, "attach_file_all", "cmr", cmr)
		self.assertEqual([self.row(0).cmr, self.row(1).cmr], [cmr, cmr])

	def test_client_invoice_fills_shared_peregruz_rows(self):
		from logistika.erp_for_logistics import pekin_invoice
		from logistika.erp_for_logistics.tests.test_telegram import pdf_bytes
		from logistika.mini_app.stages import awaiting_pekin_invoice

		self.q(self.per, "attach_peregruz_all", self.file("umumiy.pdf"))
		self.q(self.per, "send_all")
		pending = awaiting_pekin_invoice([self.order2.name])
		self.assertEqual(len(pending), 1)  # umumiy peregruz — bitta so'rov
		kliyent = frappe.db.get_value("Order", self.order2.name, "kliyent")
		with patch("logistika.erp_for_logistics.pekin_invoice._advance_status"):
			url = pekin_invoice.save_pekin_invoice(self.ld, [kliyent], "i.pdf", pdf_bytes(), row=pending[0]["row"])
		self.assertEqual([self.row(0).invoice, self.row(1).invoice], [url, url])
		self.assertEqual(self.status(), "Hujjatlar tayyorlanmoqda")


class TestLdYetishmagan(LdQatorBase):
	"""2026-12-01 dan oldin ortilgan KZ furalar — LD ochilmagan; patch hali yo'lga chiqmaganlarga ochadi."""

	def test_patch_creates_missing_ld_for_waiting_trucks(self):
		from logistika.patches.v1_1 import ld_yetishmagan

		ld = self._load()
		frappe.delete_doc(LD, ld.name, ignore_permissions=True, force=True)
		ld_yetishmagan.execute()
		new = frappe.get_doc(LD, {"order": self.order2.name, "kz_truck": base.KZ_A})
		self.assertEqual(new.qatorli, 1)
		self.assertEqual(len(new.co_zavodlar), 2)

	def test_patch_skips_departed_trucks(self):
		from logistika.patches.v1_1 import ld_yetishmagan

		ld = self._load()
		frappe.delete_doc(LD, ld.name, ignore_permissions=True, force=True)
		transit = frappe.db.get_value("KZ Transit", {"order": self.order2.name, "kz_truck": base.KZ_A})
		if transit:
			frappe.db.set_value("KZ Transit", transit, "holati", "Yo'lda")
		else:
			frappe.get_doc({"doctype": "KZ Transit", "order": self.order2.name, "kz_truck": base.KZ_A, "holati": "Yo'lda"}).db_insert()
		ld_yetishmagan.execute()
		self.assertFalse(frappe.db.exists(LD, {"order": self.order2.name, "kz_truck": base.KZ_A}))


class TestLdQatorMayda(JarayonBase):
	"""Yakuniy tekshiruvdan keyinga qoldirilgan kamchiliklar (2026-12-04)."""

	def test_send_row_twice_rejected(self):
		self.send(0)
		with self.assertRaises(frappe.ValidationError):
			self.q(self.per, "send_row", self.rows[0])
		self.assertEqual(self.sent.call_count, 1)

	def test_awaiting_skips_unloaded_rows(self):
		from logistika.erp_for_logistics import ld_qatorlar
		from logistika.mini_app.stages import awaiting_pekin_invoice

		self.send(0)
		self.send(1)
		first = frappe.db.get_value("LD CO Zavod", self.rows[0], "ichki_deklaratsiya")
		with patch.object(ld_qatorlar, "active_names", return_value={first}):
			pending = awaiting_pekin_invoice([self.order2.name])
		self.assertEqual([p["row"] for p in pending], [self.rows[0]])
