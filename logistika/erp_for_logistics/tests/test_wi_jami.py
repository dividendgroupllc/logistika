"""Warehouse Intake (2026-12-02): tushirilgan yukning jadval bo'yicha jami tonna va kubi — har qator
pekin list vazni/hajmidan fakt soniga mutanosib (kamomad bo'lsa faqat kelgani)."""

from logistika.testing import LogistikaTestCase as FrappeTestCase

from logistika.erp_for_logistics.tests import test_tannarx as base


class TestWiJami(FrappeTestCase):
	setUp, tearDown = base.TestTannarx.setUp, base.TestTannarx.tearDown
	_od, _intake, _row = base.TestTannarx._od, base.TestTannarx._intake, base.TestTannarx._row

	def test_totals_follow_actual_quantity(self):
		od_a, od_b = self._od(10), self._od(6, xitoy_mashina_nomeri=base.PLATE)
		doc = self._intake([(od_a, 100), (od_b, 50)], submit=False)  # B: yarmi keldi
		self.assertAlmostEqual(doc.jami_tonna, 13)  # 10 + 6/2
		self.assertAlmostEqual(doc.jami_kub, 39)  # 30 + 18/2
		doc.items[0].fakt_qty = 80
		doc.save(ignore_permissions=True)
		self.assertAlmostEqual(doc.jami_tonna, 11)
		self.assertAlmostEqual(doc.jami_kub, 33)
