"""Xitoy eksport hujjati (2026-12-09):
- paketda bir nechta turdagi hujjat (turlar — Settings): bitta hujjat bir nechta zavod qatoriga;
  zip — ichidagi har fayl alohida hujjat; har hujjatni almashtirish va olib tashlash mumkin;
- "Biz qilmaymiz" — izoh bilan, qator yashil, brokerga bormaydi (qaytarish mumkin);
- broker ED'ni yuklaydi (almashtira oladi) va "ED tayyor"ni bosadi — keyin ichki logistika to'lovchini tanlaydi;
- to'lov: zavod va/yoki mijoz, summalar qo'lda (Settings'dan emas)."""

import io
import zipfile

import frappe
from frappe.utils.file_manager import save_file

from logistika.erp_for_logistics import order_ochirish as oo
from logistika.erp_for_logistics import xeh_paket
from logistika.erp_for_logistics.doctype.xitoy_eksport_hujjati import xitoy_eksport_hujjati as xeh
from logistika.erp_for_logistics.tests import test_xitoy_eksport as base

PAKET, XEH = "Xitoy Eksport Paketi", "Xitoy Eksport Hujjati"
KZ = "_T XH KZ"


class TestXehHujjatlar(base.TestXitoyEksport):
	def two(self):
		d1, d2 = self.new_doc(("_T E1",)), self.new_doc(("_T E2",))
		paket = xeh_paket.ensure(self.order.name, KZ, d1.name)
		xeh_paket.ensure(self.order.name, KZ, d2.name)
		return paket, d1.name, d2.name

	def paket_file(self, paket, name, content=None):
		return save_file(name, content or f"{name}:{frappe.generate_hash(length=6)}".encode(), PAKET, paket, is_private=1).file_url

	def docs_of(self, name):
		return [(r.turi, r.fayl) for r in frappe.get_doc(XEH, name).litsenziyalar if r.turi]

	# ---------- hujjatlar ----------
	def test_document_types_from_settings(self):
		self.assertIn("Litsenziya", xeh_paket.doc_types())
		frappe.db.set_single_value("Logistika Settings", "eksport_hujjat_turlari", "Invoys\nSertifikat")
		self.assertEqual(xeh_paket.doc_types(), ["Invoys", "Sertifikat"])

	def test_one_document_for_several_factories(self):
		paket, x1, x2 = self.two()
		url = self.paket_file(paket, "invoys.txt")
		res = self.as_(self.log, xeh_paket.add_documents, paket, url, "Invoys", frappe.as_json([x1, x2]))
		self.assertEqual(sorted(res["ok"]), sorted([x1, x2]))
		self.assertEqual(self.docs_of(x1), [("Invoys", url)])
		self.assertEqual(self.docs_of(x2), [("Invoys", url)])
		listed = next(d for d in xeh_paket.package_documents(paket) if d["url"] == url)
		self.assertEqual((listed["turi"], sorted(listed["xehs"])), ("Invoys", sorted([x1, x2])))
		with self.assertRaises(frappe.ValidationError):
			self.as_(self.log, xeh_paket.add_documents, paket, url, "Begona tur", frappe.as_json([x1]))

	def test_zip_unpacked_into_separate_documents(self):
		paket, x1, _x2 = self.two()
		buf = io.BytesIO()
		with zipfile.ZipFile(buf, "w") as z:
			z.writestr("sert-a.txt", "A" + frappe.generate_hash(length=6))
			z.writestr("sert-b.txt", "B" + frappe.generate_hash(length=6))
		url = self.paket_file(paket, "hujjatlar.zip", buf.getvalue())
		self.as_(self.log, xeh_paket.add_documents, paket, url, "Sertifikat", frappe.as_json([x1]))
		docs = self.docs_of(x1)
		self.assertEqual(len(docs), 2)
		self.assertTrue(all(t == "Sertifikat" and not u.endswith(".zip") for t, u in docs))

	def test_replace_and_remove_everywhere(self):
		paket, x1, x2 = self.two()
		old = self.paket_file(paket, "shartnoma.txt")
		self.as_(self.log, xeh_paket.add_documents, paket, old, "Shartnoma", frappe.as_json([x1, x2]))
		new = self.paket_file(paket, "shartnoma2.txt")
		self.as_(self.log, xeh_paket.replace_document, paket, old, new)
		self.assertEqual(self.docs_of(x1), [("Shartnoma", new)])
		self.assertEqual(self.docs_of(x2), [("Shartnoma", new)])
		with self.assertRaises(frappe.ValidationError):
			self.as_(self.log, xeh_paket.replace_document, paket, new, "/private/files/begona.txt")
		self.as_(self.log, xeh_paket.remove_document, paket, new)
		self.assertEqual(self.docs_of(x1), [])
		with self.assertRaises(frappe.PermissionError):
			self.as_(self.broker, xeh_paket.remove_document, paket, old)

	# ---------- biz qilmaymiz ----------
	def test_skip_with_comment_and_back(self):
		paket, x1, x2 = self.two()
		with self.assertRaises(frappe.ValidationError):
			self.as_(self.log, xeh.skip, x1, "  ")
		self.as_(self.log, xeh.skip, x1, "Zavod o'zi qiladi")
		self.assertEqual(frappe.db.get_value(XEH, x1, ["status", "qilinmaydi_izoh"]), (xeh.SKIP, "Zavod o'zi qiladi"))
		with self.assertRaises(frappe.ValidationError):
			self.as_(self.log, xeh.send_to_broker, x1)
		row = next(r for r in xeh_paket.board(paket) if r["xeh"] == x1)
		self.assertEqual((row["status"], row["qilinmaydi_izoh"]), (xeh.SKIP, "Zavod o'zi qiladi"))
		self.as_(self.log, xeh.unskip, x1)
		self.assertEqual(frappe.db.get_value(XEH, x1, "status"), xeh.QORALAMA)
		res = self.as_(self.log, xeh_paket.bulk, paket, "skip", frappe.as_json([x1, x2]), izoh="Mijoz qiladi")
		self.assertEqual(len(res["ok"]), 2)
		self.assertEqual({r.status for r in frappe.get_doc(PAKET, paket).qatorlar}, {xeh.SKIP})

	# ---------- broker ED ----------
	def test_ed_uploaded_replaced_then_ready(self):
		doc = self.new_doc()
		self.as_(self.log, xeh.send_to_broker, doc.name)
		with self.assertRaises(frappe.ValidationError):
			self.as_(self.broker, xeh.ed_ready, doc.name)  # ED hali yo'q
		self.as_(self.broker, xeh.upload_export_document, doc.name, self.broker_file(doc, name="ed1.txt"))
		self.assertEqual(self.status(doc), "Brokerda")
		second = self.broker_file(doc, name="ed2.txt")
		self.as_(self.broker, xeh.upload_export_document, doc.name, second)
		holder = frappe.db.get_value(XEH, doc.name, "eksport_hujjat")
		self.assertEqual(frappe.db.get_value(xeh.HOLDER, holder, "fayl"), second)
		self.notify.reset_mock()
		self.as_(self.broker, xeh.ed_ready, doc.name)
		self.assertEqual(self.status(doc), "To'lovchi tanlanmoqda")
		self.assertIn(self.log, self.notify.call_args[0][0])

	def test_one_ed_for_several_factories(self):
		"""2026-12-09: broker bitta ED faylini belgilangan zavodlarga birdan yuklaydi va "ED tayyor"ni
		birdan bosadi; ED ichki logistikaga baribir yopiq."""
		from frappe.core.doctype.file.utils import find_file_by_url

		paket, x1, x2 = self.two()
		for x in (x1, x2):
			self.as_(self.log, xeh.send_to_broker, x)
		url = self.broker_file(frappe._dict(name=x1), name="umumiy_ed.txt")
		with self.assertRaises(frappe.PermissionError):
			self.as_(self.log, xeh_paket.upload_ed, paket, url, frappe.as_json([x1, x2]))
		with self.assertRaises(frappe.ValidationError):
			self.as_(self.broker, xeh_paket.upload_ed, paket, self.paket_file(paket, "ochiq.txt"), frappe.as_json([x1, x2]))
		res = self.as_(self.broker, xeh_paket.upload_ed, paket, url, frappe.as_json([x1, x2]))
		self.assertEqual(sorted(res["ok"]), sorted([x1, x2]))
		for x in (x1, x2):
			holder = frappe.db.get_value(XEH, x, "eksport_hujjat")
			self.assertEqual(frappe.db.get_value(xeh.HOLDER, holder, "fayl"), url)
			self.assertEqual(frappe.db.get_value(XEH, x, "status"), "Brokerda")
		self.assertFalse(self.as_(self.log, find_file_by_url, url))
		res = self.as_(self.broker, xeh_paket.bulk, paket, "ed_ready", frappe.as_json([x1, x2]))
		self.assertEqual(len(res["ok"]), 2)
		self.assertEqual({frappe.db.get_value(XEH, x, "status") for x in (x1, x2)}, {"To'lovchi tanlanmoqda"})

	# ---------- to'lov ----------
	def test_factory_and_client_both_pay_own_amounts(self):
		doc = self.new_doc()
		self.to_payment(doc)
		self.as_(self.log, xeh.set_payer, doc.name, zavod_summa=300, mijoz_summa=200, valyuta="CNY")
		d = frappe.get_doc(XEH, doc.name)
		self.assertEqual((d.status, d.kim_tolaydi, d.zavod_summa, d.mijoz_summa, d.summa), ("Yakunlandi", "Ikkalasi", 300, 200, 500))
		self.assertEqual(frappe.db.get_value("Sales Invoice", d.sales_invoice, "customer"), self.order.xitoy_postavshik)
		self.assertEqual(frappe.db.get_value("Sales Invoice", d.sales_invoice_mijoz, "customer"), self.order.kliyent)
		vouchers = oo.preview(doc.order)["vouchers"]["Sales Invoice"]
		self.assertIn(d.sales_invoice_mijoz, vouchers)

	def test_amount_entered_not_from_settings(self):
		frappe.db.set_single_value("Logistika Settings", "broker_xizmat_summa", 750)
		doc = self.new_doc()
		self.to_payment(doc)
		with self.assertRaises(frappe.ValidationError):
			self.as_(self.log, xeh.set_payer, doc.name, "Zavod")  # summasiz
		self.as_(self.log, xeh.set_payer, doc.name, mijoz_summa=120)
		d = frappe.get_doc(XEH, doc.name)
		self.assertEqual((d.kim_tolaydi, d.tolovchi, d.summa), ("Mijoz", self.order.kliyent, 120))


for _name in dir(base.TestXitoyEksport):
	if _name.startswith("test_") and _name not in TestXehHujjatlar.__dict__:
		setattr(TestXehHujjatlar, _name, None)
