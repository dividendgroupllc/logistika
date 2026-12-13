"""Bir nechta zavod (2026-12-01): Order'da zavodlar, Order Detail'da shu yuk zavodlari, pekin list
fura + zavod bo'yicha (fura qatorida jami), Xitoy eksport hujjati har pekin list uchun bittadan
(ortishda o'zi yaratiladi, zavod — pekin listniki)."""

from unittest.mock import patch

import frappe
from logistika.testing import LogistikaTestCase as FrappeTestCase
from frappe.utils import today

from logistika.erp_for_logistics.api import order_detail_plates
from logistika.erp_for_logistics.doctype.order_detail.test_order_detail import make_declaration, make_order_detail
from logistika.erp_for_logistics.ombor_ledger import pull_for_kz_loading
from logistika.erp_for_logistics.tests import test_tannarx as base
from logistika.erp_for_logistics.tests.utils import ensure_customer, make_order

PLATE = "_T ZV1"
XEH = "Xitoy Eksport Hujjati"


class TestZavodlar(FrappeTestCase):
	setUp, tearDown = base.TestTannarx.setUp, base.TestTannarx.tearDown

	def _row(self, od):
		return next(r for r in od.furalar if r.xitoy_mashina_nomeri == PLATE)

	def _arrive(self):
		from logistika.erp_for_logistics.ombor_ledger import pull_for_warehouse_intake

		doc = frappe.get_doc({"doctype": "Warehouse Intake", "sana": today(), "fura": PLATE, "ombor": self.ombor, "items": pull_for_warehouse_intake(PLATE)})
		for row in doc.items:
			row.fakt_qty = row.quantity
		doc.insert(ignore_permissions=True)
		doc.submit()

	def _zavod(self, name):
		group = frappe.db.get_single_value("Logistika Settings", "postavshik_customer_group")
		return ensure_customer(name, "+8613800138001", group)

	def _two(self):
		self.z1, self.z2 = self._zavod("_T Zavod Bir"), self._zavod("_T Zavod Ikki")
		self.order2 = make_order(kliyent="_T ZV Mijoz", zavodlar=[{"zavod": self.z1}, {"zavod": self.z2}])
		od = make_order_detail(self.order2.name, xitoy_mashina_nomeri=PLATE, xitoy_haydovchi=self.driver, zavodlar=[{"zavod": self.z1}, {"zavod": self.z2}])
		return od

	def _decl(self, od, tonnes, zavod):
		doc = frappe.get_doc(
			{"doctype": "Ichki Deklaratsiya", "order_detail": od.name, "xitoy_mashina_nomeri": PLATE, "xitoy_postavshik": zavod, "pekin_list": base.pekin(tonnes)}
		)
		doc.pekin_list[0].part_name = f"P-{zavod}"
		return doc.insert(ignore_permissions=True)

	def test_order_factories(self):
		od = self._two()
		self.assertEqual(self.order2.xitoy_postavshik, self.z1)  # asosiy — birinchisi
		self.assertEqual([r.zavod for r in od.zavodlar], [self.z1, self.z2])
		with self.assertRaises(frappe.ValidationError):
			make_order(kliyent="_T ZV Mijoz", zavodlar=[{"zavod": self.z1}, {"zavod": self.z1}])
		with self.assertRaises(frappe.ValidationError):
			make_order_detail(self.order2.name, xitoy_mashina_nomeri="_T ZV2", zavodlar=[{"zavod": self._zavod("_T Begona Zavod")}])
		single = make_order(kliyent="_T ZV Mijoz 2")  # eski: faqat "Xitoy postavshik"
		self.assertEqual([r.zavod for r in single.zavodlar], [single.xitoy_postavshik])
		self.assertEqual([r.zavod for r in make_order_detail(single.name, xitoy_mashina_nomeri="_T ZV3").zavodlar], [single.xitoy_postavshik])

	def test_pekin_list_per_factory_sums_on_truck(self):
		od = self._two()
		with self.assertRaises(frappe.ValidationError):
			make_declaration(od, base.pekin(5), plate=PLATE)  # zavod tanlanmagan
		d1 = self._decl(od, 5, self.z1)
		self.assertEqual(order_detail_plates(od.name), [PLATE])  # 2-zavod pekin listi hali yo'q
		self._decl(od, 7, self.z2)
		self.assertEqual(order_detail_plates(od.name), [PLATE])  # 2026-12-10: yo'lda — yana qo'shiladi
		frappe.db.set_value("Order Detail Fura", {"parent": od.name, "xitoy_mashina_nomeri": PLATE}, "fura_holati", "Omborda")
		self.assertEqual(order_detail_plates(od.name), [])
		self.assertAlmostEqual(self._row(od.reload()).fakt_tonna, 12)
		with self.assertRaises(frappe.DuplicateEntryError):
			self._decl(od, 1, self.z1)
		frappe.delete_doc("Ichki Deklaratsiya", d1.name, ignore_permissions=True)
		self.assertAlmostEqual(self._row(od.reload()).fakt_tonna, 7)

	def test_export_document_per_pekin_list_on_loading(self):
		patch("logistika.erp_for_logistics.bosqich_xabar._queue").start()
		self.addCleanup(patch.stopall)
		od = self._two()
		d1, d2 = self._decl(od, 5, self.z1), self._decl(od, 7, self.z2)
		self._arrive()
		frappe.get_doc(
			{"doctype": "Truck Dispatch", "hujjat_sanasi": today(), "order": self.order2.name, "mashina_raqami": base.KZ_A, "tonna": 25, "kub": 90}
		).insert(ignore_permissions=True)
		loading = frappe.get_doc({"doctype": "KZ Truck Loading", "sana": today(), "kz_truck": base.KZ_A, "yuklar": pull_for_kz_loading(kz_truck=base.KZ_A)})
		for row in loading.yuklar:
			row.fakt_ortilgan = row.ombor_fakt
		loading.insert(ignore_permissions=True)
		loading.submit()
		docs = {d.ichki_deklaratsiya: d for d in frappe.get_all(XEH, filters={"order": self.order2.name}, fields=["name", "ichki_deklaratsiya", "xitoy_postavshik", "status"])}
		self.assertEqual(set(docs), {d1.name, d2.name})
		self.assertEqual((docs[d1.name].xitoy_postavshik, docs[d2.name].xitoy_postavshik), (self.z1, self.z2))
		self.assertEqual([r.fura for r in frappe.get_doc(XEH, docs[d1.name].name).furalar], [base.KZ_A])
		with self.assertRaises(frappe.DuplicateEntryError):
			frappe.get_doc({"doctype": XEH, "sana": today(), "ichki_deklaratsiya": d1.name}).insert(ignore_permissions=True)
