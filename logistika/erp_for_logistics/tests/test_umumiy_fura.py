# Umumiy Xitoy furasi (2026-12-01): bitta furada bir nechta mijoz yuki — summa va sug'urta
# butun fura uchun, tannarxga pekin list ulushi bo'yicha.

import frappe
from logistika.testing import LogistikaTestCase as FrappeTestCase
from frappe.utils import flt

from logistika.erp_for_logistics.doctype.order_detail.order_detail import get_open_trucks
from logistika.erp_for_logistics.doctype.order_detail.test_order_detail import fura
from logistika.erp_for_logistics.tests import test_tannarx as tt
from logistika.erp_for_logistics.tests.utils import CNY_RATE, make_order

ICHKI = "Ichki logistika"


class TestUmumiyFura(FrappeTestCase):
	# TestTannarx'ning sozlamasi va yordamchilari (uning testlari bu yerda qayta ishlamasin).
	setUp, tearDown = tt.TestTannarx.setUp, tt.TestTannarx.tearDown
	_od, _rows, _row, _intake = tt.TestTannarx._od, tt.TestTannarx._rows, tt.TestTannarx._row, tt.TestTannarx._intake

	def _arrived(self, *ods):
		"""Fura omborga keldi — sug'urta va konteyner shundan keyin yoziladi (2026-12-04)."""
		from logistika.erp_for_logistics import furalar

		furalar.mark_arrived([od.name for od in ods], tt.PLATE, frappe.utils.today())
		return [od.reload() for od in ods]

	def _shared(self, summa=0, sugurta=0, t1=20, t2=10, arrive=True):
		od1 = self._od(t1, xitoy_fura_summasi=summa, sugurta=sugurta, mahsulot_nomi="Radiator")
		od2 = self._od(t2, order=make_order(kliyent="_T Umumiy Mijoz 2"), mahsulot_nomi="Kabel")
		return tuple(self._arrived(od1, od2)) if arrive else (od1.reload(), od2.reload())

	def _insurance(self, od):
		return flt(sum(r.summa for r in self._rows(od.name, kategoriya=ICHKI, xarajat_hisob=self.acc.sugurta_xarajat_hisobi)), 2)

	def test_joining_row_takes_truck_costs_and_trip(self):
		od1, od2 = self._shared(summa=1500, sugurta=600)
		self.assertTrue(fura(od1).reys)
		self.assertEqual(fura(od2).reys, fura(od1).reys)
		self.assertEqual((fura(od2).xitoy_fura_summasi, fura(od2).sugurta), (1500, 600))

	def test_container_shared_like_insurance(self):
		od1 = self._od(20, container=1, container_raqami="TGHU1234567", konteyner_summasi=300, mahsulot_nomi="Radiator")
		od2 = self._od(10, order=make_order(kliyent="_T Umumiy Mijoz 2"), mahsulot_nomi="Kabel").reload()
		od1, od2 = self._arrived(od1, od2)
		row = fura(od2)
		self.assertEqual((row.container, row.container_raqami, row.konteyner_summasi), (1, "TGHU1234567", 300))
		container = lambda od: flt(sum(r.summa for r in self._rows(od.name, kategoriya=ICHKI, xarajat_hisob=self.acc.fura_xarajat_hisobi)), 2)
		self.assertAlmostEqual(container(od1), 200 * CNY_RATE)
		self.assertAlmostEqual(container(od2), 100 * CNY_RATE)

	def test_container_supplier_shared_on_trip(self):
		from logistika.erp_for_logistics.tests.utils import ensure_supplier, ensure_supplier_group

		group = ensure_supplier_group("_T Konteynerchilar")
		first, second = ensure_supplier("_T Konteynerchi A", group), ensure_supplier("_T Konteynerchi B", group)
		od1 = self._od(20, container=1, konteyner_summasi=300, konteyner_kontragenti=first, mahsulot_nomi="Radiator")
		od2 = self._od(10, order=make_order(kliyent="_T Umumiy Mijoz 2"), mahsulot_nomi="Kabel").reload()
		self.assertEqual(fura(od2).konteyner_kontragenti, first)  # qo'shilganda oladi
		fura(od2).konteyner_kontragenti = second
		od2.save()
		self.assertEqual(fura(od1.reload()).konteyner_kontragenti, second)  # o'zgarsa — hammaga

	def test_separate_trucks_have_separate_trips(self):
		od1 = self._od(20, sugurta=600)
		od2 = self._od(10, order=make_order(kliyent="_T Umumiy Mijoz 2"), xitoy_mashina_nomeri="粤B99999")
		self.assertNotEqual(fura(od1.reload()).reys, fura(od2.reload()).reys)
		self.assertEqual(fura(od2).sugurta, 0)

	def test_insurance_split_by_pekin_tonnage(self):
		od1, od2 = self._shared(sugurta=600)
		self.assertAlmostEqual(self._insurance(od1), 400 * CNY_RATE)
		self.assertAlmostEqual(self._insurance(od2), 200 * CNY_RATE)

	def test_change_on_one_order_detail_updates_whole_truck(self):
		od1, od2 = self._shared(sugurta=600)
		fura(od2).sugurta = 900
		od2.save()
		self.assertEqual(fura(od1.reload()).sugurta, 900)
		self.assertAlmostEqual(self._insurance(od1), 600 * CNY_RATE)
		self.assertAlmostEqual(self._insurance(od2), 300 * CNY_RATE)

	def test_pekin_list_change_resplits_insurance(self):
		od1, od2 = self._shared(sugurta=600)
		decl = frappe.get_doc("Ichki Deklaratsiya", fura(od2).ichki_deklaratsiya)
		decl.pekin_list = []
		for row in tt.pekin(20):
			decl.append("pekin_list", row)
		decl.save(ignore_permissions=True)
		self.assertAlmostEqual(self._insurance(od1), 300 * CNY_RATE)
		self.assertAlmostEqual(self._insurance(od2), 300 * CNY_RATE)

	def test_deleting_one_order_detail_gives_full_cost_to_other(self):
		od1, od2 = self._shared(sugurta=600)
		frappe.delete_doc("Ichki Deklaratsiya", fura(od2).ichki_deklaratsiya, ignore_permissions=True)
		frappe.delete_doc("Order Detail", od2.name, ignore_permissions=True)
		self.assertAlmostEqual(self._insurance(od1), 600 * CNY_RATE)

	def test_fura_pi_split_by_pekin_after_intake(self):
		od1, od2 = self._shared(summa=1500, arrive=False)  # qabul o'zi "keldi" qiladi
		self._intake([(od1, 100), (od2, 100)])
		pi1 = frappe.get_doc("Purchase Invoice", fura(od1.reload()).fura_pi)
		pi2 = frappe.get_doc("Purchase Invoice", fura(od2.reload()).fura_pi)
		self.assertAlmostEqual(pi1.base_grand_total, 1000 * CNY_RATE)
		self.assertAlmostEqual(pi2.base_grand_total, 500 * CNY_RATE)
		self.assertEqual(pi1.supplier, self.driver)

	def test_fura_sum_locked_after_purchase_invoice(self):
		od1, od2 = self._shared(summa=1500, arrive=False)  # qabul o'zi "keldi" qiladi
		self._intake([(od1, 100), (od2, 100)])
		od2.reload()
		fura(od2).xitoy_fura_summasi = 2000
		with self.assertRaises(frappe.ValidationError):
			od2.save()

	def test_other_currency_cannot_appear(self):
		# 2026-12-06: Xitoy fura summalari har doim CNY — umumiy furada valyuta farqi bo'lmaydi.
		od1, od2 = self._shared(sugurta=600)
		od2.valyuta = "USD"
		fura(od2).sugurta = 700
		od2.save()
		self.assertEqual({od1.reload().valyuta, od2.reload().valyuta}, {"CNY"})

	def test_open_truck_offers_costs_and_products(self):
		od1 = self._od(10, xitoy_fura_summasi=1500, sugurta=600, mahsulot_nomi="Radiator", truck_type=self._truck_type())
		frappe.db.set_value("Order Detail Fura", fura(od1).name, "ichki_logistika_kompaniyasi", "Horgos Trans")
		truck = next(t for t in get_open_trucks() if t["fura"] == tt.PLATE)
		self.assertEqual(
			(truck["xitoy_fura_summasi"], truck["sugurta"], truck["reys"], truck["ichki_logistika_kompaniyasi"], truck["mahsulotlar"]),
			(1500, 600, fura(od1.reload()).reys, "Horgos Trans", ["Radiator"]),
		)

	def _truck_type(self):
		from logistika.erp_for_logistics.tests.utils import ensure_truck_type

		return ensure_truck_type()
