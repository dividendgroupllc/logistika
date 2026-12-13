"""O'chirilgan Order'dan qolgan eksport paketlari va ortish rejalari (prod 2026-12-08: Abdulloh-3/4
test Order'lari o'chirilgan, XEP-00007/00009/00011 va KOR'lar qolgan — paket formasida "Hali eksport
hujjati yo'q" va eski qatorlar). Patch ularni, hamda mavjud bo'lmagan XEH'ga ishora qilgan paket
qatorlarini tozalaydi."""

import frappe
from logistika.testing import LogistikaTestCase as FrappeTestCase
from frappe.utils import today

from logistika.erp_for_logistics.tests.utils import make_order, setup_logistika_settings
from logistika.patches.v1_1 import yetim_paketlar

PAKET, QATOR = "Xitoy Eksport Paketi", "Xitoy Eksport Paketi Qator"


class TestYetimPaketlar(FrappeTestCase):
	def setUp(self):
		frappe.db.savepoint("yetim")
		setup_logistika_settings()
		self.order = make_order(kliyent="_T Yetim Mijoz")

	def tearDown(self):
		frappe.db.rollback(save_point="yetim")

	def _paket(self, name, order, xehs):
		frappe.get_doc({"doctype": PAKET, "name": name, "order": order, "kz_truck": "_T YT KZ"}).db_insert()
		for i, x in enumerate(xehs, 1):
			frappe.get_doc({"doctype": QATOR, "name": f"{name}-{i}", "parent": name, "parenttype": PAKET, "parentfield": "qatorlar", "idx": i, "xitoy_eksport_hujjati": x}).db_insert()

	def test_package_of_deleted_order_removed(self):
		self._paket("_T YT P1", "_T Yo'q Order", ["_T YT XEH-yoq"])
		frappe.get_doc({"doctype": "KZ Ortish Rejasi", "name": "_T YT KOR", "order": "_T Yo'q Order", "sana": today(), "kz_truck": "_T YT KZ"}).db_insert()
		yetim_paketlar.execute()
		self.assertFalse(frappe.db.exists(PAKET, "_T YT P1"))
		self.assertFalse(frappe.db.exists(QATOR, {"parent": "_T YT P1"}))
		self.assertFalse(frappe.db.exists("KZ Ortish Rejasi", "_T YT KOR"))

	def test_rows_of_missing_export_docs_removed_live_ones_kept(self):
		frappe.get_doc({"doctype": "Xitoy Eksport Hujjati", "name": "_T YT XEH1", "order": self.order.name, "status": "Qoralama"}).db_insert()
		self._paket("_T YT P2", self.order.name, ["_T YT XEH1", "_T YT XEH-yoq"])
		self._paket("_T YT P3", self.order.name, ["_T YT XEH-yoq2"])
		yetim_paketlar.execute()
		self.assertEqual(frappe.get_all(QATOR, filters={"parent": "_T YT P2"}, pluck="xitoy_eksport_hujjati"), ["_T YT XEH1"])
		self.assertFalse(frappe.db.exists(PAKET, "_T YT P3"))

	def test_package_form_hides_raw_rows(self):
		meta = frappe.get_meta(PAKET)
		self.assertTrue(meta.get_field("sec_qatorlar").hidden)
