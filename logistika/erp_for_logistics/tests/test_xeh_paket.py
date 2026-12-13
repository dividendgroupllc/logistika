"""Xitoy Eksport Paketi (2026-12-03): Order + KZ fura bo'yicha bitta yig'uvchi hujjat — har pekin
list (zavod) eksport hujjati bitta qator; amallar qator XEH'ida bajariladi."""

from unittest.mock import patch

import frappe
from logistika.testing import LogistikaTestCase as FrappeTestCase
from frappe.utils.file_manager import save_file

from logistika.erp_for_logistics import xeh_paket
from logistika.erp_for_logistics.ombor_ledger import pull_for_kz_loading
from logistika.erp_for_logistics.tests import test_pekin_izi as tp
from logistika.erp_for_logistics.tests import test_tannarx as base

PAKET = "Xitoy Eksport Paketi"
XEH = "Xitoy Eksport Hujjati"


class TestXehPaket(FrappeTestCase):
	setUp, tearDown = base.TestTannarx.setUp, base.TestTannarx.tearDown
	_arrive, _zavod, _two, _decl, _loading = tp.TestPekinIzi._arrive, tp.TestPekinIzi._zavod, tp.TestPekinIzi._two, tp.TestPekinIzi._decl, tp.TestPekinIzi._loading
	_setup = tp.TestPekinIzi._setup

	def _load_all(self):
		self._setup()
		patch("frappe.publish_realtime").start()
		patch("logistika.erp_for_logistics.topshiriq.enqueue_create_notification").start()
		rows = pull_for_kz_loading(kz_truck=base.KZ_A)
		for row in rows:
			row["fakt_ortilgan"] = row["ombor_fakt"]
		self._loading(rows).submit()
		self.xeh = {frappe.db.get_value(XEH, {"ichki_deklaratsiya": d}): d for d in (self.d1.name, self.d2.name)}
		self.x1, self.x2 = list(self.xeh)
		return frappe.get_doc(PAKET, {"order": self.order2.name, "kz_truck": base.KZ_A})

	def file(self, doctype, name, fname="lic.txt"):
		return save_file(fname, f"{fname}:{frappe.generate_hash(length=6)}".encode(), doctype, name, is_private=1).file_url

	def test_loading_creates_one_package_with_rows(self):
		paket = self._load_all()
		self.assertEqual([(r.zavod, r.ichki_deklaratsiya, r.xitoy_eksport_hujjati, r.status) for r in paket.qatorlar], [
			(self.z1, self.d1.name, self.x1, "Qoralama"), (self.z2, self.d2.name, self.x2, "Qoralama"),
		])
		self.assertEqual(frappe.db.count(PAKET, {"order": self.order2.name}), 1)
		self.assertEqual(paket.kliyent, frappe.db.get_value("Order", self.order2.name, "kliyent"))
		board = xeh_paket.board(paket.name)
		self.assertEqual([(b["zavod"], b["status"], b["litsenziyalar"]) for b in board], [(self.z1, "Qoralama", 0), (self.z2, "Qoralama", 0)])

	def test_status_mirrors_xeh(self):
		from logistika.erp_for_logistics.doctype.xitoy_eksport_hujjati import xitoy_eksport_hujjati as xm

		paket = self._load_all()
		xeh_paket.add_license(self.x1, self.file(PAKET, paket.name))
		xm.send_to_broker(self.x1)
		paket.reload()
		self.assertEqual([r.status for r in paket.qatorlar], ["Brokerda", "Qoralama"])

	def test_bulk_license_and_send(self):
		paket = self._load_all()
		fayl = self.file(PAKET, paket.name)
		res = xeh_paket.bulk(paket.name, "license", frappe.as_json([self.x1, self.x2]), fayl=fayl)
		self.assertEqual((sorted(res["ok"]), res["xato"]), (sorted([self.x1, self.x2]), []))
		self.assertEqual([r.fayl for r in frappe.get_doc(XEH, self.x2).litsenziyalar], [fayl])
		res = xeh_paket.bulk(paket.name, "send", frappe.as_json([self.x1, self.x2]))
		self.assertEqual(len(res["ok"]), 2)
		self.assertEqual({frappe.db.get_value(XEH, x, "status") for x in (self.x1, self.x2)}, {"Brokerda"})

	def test_bulk_reports_errors(self):
		paket = self._load_all()
		xeh_paket.add_license(self.x1, self.file(PAKET, paket.name))
		res = xeh_paket.bulk(paket.name, "send", frappe.as_json([self.x1, self.x2]))
		self.assertEqual(res["ok"], [self.x1])
		self.assertEqual([e["xeh"] for e in res["xato"]], [self.x2])  # litsenziyasiz
		self.assertEqual(frappe.db.get_value(XEH, self.x2, "status"), "Qoralama")
		with self.assertRaises(frappe.ValidationError):
			xeh_paket.bulk(paket.name, "send", frappe.as_json(["XEH-begona"]))  # paketda yo'q

	def test_board_lists_uploaded_files(self):  # 2026-12-08: broker faqat "1" ko'rardi, fayl yo'q
		from logistika.erp_for_logistics.doctype.xitoy_eksport_hujjati import xitoy_eksport_hujjati as xm

		paket = self._load_all()
		lic = self.file(PAKET, paket.name, "458lit.xlsx")
		xeh_paket.add_license(self.x1, lic)
		xm.send_to_broker(self.x1)
		with patch.object(xm, "_reasons", return_value=["Dosmotr"]):
			xm.request_documents(self.x1, "Dosmotr")
		extra = self.file(PAKET, paket.name, "invoice.txt")
		xeh_paket.add_extra(self.x1, extra)
		row = next(b for b in xeh_paket.board(paket.name) if b["xeh"] == self.x1)
		name = lambda url: frappe.db.get_value("File", {"file_url": url}, "file_name")  # noqa: E731
		self.assertEqual(row["hujjatlar"], [
			{"tur": "Litsenziya", "url": lic, "nomi": name(lic)},
			{"tur": "Qo'shimcha hujjat", "url": extra, "nomi": name(extra)},
		])
		self.assertTrue(row["hujjatlar"][0]["nomi"].startswith("458lit"))
		js = open(frappe.get_app_path("logistika", "erp_for_logistics", "doctype", "xitoy_eksport_paketi", "xitoy_eksport_paketi.js")).read()
		self.assertIn("x.hujjatlar", js)

	def test_license_file_must_belong_here(self):
		self._load_all()
		with self.assertRaises(frappe.ValidationError):
			xeh_paket.add_license(self.x1, "/private/files/begona.txt")

	def test_package_unique_per_truck(self):
		paket = self._load_all()
		with self.assertRaises(frappe.DuplicateEntryError):
			frappe.get_doc({"doctype": PAKET, "order": self.order2.name, "kz_truck": base.KZ_A}).insert(ignore_permissions=True)
		self.assertEqual(xeh_paket.ensure(self.order2.name, base.KZ_A, self.x1), paket.name)
		self.assertEqual(len(frappe.get_doc(PAKET, paket.name).qatorlar), 2)

	def test_patch_links_existing(self):
		from logistika.patches.v1_1 import xeh_paket as patch_module

		paket = self._load_all()
		frappe.delete_doc(PAKET, paket.name, ignore_permissions=True, force=True)
		patch_module.execute()
		paket = frappe.get_doc(PAKET, {"order": self.order2.name, "kz_truck": base.KZ_A})
		self.assertEqual({r.xitoy_eksport_hujjati for r in paket.qatorlar}, {self.x1, self.x2})

	def test_draft_xeh_can_be_deleted(self):
		paket = self._load_all()
		frappe.delete_doc(XEH, self.x2, ignore_permissions=True)
		self.assertEqual([r.xitoy_eksport_hujjati for r in frappe.get_doc(PAKET, paket.name).qatorlar], [self.x1])
		frappe.delete_doc(XEH, self.x1, ignore_permissions=True)
		self.assertFalse(frappe.db.exists(PAKET, paket.name))  # bo'sh paket ham o'chadi
