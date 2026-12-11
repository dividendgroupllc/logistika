"""Zavod o'zi olib keladi — narxi (2026-12-11): Order'da "Zavod omborgacha o'zi yetkazadi" belgilansa, tagida "Zavod necha
pulga olib keladi" (summa + valyuta) yoziladi. Yuk omborga kelganda (birinchi qabul tasdiqlanganda) shu summa furaga
emas, zavodning o'ziga qarz bo'ladi: zavod (Customer) nomidagi Supplier'ga Purchase Invoice, kelgan sanada, aktivga (WIP)."""

import frappe
from frappe.utils import add_days, getdate, today

from logistika.erp_for_logistics import omborchi, tannarx
from logistika.erp_for_logistics.tests import test_tannarx as base
from logistika.erp_for_logistics.tests.utils import CNY_RATE, make_order

MIJOZ = "_T ZN Mijoz"


class TestZavodNarxi(base.TestTannarx):
	def setUp(self):
		super().setUp()
		self.zy = self.zy_order()
		self.zavod = self.zy.xitoy_postavshik

	def zy_order(self, summa=800, **kw):
		return make_order(kliyent=MIJOZ, zavod_yetkazadi=1, zavod_yetkazish_summasi=summa, **kw)

	def arrive(self, order=None, fura="粤ZN001", sana=None, joy=10):
		order = order or self.zy
		wi = frappe.get_doc("Warehouse Intake", omborchi.start_factory_intake(order.name, fura, self.ombor))
		wi.items[0].fakt_qty = joy
		wi.kirish_vazni, wi.chiqish_vazni = 30, 12
		if sana:  # omborchi qabulni kechroq kiritdi: fura o'sha kuni kelgan
			for row in frappe.get_doc("Order Detail", wi.items[0].order).furalar:
				if row.xitoy_mashina_nomeri == fura:
					frappe.db.set_value(row.doctype, row.name, {"zavoddan_chiqish_sanasi": sana, "fakt_chiqish_sanasi": sana})
			wi.sana = sana
		wi.save(ignore_permissions=True)
		wi.submit()
		return wi

	def debts(self, order=None):
		return frappe.get_all(
			"Purchase Invoice",
			filters={"bill_no": (order or self.zy).name, "docstatus": 1},
			fields=["name", "supplier", "posting_date", "base_grand_total", "currency"],
		)

	def test_no_debt_before_arrival(self):
		omborchi.start_factory_intake(self.zy.name, "粤ZN001", self.ombor)  # qoralama — hali kelmagan
		self.assertEqual(self.debts(), [])

	def test_debt_to_factory_itself_after_arrival(self):
		wi = self.arrive()
		[pi] = self.debts()
		self.assertEqual(pi.supplier, tannarx.zavod_supplier(self.zavod))
		self.assertEqual(frappe.db.get_value("Supplier", pi.supplier, "supplier_name"), frappe.db.get_value("Customer", self.zavod, "customer_name"))
		self.assertAlmostEqual(pi.base_grand_total, 800 * CNY_RATE, places=2)
		self.assertEqual(getdate(pi.posting_date), getdate(wi.sana))
		item = frappe.get_all("Purchase Invoice Item", filters={"parent": pi.name}, fields=["expense_account", "order_detail"])[0]
		self.assertEqual(item.expense_account, self.acc.wip_ichki_hisobi)  # aktivga — sotuvda tannarxga
		od = wi.items[0].order
		self.assertEqual(item.order_detail, od)
		# furaga emas: Order Detail'ning fura qatorida PI yo'q
		self.assertFalse(any(r.fura_pi for r in frappe.get_doc("Order Detail", od).furalar))
		self.assertIn("Purchase Invoice", [r.voucher_type for r in self._rows(od)])

	def test_debt_dated_at_arrival(self):
		order = self.zy_order(zakaz_sanasi=add_days(today(), -5))
		self.arrive(order, sana=add_days(today(), -2))
		self.assertEqual(getdate(self.debts(order)[0].posting_date), getdate(add_days(today(), -2)))

	def test_second_truck_does_not_double_debt(self):
		self.arrive()
		self.arrive(fura="粤ZN002")
		self.assertEqual(len(self.debts()), 1)

	def test_cancelled_arrival_reverses_debt(self):
		wi = self.arrive()
		wi.cancel()
		self.assertEqual(self.debts(), [])
		self.arrive(fura="粤ZN003")
		self.assertEqual(len(self.debts()), 1)

	def test_no_amount_no_debt(self):
		order = self.zy_order(summa=0)
		self.arrive(order)
		self.assertEqual(self.debts(order), [])

	def test_amount_locked_after_debt(self):
		self.arrive()
		order = frappe.get_doc("Order", self.zy.name)
		order.zavod_yetkazish_summasi = 900
		with self.assertRaises(frappe.ValidationError):
			order.save(ignore_permissions=True)

	def test_amount_editable_before_arrival(self):
		order = frappe.get_doc("Order", self.zy.name)
		order.zavod_yetkazish_summasi = 900
		order.save(ignore_permissions=True)
		self.arrive()
		self.assertAlmostEqual(self.debts()[0].base_grand_total, 900 * CNY_RATE, places=2)

	def test_factory_supplier_created_once(self):
		first = tannarx.zavod_supplier(self.zavod)
		self.assertEqual(tannarx.zavod_supplier(self.zavod), first)
		self.assertEqual(frappe.db.get_value("Supplier", first, "supplier_group"), tannarx.ZAVOD_SUPPLIER_GROUP)

	def test_order_form_has_price_under_flag(self):
		meta = frappe.get_meta("Order")
		fields = [f.fieldname for f in meta.fields]
		self.assertEqual(fields.index("zavod_yetkazish_summasi"), fields.index("zavod_yetkazadi") + 1)
		for name in ("zavod_yetkazish_summasi", "zavod_yetkazish_valyuta"):
			df = meta.get_field(name)
			self.assertEqual(df.depends_on, "eval:doc.zavod_yetkazadi", name)
			self.assertTrue(df.allow_on_submit, name)
		self.assertEqual(meta.get_field("zavod_yetkazish_valyuta").default, "CNY")


# TestTannarx testlari shu yerda qayta ishlamasin.
for _name in [n for n in dir(base.TestTannarx) if n.startswith("test_")]:
	if _name not in vars(TestZavodNarxi):
		setattr(TestZavodNarxi, _name, None)
