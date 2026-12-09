"""Yuk tannarxi sahifasi (2026-12-09): har Order — bitta qator, xarajat aniq turlar bo'yicha
(CN fura, CN sug'urta, ombor tushirish, ombor ortish, hujjatlar, KZ fura, KZ sug'urta, boshqa),
jami va 1 tonna narxi — USD'da. Manba — Tannarx Harakati jurnali (Kirim + Xarajat)."""

from unittest.mock import patch

import frappe
from frappe.utils import flt, today

from logistika.erp_for_logistics import yuk_tannarxi
from logistika.erp_for_logistics.tests import test_tannarx as base
from logistika.erp_for_logistics.tests.test_ld_jarayon import ensure_user
from logistika.erp_for_logistics.tests.utils import CNY_RATE, ensure_supplier, ensure_supplier_group

KZ_A = base.KZ_A


class TestYukTannarxi(base.TestTannarx):
	def setUp(self):
		super().setUp()
		self.insurer = ensure_supplier("_T Sugurta Kompaniyasi", ensure_supplier_group("_T Sugurta"))
		frappe.db.set_single_value("Logistika Settings", "sugurta_kontragenti", self.insurer)
		frappe.clear_document_cache("Logistika Settings", "Logistika Settings")

	def _full_trip(self):
		od = self._od(20, sugurta=1000, xitoy_fura_summasi=1400)
		self._intake([(od, 100)], costs=300)
		self._loading(od.reload(), 100, KZ_A, costs=200)
		kzt = self._transit(KZ_A, oldindan_tolov=500, sugurta_summa=50)
		kzt.fakt_yetib_borgan = today()
		kzt.save()
		return od

	def _order_row(self, **filters):
		data = yuk_tannarxi.get_data(**filters)
		return next(r for r in data["orders"] if r["order"] == self.order.name), data

	def test_costs_split_into_columns_in_usd(self):
		od = self._full_trip()
		row, data = self._order_row(order=self.order.name)
		x = row["xarajat"]
		self.assertEqual(data["valyuta"], "USD")
		self.assertAlmostEqual(x["cn_fura"], 1400 * CNY_RATE, 2)
		self.assertAlmostEqual(x["cn_sugurta"], 1000 * CNY_RATE, 2)
		self.assertAlmostEqual(x["tushirish"], self._sum(od.name, "Yuk tushirib olish"), 2)
		self.assertAlmostEqual(x["ortish"], self._sum(od.name, "Yuk ortish"), 2)
		self.assertGreater(x["tushirish"], 0)
		self.assertGreater(x["ortish"], 0)
		self.assertAlmostEqual(x["kz_fura"], 500, 2)
		self.assertAlmostEqual(x["kz_sugurta"], 50, 2)
		self.assertAlmostEqual(row["jami"], flt(sum(x.values()), 2), 2)
		self.assertAlmostEqual(row["tonna"], 20, 3)
		self.assertAlmostEqual(row["tonna_narxi"], flt(row["jami"] / 20, 2), 2)
		self.assertAlmostEqual(data["jami"]["jami"], row["jami"], 2)

	def test_delivery_does_not_double_count(self):
		"""Yetkazilgach tannarx aktivdan xarajatga o'tadi (Chiqim) — sahifada ikki marta sanalmaydi."""
		od = self._od(20, sugurta=1000)
		self._intake([(od, 100)])
		self._loading(od.reload(), 100, KZ_A)
		before = self._order_row(order=self.order.name)[0]["jami"]
		self._deliver(self._transit(KZ_A), summa=1000)
		self.assertAlmostEqual(self._order_row(order=self.order.name)[0]["jami"], before, 2)

	def test_rows_per_cargo_and_documents_for_expand(self):
		od = self._full_trip()
		row, _data = self._order_row(order=self.order.name)
		self.assertEqual(row["cn_furalar"], [base.PLATE])
		self.assertEqual(row["kz_furalar"], [KZ_A])
		self.assertEqual([y["order_detail"] for y in row["yuklar"]], [od.name])
		self.assertAlmostEqual(row["yuklar"][0]["jami"], row["jami"], 2)
		by_doc = {(d["doctype"], d["ustun"]) for d in row["hujjatlar"]}
		self.assertIn(("Warehouse Intake", "tushirish"), by_doc)
		self.assertIn(("KZ Truck Loading", "ortish"), by_doc)

	def test_converted_to_usd_when_company_currency_differs(self):
		od = self._od(20, sugurta=1000)
		self._intake([(od, 100)])
		usd = self._order_row(order=self.order.name)[0]["jami"]
		with patch.object(yuk_tannarxi, "_company_currency", return_value="CNY"), patch.object(yuk_tannarxi, "_rate", return_value=0.5):
			self.assertAlmostEqual(self._order_row(order=self.order.name)[0]["jami"], flt(usd * 0.5, 2), 2)

	def test_only_finance_roles(self):
		user = ensure_user("_t_yt_omborchi@example.com", "Omborchi")
		frappe.set_user(user)
		try:
			with self.assertRaises(frappe.PermissionError):
				yuk_tannarxi.get_data()
		finally:
			frappe.set_user("Administrator")


# TestTannarx'ning o'z testlari shu yerda qayta ishlamasin — faqat yordamchilari kerak.
for _name in [n for n in dir(base.TestTannarx) if n.startswith("test_")]:
	if _name not in vars(TestYukTannarxi):
		setattr(TestYukTannarxi, _name, None)
