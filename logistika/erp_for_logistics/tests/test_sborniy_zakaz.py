"""Sborniy zakaz (2026-12-11): Order'da belgi. Order Detail'da faqat logistika kompaniyasi (Supplier), olib kelish
narxi va taxminiy kelish sanasi. Yuk omborga kelganda omborchi "Egasiz yuk" qiladi; keyin xodim (permlevel 1) unga
Order Detail'ni biriktiradi — shu yuk bilan Warehouse Intake yaratiladi (kelgan sanada) va narx logistika
kompaniyasiga qarz bo'lib (Purchase Invoice, aktiv/WIP) yoziladi. Keyin oddiy tartib (KZ ortish ...)."""

from unittest.mock import patch

import frappe
from frappe.utils import add_days, getdate, today

from logistika.erp_for_logistics import egasiz_yuk_biriktirish as eyb
from logistika.erp_for_logistics import ish_stoli, topshiriq
from logistika.erp_for_logistics.tests import test_tannarx as base
from logistika.erp_for_logistics.tests.utils import CNY_RATE, ensure_supplier, ensure_supplier_group, make_order

KOMPANIYA = "_T Sborniy Logistika"
OMBORCHI = "_t_sborniy_omborchi@test.uz"


class TestSborniyZakaz(base.TestTannarx):
	def setUp(self):
		super().setUp()
		patch.object(topshiriq, "enqueue_create_notification").start()
		self.company = ensure_supplier(KOMPANIYA, ensure_supplier_group("_T Logistika kompaniyalari"))
		self.sb_order = make_order(kliyent="_T Sborniy Mijoz", sborniy_zakaz=1)

	def tearDown(self):
		patch.stopall()
		frappe.set_user("Administrator")
		super().tearDown()

	def sb_od(self, narx=500, order=None, sana=None, **kw):
		row = {"xitoy_haydovchi": self.company, "xitoy_fura_summasi": narx, "kelish_sanasi": add_days(sana or today(), 7)}
		row.update(kw)
		data = {"doctype": "Order Detail", "order": (order or self.sb_order).name, "ombor": self.ombor, "furalar": [row]}
		if sana:
			data["sana"] = sana
		return frappe.get_doc(data).insert(ignore_permissions=True)

	def ey(self, sana=None, rows=((10, 2), (5, 1))):
		return frappe.get_doc(
			{
				"doctype": "Egasiz Yuk",
				"sana": sana or today(),
				"ombor": self.ombor,
				"yuklar": [{"mahsulot": f"Yuk {i}", "soni": soni, "tonna": tonna} for i, (soni, tonna) in enumerate(rows)],
			}
		).insert(ignore_permissions=True)

	def attach(self, ey, od):
		eyb.biriktirish(ey.name, od.name)
		return ey.reload()

	# ---------- Order / Order Detail ----------
	def test_od_needs_only_company_price_and_eta(self):
		od = self.sb_od()
		row = od.furalar[0]
		self.assertEqual(row.xitoy_mashina_nomeri, od.name)  # o'z raqami — boshqa Order Detail bilan aralashmaydi
		self.assertEqual(row.xitoy_haydovchi, self.company)  # haydovchilar guruhidan bo'lishi shart emas

	def test_od_has_single_company_row(self):
		with self.assertRaises(frappe.ValidationError):
			frappe.get_doc(
				{
					"doctype": "Order Detail",
					"order": self.sb_order.name,
					"ombor": self.ombor,
					"furalar": [{"xitoy_haydovchi": self.company, "xitoy_fura_summasi": 1}, {"xitoy_haydovchi": self.driver}],
				}
			).insert(ignore_permissions=True)

	def test_regular_order_still_needs_driver_group(self):
		with self.assertRaises(frappe.ValidationError):
			self._od(20, xitoy_haydovchi=self.company)

	def test_factory_and_sborniy_exclusive(self):
		with self.assertRaises(frappe.ValidationError):
			make_order(kliyent="_T Sborniy Mijoz", sborniy_zakaz=1, zavod_yetkazadi=1)

	def test_not_in_china_truck_lists(self):
		od = self.sb_od()
		self.assertNotIn(od.name, [t.od for t in ish_stoli._open_trucks()])

	# ---------- Egasiz yuk'ka biriktirish ----------
	def test_attach_creates_intake_and_debt(self):
		od = self.sb_od(narx=500)
		ey = self.attach(self.ey(), od)
		self.assertEqual((ey.order_detail, ey.order, ey.holat), (od.name, self.sb_order.name, "Egasi aniqlandi"))
		wi = frappe.get_doc("Warehouse Intake", ey.warehouse_intake)
		self.assertEqual((wi.docstatus, wi.fura, wi.ombor), (1, od.name, self.ombor))
		self.assertEqual([(r.order, r.part_name, r.fakt_qty, r.net_weight) for r in wi.items], [(od.name, "Yuk 0", 10, 2000), (od.name, "Yuk 1", 5, 1000)])
		row = base.fura(od.reload())
		self.assertEqual(getdate(row.fakt_kelish_sanasi), getdate(today()))
		pi = frappe.get_doc("Purchase Invoice", row.fura_pi)
		self.assertEqual((pi.docstatus, pi.supplier), (1, self.company))
		self.assertEqual(pi.items[0].expense_account, self.acc.wip_ichki_hisobi)  # aktivga — tannarxga sotuvda
		self.assertAlmostEqual(pi.base_grand_total, 500 * CNY_RATE, places=2)

	def test_debt_dated_at_arrival(self):
		start = add_days(today(), -5)
		order = make_order(kliyent="_T Sborniy Mijoz", sborniy_zakaz=1, zakaz_sanasi=start)
		od = self.sb_od(order=order, sana=start)
		ey = self.attach(self.ey(sana=add_days(today(), -2)), od)
		wi = frappe.get_doc("Warehouse Intake", ey.warehouse_intake)
		self.assertEqual(getdate(wi.sana), getdate(add_days(today(), -2)))
		pi = base.fura(od.reload()).fura_pi
		self.assertEqual(getdate(frappe.db.get_value("Purchase Invoice", pi, "posting_date")), getdate(add_days(today(), -2)))

	def test_photos_go_to_intake(self):
		ey = self.ey()
		frappe.db.set_value("Egasiz Yuk Qator", ey.yuklar[0].name, "rasm", "/private/files/_t_sb.png")
		ey = self.attach(ey.reload(), self.sb_od())
		wi = frappe.get_doc("Warehouse Intake", ey.warehouse_intake)
		self.assertEqual([(r.bosqich, r.rasm) for r in wi.rasmlar], [("Yuk kelgan", "/private/files/_t_sb.png")])

	def test_only_sborniy_order_detail(self):
		od = self._od(20)
		with self.assertRaises(frappe.ValidationError):
			self.attach(self.ey(), od)

	def test_attach_twice_rejected(self):
		od = self.sb_od()
		ey = self.attach(self.ey(), od)
		with self.assertRaises(frappe.ValidationError):
			self.attach(ey, self.sb_od(order=make_order(kliyent="_T Sborniy Mijoz", sborniy_zakaz=1)))
		with self.assertRaises(frappe.ValidationError):  # Order Detail'ning yuki allaqachon kelgan
			self.attach(self.ey(), od)

	def test_omborchi_cannot_attach(self):
		from logistika.erp_for_logistics.tests.test_ortish_pekin import ensure_user

		ey, od = self.ey(), self.sb_od()
		frappe.set_user(ensure_user(OMBORCHI, "Omborchi"))
		with self.assertRaises(frappe.PermissionError):
			eyb.biriktirish(ey.name, od.name)

	def test_intake_cancel_frees_egasiz_yuk(self):
		od = self.sb_od()
		ey = self.attach(self.ey(), od)
		pi = base.fura(od.reload()).fura_pi
		frappe.get_doc("Warehouse Intake", ey.warehouse_intake).cancel()
		ey.reload()
		self.assertFalse(ey.warehouse_intake)
		self.assertFalse(ey.order_detail)
		self.assertEqual(frappe.db.get_value("Purchase Invoice", pi, "docstatus"), 2)
		self.attach(ey, od)  # qaytadan biriktiriladi
		self.assertTrue(ey.reload().warehouse_intake)

	def test_search_offers_open_sborniy_order_details(self):
		od = self.sb_od()
		regular = self._od(20)
		found = [r[0] for r in eyb.sborniy_order_details("Order Detail", "", "name", 0, 50, {})]
		self.assertIn(od.name, found)
		self.assertNotIn(regular.name, found)
		self.attach(self.ey(), od)
		self.assertNotIn(od.name, [r[0] for r in eyb.sborniy_order_details("Order Detail", "", "name", 0, 50, {})])

	def test_forms(self):
		path = lambda *p: frappe.get_app_path("logistika", "erp_for_logistics", "doctype", *p)  # noqa: E731
		self.assertIn("sborniy_zakaz", open(path("order_detail", "order_detail.js")).read())
		self.assertIn("egasiz_yuk_biriktirish.biriktirish", open(path("egasiz_yuk", "egasiz_yuk.js")).read())


# TestTannarx'ning o'z testlari shu yerda qayta ishlamasin.
for _name in [n for n in dir(base.TestTannarx) if n.startswith("test_")]:
	if _name not in vars(TestSborniyZakaz):
		setattr(TestSborniyZakaz, _name, None)
