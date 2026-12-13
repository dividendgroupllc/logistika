"""Zavod omborgacha o'zi yetkazadi (2026-12-09): Order'da belgi — Xitoy logistikasi Order Detail
ochmaydi; omborchi "Zavod olib kelgan yuk"da Order va fura raqamini tanlaydi — tizim Order Detail'ni
(shu fura qatori bilan) o'zi ochadi va qabul qoralamasini beradi. Pekin list yo'q: reja = fakt joy,
tonna — tarozidan (kirish − chiqish)."""

import frappe
from logistika.testing import LogistikaTestCase as FrappeTestCase

from logistika.erp_for_logistics import omborchi
from logistika.erp_for_logistics.tests.test_ld_jarayon import ensure_user
from logistika.erp_for_logistics.tests.utils import ensure_ombor, make_order, setup_logistika_settings

OM = "Omborchi"


class TestZavodYetkazadi(FrappeTestCase):
	def setUp(self):
		frappe.db.savepoint("zy")
		setup_logistika_settings()
		self.ombor = ensure_ombor()
		self.order = make_order(kliyent="_T ZY Mijoz", mahsulot_nomi="Plitka")
		frappe.db.set_value("Order", self.order.name, "zavod_yetkazadi", 1)
		self.om = ensure_user("_t_zy_omb@example.com", OM)

	def tearDown(self):
		frappe.set_user("Administrator")
		frappe.db.rollback(save_point="zy")

	def as_om(self, fn, *args, **kwargs):
		frappe.set_user(self.om)
		try:
			return fn(*args, **kwargs)
		finally:
			frappe.set_user("Administrator")

	def test_factory_orders_listed_for_warehouse(self):
		other = make_order(kliyent="_T ZY Mijoz 2")
		names = [o["order"] for o in self.as_om(omborchi.factory_orders)]
		self.assertIn(self.order.name, names)
		self.assertNotIn(other.name, names)

	def test_intake_opens_order_detail_with_truck(self):
		name = self.as_om(omborchi.start_factory_intake, self.order.name, " 粤ZY001 ", self.ombor)
		wi = frappe.get_doc("Warehouse Intake", name)
		self.assertEqual((wi.fura, wi.docstatus, wi.ombor), ("粤ZY001", 0, self.ombor))
		od = frappe.get_doc("Order Detail", {"order": self.order.name})
		self.assertEqual([(f.xitoy_mashina_nomeri, f.omborga_korinsin) for f in od.furalar], [("粤ZY001", 1)])
		self.assertEqual([(r.order, r.part_name) for r in wi.items], [(od.name, "Plitka")])
		# ikkinchi fura — o'sha Order Detail'ga yangi qator; shu fura qayta tanlansa — o'sha qoralama
		self.as_om(omborchi.start_factory_intake, self.order.name, "粤ZY002", self.ombor)
		self.assertEqual(len(frappe.get_doc("Order Detail", od.name).furalar), 2)
		self.assertEqual(self.as_om(omborchi.start_factory_intake, self.order.name, "粤ZY001", self.ombor), name)

	def test_only_flagged_orders(self):
		other = make_order(kliyent="_T ZY Mijoz 3")
		with self.assertRaises(frappe.ValidationError):
			self.as_om(omborchi.start_factory_intake, other.name, "粤ZY003", self.ombor)
		with self.assertRaises(frappe.ValidationError):
			self.as_om(omborchi.start_factory_intake, self.order.name, "  ", self.ombor)

	def test_received_places_and_weight_from_scale(self):
		name = self.as_om(omborchi.start_factory_intake, self.order.name, "粤ZY004", self.ombor)
		wi = frappe.get_doc("Warehouse Intake", name)
		wi.items[0].fakt_qty = 40
		wi.kirish_vazni, wi.chiqish_vazni = 30, 12
		wi.save(ignore_permissions=True)
		row = wi.items[0]
		self.assertEqual((row.quantity, row.farq, wi.holati), (40, 0, "To'liq"))
		self.assertAlmostEqual(wi.jami_tonna, 18, 3)
		self.assertAlmostEqual(row.net_weight, 18000, 3)

	def test_not_in_china_logistics_lists(self):
		"""Zavod furasi Xitoy logistikasi va pekin list ro'yxatlariga tushmaydi."""
		from logistika.erp_for_logistics import ish_stoli

		self.as_om(omborchi.start_factory_intake, self.order.name, "粤ZY005", self.ombor)
		self.assertNotIn("粤ZY005", [t.plate for t in ish_stoli._open_trucks()])
		self.assertNotIn("粤ZY005", [r["cells"][2] for r in ish_stoli._pekin_rows()])

	def test_order_form_has_flags(self):
		meta = frappe.get_meta("Order")
		for field in ("xavfli_yuk", "zavod_yetkazadi"):
			self.assertTrue(meta.get_field(field).allow_on_submit, field)
		js = open(frappe.get_app_path("logistika", "erp_for_logistics", "page", "omborchi_telefon", "omborchi_telefon.js")).read()
		self.assertIn("start_factory_intake", js)
