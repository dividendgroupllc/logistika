"""Joy (qadoq) — ombor, reja va ortishning asosiy birligi; dona — hujjat uchun hosila (2026-12-05)."""

import frappe
from logistika.testing import LogistikaTestCase as FrappeTestCase
from frappe.utils import today

from logistika.erp_for_logistics import joy
from logistika.erp_for_logistics.doctype.order_detail.test_order_detail import make_order_detail
from logistika.erp_for_logistics.ombor_ledger import pull_for_warehouse_intake
from logistika.erp_for_logistics.tests.utils import ensure_ombor, make_order, setup_logistika_settings

PLATE = "_T JOY1"


def pekin(part="P", dona=100, joy_soni=10, **extra):
	return {"part_name": part, "quantity": dona, "total_boxes": joy_soni, "net_weight": 1000, "volume_cbm": 5, **extra}


class JoyBase(FrappeTestCase):
	def setUp(self):
		frappe.db.savepoint("joy")
		setup_logistika_settings()
		self.ombor = ensure_ombor()
		self.order = make_order()

	def tearDown(self):
		frappe.db.rollback(save_point="joy")

	def od_with(self, rows, plate=PLATE):
		od = make_order_detail(self.order.name, xitoy_mashina_nomeri=plate, pekin_list=rows)
		decl = frappe.get_all("Ichki Deklaratsiya", filters={"order_detail": od.name}, pluck="name")[0]
		return od, decl

	KZ = "01KZJOY"

	def dispatch(self):
		return frappe.get_doc(
			{"doctype": "Truck Dispatch", "hujjat_sanasi": today(), "order": self.order.name, "mashina_raqami": self.KZ}
		).insert(ignore_permissions=True)

	def loading(self, od, fakt, part="P"):
		return frappe.get_doc(
			{
				"doctype": "KZ Truck Loading",
				"sana": today(),
				"kz_truck": self.KZ,
				"ombor": self.ombor,
				"yuklar": [{"order": od, "china_truck": PLATE, "part_name": part, "quantity": 10, "ombor_fakt": 10, "fakt_ortilgan": fakt, "net_weight": 1000, "volume_cbm": 5}],
			}
		).insert(ignore_permissions=True)

	def intake(self, items, plate=PLATE, submit=True):
		doc = frappe.get_doc(
			{
				"doctype": "Warehouse Intake",
				"sana": today(),
				"fura": plate,
				"ombor": self.ombor,
				"items": [
					{"order": od, "part_name": part, "quantity": reja, "fakt_qty": fakt, "net_weight": 1000, "volume_cbm": 5}
					for od, part, reja, fakt in items
				],
			}
		).insert(ignore_permissions=True)
		if submit:
			doc.submit()
		return doc


class TestJoyIntake(JoyBase):
	def test_dona_per_joy_aggregates(self):
		_od, decl = self.od_with([pekin("P", 10, 2), pekin("P", 30, 2)])
		self.assertEqual(joy.dona_per_joy(decl, "P"), 10.0)

	def test_dona_per_joy_none_when_no_pieces(self):
		_od, decl = self.od_with([pekin("P", 0, 81)])
		self.assertIsNone(joy.dona_per_joy(decl, "P"))

	def test_dona_per_joy_all_dona_packaging_is_one(self):
		_od, decl = self.od_with([pekin("P", 0, 5, qadoq_turi="Dona")])
		self.assertEqual(joy.dona_per_joy(decl, "P"), 1.0)

	def test_dona_per_joy_fallback_first_decl(self):
		od, _decl = self.od_with([pekin("P", 50, 5)])
		self.assertEqual(joy.dona_per_joy(None, "P", order_detail=od.name, china_truck=PLATE), 10.0)
		self.assertEqual(joy.dona(3, None, "P", order_detail=od.name, china_truck=PLATE), 30)

	def test_intake_pull_uses_joy(self):
		od, _decl = self.od_with([pekin("P", 100, 10)])
		rows = [r for r in pull_for_warehouse_intake(PLATE) if r["order"] == od.name]
		self.assertEqual(rows[0]["quantity"], 10)
		self.assertEqual(rows[0]["fakt_qty"], 10)

	def test_submit_blocked_row_without_joy_and_fakt(self):
		od, _decl = self.od_with([pekin("P", 100, 10)])
		with self.assertRaises(frappe.ValidationError) as ctx:
			self.intake([(od.name, "P", 0, 0), (od.name, "Q", 5, 5)])
		self.assertIn("1", str(ctx.exception))

	def test_submit_blocked_all_fakt_zero(self):
		od, _decl = self.od_with([pekin("P", 100, 10)])
		with self.assertRaises(frappe.ValidationError):
			self.intake([(od.name, "P", 5, 0)])

	def test_submit_blocked_zero_row_even_if_others_received(self):
		"""2026-12-11: pekin listdan farq qilsa ham 0 joy qabul qilinmaydi — haqiqatda kelgan son yoziladi."""
		od, _decl = self.od_with([pekin("P", 100, 10)])
		with self.assertRaisesRegex(frappe.ValidationError, "1-qator"):
			self.intake([(od.name, "P", 10, 0), (od.name, "Q", 5, 5)])
		with self.assertRaisesRegex(frappe.ValidationError, "1-qator"):
			self.intake([(od.name, "P", 10, -2), (od.name, "Q", 5, 5)])

	def test_shortage_with_real_count_submits(self):
		od, _decl = self.od_with([pekin("P", 100, 10)])
		doc = self.intake([(od.name, "P", 10, 7)])
		self.assertEqual((doc.docstatus, doc.holati, doc.items[0].farq), (1, "Nedostatka", -3))

	def test_form_warns_zero_fakt(self):
		js = open(frappe.get_app_path("logistika", "erp_for_logistics", "doctype", "warehouse_intake", "warehouse_intake.js")).read()
		self.assertIn("flt(row.fakt_qty) <= 0", js)

	def test_fractional_plan_submits(self):
		od, _decl = self.od_with([pekin("P", 100, 10)])
		doc = self.intake([(od.name, "P", 1.6, 2)])
		self.assertAlmostEqual(doc.items[0].farq, 0.4)
		miqdor = frappe.db.get_value("Ombor Harakati", {"reference_name": doc.name}, "miqdor")
		self.assertEqual(miqdor, 2)


class TestJoyChain(JoyBase):
	"""Peregruz, KZ Ortish Rejasi va KZ ortish — joyda; ortish qatorida dona — hosila."""

	def test_peregruz_available_in_joy(self):
		from logistika.erp_for_logistics.peregruz import pull_for_peregruz

		od, _decl = self.od_with([pekin("P", 80, 8)])
		self.intake([(od.name, "P", 8, 3)], submit=False)
		rows = pull_for_peregruz(PLATE, self.order.name)
		self.assertEqual(rows[0]["quantity"], 8)
		self.assertAlmostEqual(rows[0]["mavjud"], 5)

	def test_reja_pekin_source_uses_joy(self):
		from logistika.erp_for_logistics import kz_reja

		od, _decl = self.od_with([pekin("P", 80, 8)])
		self.dispatch()
		rows = [r for r in kz_reja.plan_rows(kz_truck=self.KZ) if r["order"] == od.name]
		self.assertEqual(rows[0]["manba"], "Pekin list")
		self.assertEqual(rows[0]["mavjud"], 8)

	def test_loading_row_dona_derived(self):
		od, _decl = self.od_with([pekin("P", 100, 10)])
		self.intake([(od.name, "P", 10, 10)])
		self.dispatch()
		self.assertEqual(self.loading(od.name, 4).yuklar[0].dona, 40)

	def test_loading_row_dona_blank_without_pieces(self):
		od, _decl = self.od_with([pekin("P", 0, 10)])
		self.intake([(od.name, "P", 10, 10)])
		self.dispatch()
		self.assertFalse(self.loading(od.name, 4).yuklar[0].dona)

	def test_overissue_message_says_joy(self):
		od, _decl = self.od_with([pekin("P", 100, 10)])
		self.intake([(od.name, "P", 10, 10)])
		self.dispatch()
		with self.assertRaises(frappe.ValidationError) as ctx:
			self.loading(od.name, 20)
		self.assertIn("joy", str(ctx.exception))


class TestPeregruzPdfJoy(JoyBase):
	""""Перегруз данный" PDF: "Мест" (joy) va "Кол-во, шт" (dona, noma'lum bo'lsa bo'sh)."""

	def loaded(self, dona_soni):
		from logistika.erp_for_logistics import peregruz_pdf

		od, _decl = self.od_with([pekin("P", dona_soni, 10)])
		self.intake([(od.name, "P", 10, 10)])
		self.dispatch()
		self.loading(od.name, 4).submit()
		return peregruz_pdf.loaded_rows(self.order.name, self.KZ)

	def test_loaded_rows_have_joy_and_dona(self):
		rows = self.loaded(100)
		self.assertEqual(rows[0]["joy"], 4)
		self.assertEqual(rows[0]["soni"], 40)

	def test_loaded_rows_dona_unknown_blank(self):
		rows = self.loaded(0)
		self.assertEqual(rows[0]["joy"], 4)
		self.assertFalse(rows[0]["soni"])

	def test_render_old_json_without_joy(self):
		from logistika.erp_for_logistics import peregruz_pdf

		doc = frappe._dict(order=self.order.name, kz_truck=self.KZ, name="LD-X")
		html = peregruz_pdf.render_html(doc, peregruz_pdf.clean_rows([{"part_name": "A", "soni": 5, "vazn_kg": 1, "kub": 1}]))
		self.assertIn("Мест", html)
		self.assertIn("Кол-во, шт", html)


class TestJoyLabels(FrappeTestCase):
	def test_dashboard_suffix_joy(self):
		from logistika.erp_for_logistics.page.ombor_holati_dashboard.ombor_holati_dashboard import _get_stat_tiles

		suffixes = [t["suffix"] for t in _get_stat_tiles()]
		self.assertNotIn("dona", suffixes)
		self.assertIn("joy", suffixes)

	def test_ombor_holati_summary_says_joy(self):
		from logistika.erp_for_logistics.report.ombor_holati.ombor_holati import get_report_summary

		summary = get_report_summary([])
		self.assertTrue(any("joy" in str(s.get("label")) for s in summary))
