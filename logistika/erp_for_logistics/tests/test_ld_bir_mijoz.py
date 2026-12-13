"""Bitta mijoz + bitta KZ fura = bitta LD (2026-12-12, prod 511BYY02: Ulugbek Jihozvent-1 va -2 bitta
furada — ikkita LD ochilgan edi). Spec: docs/superpowers/specs/2026-12-12-ld-bir-mijoz-bir-fura-design.md"""

from unittest.mock import patch

import frappe
from logistika.testing import LogistikaTestCase as FrappeTestCase
from frappe.utils import today

from logistika.erp_for_logistics import ld_order, order_ochirish, peregruz_pdf, tannarx
from logistika.erp_for_logistics.ombor_ledger import pull_for_kz_loading
from logistika.erp_for_logistics.tests import test_tannarx as base
from logistika.erp_for_logistics.tests.utils import make_order

LD = "Logistic Documentation"
KZ = base.KZ_A
PA, PB = "_T BM1", "_T BM2"


class TestLdBirMijoz(FrappeTestCase):
	setUp, tearDown = base.TestTannarx.setUp, base.TestTannarx.tearDown
	_od, _intake, _row, _rows, _sum = (base.TestTannarx._od, base.TestTannarx._intake, base.TestTannarx._row, base.TestTannarx._rows, base.TestTannarx._sum)
	_broker_supplier = base.TestTannarx._broker_supplier

	def _setup(self, kliyent=None, **order_b):
		patch("logistika.erp_for_logistics.bosqich_xabar._queue").start()
		self.addCleanup(patch.stopall)
		self.order_b = make_order(kliyent=kliyent or self.order.kliyent, **order_b)
		self.od_a = self._od(10, xitoy_mashina_nomeri=PA)
		self.od_b = self._od(8, order=self.order_b, xitoy_mashina_nomeri=PB)
		for order in (self.order, self.order_b):
			frappe.get_doc(
				{"doctype": "Truck Dispatch", "hujjat_sanasi": today(), "order": order.name, "mashina_raqami": KZ, "tonna": 25, "kub": 90}
			).insert(ignore_permissions=True)
		self._intake([(self.od_a, 100)], plate=PA)
		self._intake([(self.od_b, 100)], plate=PB)

	def _loading(self):
		doc = frappe.get_doc({"doctype": "KZ Truck Loading", "sana": today(), "kz_truck": KZ, "yuklar": pull_for_kz_loading(kz_truck=KZ)})
		for row in doc.yuklar:
			row.fakt_ortilgan = row.ombor_fakt
		doc.insert(ignore_permissions=True)
		doc.submit()
		return doc

	def _lds(self):
		return frappe.get_all(LD, filters={"kz_truck": KZ}, pluck="name", order_by="creation asc")

	def _shared_ld(self):
		self._setup()
		self._loading()
		names = self._lds()
		self.assertEqual(len(names), 1)
		return frappe.get_doc(LD, names[0])

	def test_same_client_orders_share_one_ld(self):
		ld = self._shared_ld()
		self.assertEqual(ld.order, self.order.name)
		self.assertEqual(ld_order.orders_of(ld), [self.order.name, self.order_b.name])
		self.assertEqual(ld.orderlar, f"{self.order.name}, {self.order_b.name}")
		self.assertEqual(ld_order.names(self.order_b.name, KZ), [ld.name])
		self.assertEqual(ld_order.names(self.order.name, KZ), [ld.name])

	def test_other_client_keeps_own_ld(self):
		self._setup(kliyent="_T BM Boshqa Mijoz")
		self._loading()
		self.assertEqual(len(self._lds()), 2)

	def test_different_document_flags_keep_own_ld(self):
		self._setup(ed_cmr_bizda=0)
		self._loading()
		self.assertEqual(len(self._lds()), 2)

	def test_existing_ld_takes_later_order(self):
		self._setup()
		first = frappe.get_doc({"doctype": LD, "order": self.order.name, "kz_truck": KZ}).insert(ignore_permissions=True)
		self._loading()
		self.assertEqual(self._lds(), [first.name])
		self.assertEqual(ld_order.orders_of(first.reload()), [self.order.name, self.order_b.name])

	def test_ld_sees_both_orders_cargo(self):
		ld = self._shared_ld()
		rows = peregruz_pdf.loaded_rows(ld_order.orders_of(ld), KZ)
		self.assertEqual({r["order_detail"] for r in rows}, {self.od_a.name, self.od_b.name})
		measures = tannarx.kz_transit_order_details(ld)
		self.assertEqual({od: round(m[0], 3) for od, m in measures.items()}, {self.od_a.name: 10, self.od_b.name: 8})

	def test_fee_split_by_tonnage(self):
		ld = self._shared_ld()
		ld.kontragent = self._broker_supplier()
		ld.valyuta = "USD"
		ld.append("xarajatlar", {"harajat_turi": self.acc.dokument_leaf, "summa": 180})
		ld.save(ignore_permissions=True)
		self.assertAlmostEqual(self._sum(self.od_a.name, "Dokument"), 100)
		self.assertAlmostEqual(self._sum(self.od_b.name, "Dokument"), 80)

	def test_second_ld_for_shared_order_blocked(self):
		self._shared_ld()
		with self.assertRaises(frappe.ValidationError):
			frappe.get_doc({"doctype": LD, "order": self.order_b.name, "kz_truck": KZ}).insert(ignore_permissions=True)

	def test_primary_order_locked_when_shared(self):
		ld = self._shared_ld()
		ld.order = self.order_b.name
		with self.assertRaises(frappe.ValidationError):
			ld.save(ignore_permissions=True)

	def test_orderlar_not_edited_by_hand(self):
		ld = self._shared_ld()
		ld.orderlar = self.order.name
		with self.assertRaises(frappe.ValidationError):
			ld.save(ignore_permissions=True)

	def test_order_lookups_find_shared_ld(self):
		from logistika.erp_for_logistics import order_tarixi

		ld = self._shared_ld()
		self.assertIn(ld.name, order_tarixi.related_documents(self.order_b.name).get(LD) or [])
		resync = patch.object(tannarx, "sync_ld_costs").start()
		tannarx.resync_ld_costs(self.order_b.name, KZ)
		self.assertEqual([c.args[0].name for c in resync.call_args_list], [ld.name])

	def test_order_with_shared_ld_not_deleted(self):
		ld = self._shared_ld()
		info = order_ochirish._collect(self.order_b.name)
		self.assertIn(ld.name, info["documents"].get(LD, ()))
		self.assertTrue(any(ld.name in b for b in info["blockers"]), info["blockers"])

	def test_patch_merges_separate_lds(self):
		from logistika.patches.v1_1 import ld_bir_mijoz

		self._setup()
		a = frappe.get_doc({"doctype": LD, "order": self.order.name, "kz_truck": KZ}).insert(ignore_permissions=True)
		b = frappe.get_doc({"doctype": LD, "order": self.order_b.name, "kz_truck": KZ}).insert(ignore_permissions=True)
		ld_bir_mijoz.execute()
		self.assertEqual(self._lds(), [a.name])
		self.assertFalse(frappe.db.exists(LD, b.name))
		self.assertEqual(ld_order.orders_of(a.reload()), [self.order.name, self.order_b.name])

	def test_patch_keeps_ld_with_work(self):
		from logistika.patches.v1_1 import ld_bir_mijoz

		self._setup()
		frappe.get_doc({"doctype": LD, "order": self.order.name, "kz_truck": KZ}).insert(ignore_permissions=True)
		b = frappe.get_doc({"doctype": LD, "order": self.order_b.name, "kz_truck": KZ}).insert(ignore_permissions=True)
		frappe.db.set_value(LD, b.name, "peregruz_hujjat", "/private/files/_t_peregruz.pdf")
		ld_bir_mijoz.execute()
		self.assertEqual(len(self._lds()), 2)
