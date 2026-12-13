"""Order Detail forma, 3-bosqich (2026-12-06, spec 4): tablar, Umumiy tab ma'lumoti, yetib kelgan qatorni qulflash."""

import frappe
from logistika.testing import LogistikaTestCase as FrappeTestCase
from frappe.utils import add_days, flt, today

from logistika.erp_for_logistics import furalar
from logistika.erp_for_logistics.doctype.order_detail import order_detail as od_module
from logistika.erp_for_logistics.doctype.order_detail.test_order_detail import make_declaration, make_order_detail, pekin_rows
from logistika.erp_for_logistics.tests.test_ld_jarayon import ensure_user
from logistika.erp_for_logistics.tests.utils import make_order, setup_logistika_settings

A, B, C = "_TUMA1", "_TUMB2", "_TUMC3"


class TestOrderDetailUmumiy(FrappeTestCase):
	def setUp(self):
		frappe.db.savepoint("od_umumiy")
		setup_logistika_settings()
		self.order = make_order(kliyent="_T UM Mijoz")
		self.od = make_order_detail(
			self.order.name,
			furalar=[
				{"xitoy_mashina_nomeri": A, "taxminiy_tonna": 20, "xitoy_fura_summasi": 1000, "sugurta": 50},
				{"xitoy_mashina_nomeri": B, "taxminiy_tonna": 15, "kelish_sanasi": add_days(today(), -2)},
				{"xitoy_mashina_nomeri": C, "taxminiy_tonna": 10, "kelish_sanasi": add_days(today(), 5)},
			],
		)

	def tearDown(self):
		frappe.set_user("Administrator")
		frappe.db.rollback(save_point="od_umumiy")

	def row(self, plate):
		return next(r for r in self.od.furalar if r.xitoy_mashina_nomeri == plate)

	def arrive(self, *plates):
		for plate in plates:
			frappe.db.set_value(furalar.CHILD, self.row(plate).name, "fakt_kelish_sanasi", today())
		furalar.refresh_holat([self.od.name])

	def dispatch(self, *plates):
		return frappe.get_doc(
			{
				"doctype": "Truck Dispatch", "hujjat_sanasi": today(), "order": self.order.name, "mashina_raqami": "_T UMKZ1", "tonna": 25, "kub": 90,
				"xitoy_furalar": [{"china_truck": p, "order_detail": self.od.name} for p in plates],
			}
		).insert(ignore_permissions=True)

	# --- Task 2: qulflash ---

	def test_stale_save_keeps_arrival(self):
		stale = frappe.get_doc("Order Detail", self.od.name)
		self.arrive(A)
		stale.furalar[0].ichki_logistika_kompaniyasi = "Horgos"
		stale.save(ignore_permissions=True)
		self.assertEqual(str(frappe.db.get_value(furalar.CHILD, self.row(A).name, "fakt_kelish_sanasi")), today())
		self.assertEqual(frappe.db.get_value(furalar.CHILD, self.row(A).name, "fura_holati"), "Omborda")

	def test_arrived_row_locked_for_non_manager(self):
		self.arrive(A)
		frappe.set_user(ensure_user("_t_um_xil@example.com", "Xitoy Ichki Logistikasi"))
		self.od.reload()
		self.row(A).taxminiy_tonna = 99
		with self.assertRaises(frappe.ValidationError):
			self.od.save(ignore_permissions=True)

	def test_unarrived_row_editable_for_non_manager(self):
		self.arrive(A)
		frappe.set_user(ensure_user("_t_um_xil@example.com", "Xitoy Ichki Logistikasi"))
		self.od.reload()
		self.row(C).taxminiy_tonna = 12
		self.row(A).ichki_logistika_kompaniyasi = "Horgos"  # qulflanmagan maydon
		self.od.save(ignore_permissions=True)
		self.assertEqual(flt(frappe.db.get_value(furalar.CHILD, self.row(C).name, "taxminiy_tonna")), 12)

	def test_manager_can_edit_arrived_row(self):
		self.arrive(A)
		self.od.reload()
		self.row(A).taxminiy_tonna = 22
		self.od.save(ignore_permissions=True)
		self.assertEqual(flt(frappe.db.get_value(furalar.CHILD, self.row(A).name, "taxminiy_tonna")), 22)

	def test_lock_meta(self):
		meta = frappe.get_meta("Order Detail Fura")
		for field in od_module.LOCKED_ON_ARRIVAL:
			self.assertIn("fakt_kelish_sanasi", meta.get_field(field).read_only_depends_on or "", field)

	# --- Task 3: tablar va umumiy_info ---

	def test_tabs_and_dashboard(self):
		meta = frappe.get_meta("Order Detail")
		tabs = [f for f in meta.fields if f.fieldtype == "Tab Break"]
		self.assertEqual([t.label for t in tabs], ["Umumiy", "Furalar", "Pekin list", "Kuzatuv", "Xarajatlar", "Hujjatlar"])
		self.assertTrue(tabs[-1].show_dashboard)
		order = [f.fieldname for f in meta.fields]
		self.assertLess(order.index("tab_umumiy"), order.index("umumiy_html"))
		self.assertLess(order.index("tab_furalar"), order.index("furalar"))
		self.assertLess(order.index("tab_pekin"), order.index("pekin_listlar_html"))
		self.assertLess(order.index("tab_kuzatuv"), order.index("kunlik_kuzatuv"))
		self.assertLess(order.index("tab_xarajat"), order.index("tannarx_je"))

	def test_unassigned_warning(self):
		self.arrive(A, B)
		td = self.dispatch(A)
		info = od_module.umumiy_info(self.od.name)
		warning = next(w for w in info["warnings"] if w["key"] == "unassigned")
		self.assertEqual((warning["level"], warning["plates"]), ("orange", [B]))
		self.assertEqual((warning["doctype"], warning["name"]), ("Truck Dispatch", td.name))
		self.assertEqual(info["cards"]["kz_furalar"], [{"name": td.name, "mashina_raqami": "_T UMKZ1"}])

	def test_no_dispatch_no_unassigned_warning(self):
		self.arrive(A, B)
		keys = [w["key"] for w in od_module.umumiy_info(self.od.name)["warnings"]]
		self.assertNotIn("unassigned", keys)

	def test_missing_pekin_and_late_warnings(self):
		warnings = {w["key"]: w for w in od_module.umumiy_info(self.od.name)["warnings"]}
		self.assertEqual(warnings["no_pekin"]["plates"], [A, B, C])
		self.assertEqual(warnings["no_pekin"]["level"], "red")
		self.assertEqual(warnings["late"]["plates"], [B])
		self.arrive(B)
		self.assertNotIn("late", [w["key"] for w in od_module.umumiy_info(self.od.name)["warnings"]])

	def test_trucks_cards_and_costs(self):
		self.arrive(A)
		info = od_module.umumiy_info(self.od.name)
		trucks = {t["plate"]: t for t in info["trucks"]}
		self.assertEqual((trucks[A]["holat"], trucks[A]["progress"], trucks[A]["keldi"]), ("Omborda", 100, today()))
		self.assertEqual((trucks[C]["holat"], trucks[C]["progress"]), ("Reja", 0))
		self.assertEqual(trucks[A]["tonna"], 20)
		self.assertEqual(trucks[A]["name"], self.row(A).name)
		cards = info["cards"]
		self.assertEqual((cards["fura_soni"], cards["reja_tonna"], cards["pekin_yuklangan"]), (3, 45, 0))
		self.assertTrue(cards["holat_xulosa"].startswith("2 reja"))
		costs = {c["plate"]: c for c in info["costs"]}
		self.assertEqual((costs[A]["fura_haqi"], costs[A]["sugurta"], costs[A]["jami"]), (1000, 50, 1050))
		self.assertEqual(info["costs_total"], 1050)

	def test_permission_required(self):
		frappe.set_user(ensure_user("_t_um_acc@example.com", "Accounts User"))
		with self.assertRaises(frappe.PermissionError):
			od_module.umumiy_info(self.od.name)

	def test_pekin_tab_columns_and_zero_joy(self):
		decl = make_declaration(self.od, pekin_rows((1000, 5), (500, 2)), plate=A)
		frappe.db.set_value("Internal Logistics Item", decl.pekin_list[1].name, "total_boxes", 0)  # eski ma'lumot: endi validatsiya ruxsat bermaydi
		from logistika.erp_for_logistics import pekin_yuklash

		listed = pekin_yuklash.uploaded(self.od.name)[0]
		self.assertEqual((listed["fura"], listed["joy"], listed["dona"], listed["holat"]), (A, 10, 20, "Reja"))
		info = od_module.umumiy_info(self.od.name)
		warnings = {w["key"]: w for w in info["warnings"]}
		self.assertEqual(warnings["zero_joy"]["plates"], [A])
		self.assertEqual(warnings["no_pekin"]["plates"], [B, C])
		self.assertEqual((info["cards"]["pekin_yuklangan"], info["cards"]["pekin_qator"], info["cards"]["jami_joy"]), (1, 2, 10))

	# --- review tuzatishlari ---

	def test_dispatch_without_rows_covers_all_trucks(self):  # review 2: TD qatorsiz = Order'ning hamma furasi
		self.arrive(A, B)
		td = self.dispatch()
		info = od_module.umumiy_info(self.od.name)
		self.assertNotIn("unassigned", [w["key"] for w in info["warnings"]])
		self.assertEqual(info["cards"]["kz_furalar"], [{"name": td.name, "mashina_raqami": "_T UMKZ1"}])

	def test_assignment_found_by_plate_not_order_detail(self):  # review 1: umumiy furada TDF.order_detail birinchi OD
		self.arrive(A, B)
		td = self.dispatch(A, B)
		frappe.db.sql("update `tabTruck Dispatch Fura` set order_detail = null where parent = %s", td.name)
		info = od_module.umumiy_info(self.od.name)
		self.assertNotIn("unassigned", [w["key"] for w in info["warnings"]])
		self.assertEqual([t["name"] for t in info["cards"]["kz_furalar"]], [td.name])

	def test_shared_truck_cost_is_this_order_details_share(self):  # review 3: tannarx bilan bir xil ulush
		from logistika.erp_for_logistics import umumiy_fura

		make_order_detail(self.order.name, furalar=[{"xitoy_mashina_nomeri": A, "taxminiy_tonna": 20, "xitoy_fura_summasi": 1000, "sugurta": 50}])
		self.od.reload()
		costs = {c["plate"]: c for c in od_module.umumiy_info(self.od.name)["costs"]}
		share = umumiy_fura.row_amount(self.row(A), "xitoy_fura_summasi")
		self.assertLess(share, 1000)
		self.assertEqual(costs[A]["fura_haqi"], share)
		self.assertEqual(costs[A]["jami"], share + umumiy_fura.row_amount(self.row(A), "sugurta"))

	def test_stale_save_keeps_departure(self):  # review 5: "Zavoddan chiqdi" sanasi eski formadan o'chmaydi
		stale = frappe.get_doc("Order Detail", self.od.name)
		frappe.db.set_value(furalar.CHILD, self.row(C).name, {"fakt_chiqish_sanasi": today(), "jonatish_xabari_yuborildi": 1})
		furalar.refresh_holat([self.od.name])
		stale.furalar[2].ichki_logistika_kompaniyasi = "Horgos"
		stale.save(ignore_permissions=True)
		self.assertEqual(str(frappe.db.get_value(furalar.CHILD, self.row(C).name, "fakt_chiqish_sanasi")), today())
		self.assertEqual(frappe.db.get_value(furalar.CHILD, self.row(C).name, "fura_holati"), "Yo'lda")

	def test_card_summary_in_user_language(self):  # zh tanlansa — xulosa xitoycha (2026-12-06)
		from frappe.translate import clear_cache

		clear_cache()
		lang = frappe.local.lang
		self.addCleanup(setattr, frappe.local, "lang", lang)
		frappe.local.lang = "zh"
		frappe.local.lang_full_dict = None
		text = od_module.umumiy_info(self.od.name)["cards"]["holat_xulosa"]
		self.assertNotIn("reja", text)
		self.assertIn("3", text)
		frappe.local.lang_full_dict = None

	def test_status_options_translated_to_zh(self):
		from frappe.translate import get_all_translations

		from logistika.erp_for_logistics.pipeline_status import PIPELINE_STAGES

		zh = get_all_translations("zh")
		self.assertEqual([s for s in PIPELINE_STAGES if s not in zh], [])
