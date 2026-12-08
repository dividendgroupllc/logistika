"""Order foydasi sahifasi (2026-12-08): har Order — bitta qator: CN furalar, KZ furalar, xarajat
(turlar bo'yicha), sotuv, foyda; ochilganda — hujjatlar. Manba — Order Tannarxi hisoboti."""

import frappe
from frappe.utils import flt

from logistika.erp_for_logistics import order_foydasi
from logistika.erp_for_logistics.tests import test_tannarx as base
from logistika.erp_for_logistics.tests.test_ld_jarayon import ensure_user
from logistika.erp_for_logistics.tests.utils import CNY_RATE

KZ_A, PLATE = base.KZ_A, base.PLATE


class TestOrderFoydasi(base.TestTannarx):
	def _sold(self):
		od = self._od(20, sugurta=1000)
		self._intake([(od, 100)])
		self._loading(od, 100, KZ_A)
		self._deliver(self._transit(KZ_A), summa=1000)
		return od

	def _of_row(self, **filters):
		data = order_foydasi.get_data(**filters)
		return next(r for r in data["orders"] if r["order"] == self.order.name), data

	def test_order_row_has_trucks_costs_sale_and_profit(self):
		self._sold()
		row, _data = self._of_row(order=self.order.name)
		self.assertEqual(row["kliyent"], "_T Tannarx Mijoz")
		self.assertEqual(row["cn_furalar"], [PLATE])
		self.assertEqual(row["kz_furalar"], [KZ_A])
		self.assertAlmostEqual(row["xarajat"]["ichki"], 1000 * CNY_RATE)
		self.assertAlmostEqual(row["jami"], 1000 * CNY_RATE)
		self.assertAlmostEqual(row["sotuv"], 1000)
		self.assertAlmostEqual(row["foyda"], flt(1000 - 1000 * CNY_RATE, 2))
		self.assertEqual(row["holat"], "sotilgan")

	def test_documents_listed_for_expand(self):
		self._sold()
		row, _data = self._of_row(order=self.order.name)
		types = {d["doctype"] for d in row["hujjatlar"]}
		self.assertIn("Sales Invoice", types)
		self.assertTrue(all(d["name"] for d in row["hujjatlar"]))

	def test_unsold_order_has_no_profit(self):
		od = self._od(20, sugurta=1000)
		self._intake([(od, 100)])
		row, _data = self._of_row(order=self.order.name)
		self.assertEqual(row["holat"], "sotilmagan")
		self.assertIsNone(row["foyda"])
		self.assertEqual(row["kz_furalar"], [])

	def _export_sale(self, od, rate=150):
		"""Broker xizmati (eksport hujjati) sotuvi — KZ reys sotuvi emas."""
		from logistika.erp_for_logistics import tannarx

		declaration = frappe.db.get_value("Ichki Deklaratsiya", {"order_detail": od.name})
		item = frappe.db.get_single_value("Logistika Settings", "logistika_xizmat_item")
		si = frappe.get_doc(
			{
				"doctype": "Sales Invoice",
				"company": tannarx.get_company(),
				"customer": self.order.kliyent,
				"currency": "USD",
				"items": [{"item_code": item, "qty": 1, "rate": rate, "uom": "Nos", "conversion_factor": 1, "income_account": frappe.db.get_single_value("Logistika Settings", "daromad_hisobi")}],
				"taxes": [],
			}
		)
		tannarx._ensure_uom(item, "Nos")
		si.insert(ignore_permissions=True)
		si.submit()
		frappe.get_doc({"doctype": "Xitoy Eksport Hujjati", "name": "_T XEH OFY", "order": self.order.name, "ichki_deklaratsiya": declaration, "sales_invoice": si.name}).db_insert()

	def test_broker_sale_alone_is_not_sold(self):  # prod: 85.8 $ broker xizmati "foyda" bo'lib chiqardi
		od = self._od(20, sugurta=1000)
		self._intake([(od, 100)])
		self._loading(od, 100, KZ_A)
		self._transit(KZ_A)
		self._export_sale(od)
		row, data = self._of_row(order=self.order.name)
		self.assertEqual(row["holat"], "sotilmagan")
		self.assertIsNone(row["foyda"])
		self.assertAlmostEqual(row["sotuv"], 150)
		self.assertEqual(data["jami"]["foyda"], 0)
		self.assertNotIn(self.order.name, [r["order"] for r in order_foydasi.get_data(holat="sotilgan")["orders"]])

	def test_partly_sold_when_one_kz_truck_left(self):
		od = self._od(20, sugurta=1000)
		self._intake([(od, 100)])
		self._loading(od, 50, KZ_A)
		self._loading(od, 50, base.KZ_B)
		self._deliver(self._transit(KZ_A), summa=600)
		self._transit(base.KZ_B)
		row, _data = self._of_row(order=self.order.name)
		self.assertEqual(row["holat"], "qisman")
		self.assertIsNotNone(row["foyda"])

	def test_totals(self):
		self._sold()
		_row, data = self._of_row(order=self.order.name)
		self.assertAlmostEqual(data["jami"]["sotuv"], 1000)
		self.assertAlmostEqual(data["jami"]["foyda"], flt(1000 - 1000 * CNY_RATE, 2))
		self.assertEqual(data["jami"]["orderlar"], 1)

	def test_only_report_roles(self):
		frappe.set_user(ensure_user("_t_ofy_zo@example.com", "Zakaz oluvchi"))
		try:
			with self.assertRaises(frappe.PermissionError):
				order_foydasi.get_data()
		finally:
			frappe.set_user("Administrator")

	def test_page_registered(self):
		page = frappe.get_doc("Page", "order-foydasi")
		self.assertEqual({r.role for r in page.roles}, {"System Manager", "Accounts Manager", "Buxgalter yordamchisi"})


# Tannarx testlari o'z modulida ishlaydi — bu yerda faqat yordamchilari kerak.
for _name in dir(base.TestTannarx):
	if _name.startswith("test_"):
		setattr(TestOrderFoydasi, _name, None)
