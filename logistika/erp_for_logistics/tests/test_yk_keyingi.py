"""Yuklar kuzatuvi — keyingi qadam, necha kun, yangi muammolar (2026-12-14, rahbar takliflari).

Har qatorda hozir to'xtab turgan qadam va uning mas'uli, shu bosqichda necha kundan beri turgani (me'yordan oshsa
qizil), "Omborda" ikkiga bo'lingan ("Ortildi — chiqish kutmoqda" alohida), yangi muammo qoidalari."""

import frappe
from frappe.utils import add_days, get_fullname, today

from logistika.erp_for_logistics.tests import test_yuklar_kuzatuvi as base
from logistika.erp_for_logistics.tests.mini_app_utils import raw_insert

KZ = base.KZ


class TestYkKeyingi(base.TestYuklarKuzatuvi):
	def codes(self):
		return sorted({m["kod"] for m in self.row()["muammolar"]})

	def arrive(self, days=2):
		self.set_fura(fakt_chiqish_sanasi=add_days(today(), -days - 2), fakt_kelish_sanasi=add_days(today(), -days))

	def intake(self):
		raw_insert({"doctype": "Warehouse Intake", "sana": today(), "fura": base.PLATE, "ombor": self.ombor, "items": [{"order": self.od.name, "part_name": "P0", "quantity": 10, "fakt_qty": 10}]})

	def ld(self, status):
		raw_insert({"doctype": "Logistic Documentation", "order": self.order.name, "kz_truck": KZ, "status": status}, docstatus=0)

	def export_doc(self):
		raw_insert({"doctype": "Xitoy Eksport Hujjati", "order": self.order.name, "status": "Yakunlandi", "furalar": [{"fura": KZ, "order_detail": self.od.name}]}, docstatus=0)

	def transit(self, holati="Yo'lda", days=3, joy=None, joy_days=0):
		name = raw_insert({"doctype": "KZ Transit", "order": self.order.name, "kz_truck": KZ, "holati": holati, "yolga_chiqqan_vaqt": add_days(today(), -days)}, docstatus=0).name
		if joy:
			frappe.get_doc({"doctype": "KZ Route Point", "parent": name, "parenttype": "KZ Transit", "parentfield": "slijeniya",
				"sana": add_days(today(), -joy_days), "joylashuv": joy}).db_insert()
		return name

	def step(self):
		return self.row()["keyingi"]

	# ---------- bosqich ----------
	def test_loaded_not_departed_is_own_stage(self):
		self.arrive()
		self.intake()
		self.assertEqual(self.row()["bosqich"], "omborda")
		self.load_kz()
		self.assertEqual(self.row()["bosqich"], "ortildi")
		self.transit()
		self.assertEqual(self.row()["bosqich"], "kz_yolda")

	# ---------- keyingi qadam · mas'ul ----------
	def test_next_step_follows_the_flow(self):
		self.assertEqual(self.step()["qadam"], "Zavoddan chiqishi")
		self.assertIn("Xitoy Ichki Logistikasi", self.step()["masul"])
		self.arrive()
		self.assertEqual((self.step()["qadam"], self.step()["masul"]), ("Omborga qabul (Warehouse Intake)", "Omborchi"))
		self.intake()
		self.assertEqual(self.step()["qadam"], "KZ ortish rejasi")
		self.assertIn("Ichki logistika bo'limi", self.step()["masul"])

	def test_ld_step_owner_comes_from_settings(self):
		frappe.db.set_single_value("Logistika Settings", "ld_peregruz_xodimi", "Administrator")
		self.arrive()
		self.intake()
		self.load_kz()
		self.export_doc()
		self.ld("Peregruz qilinyapti")
		self.assertEqual(self.step()["qadam"], "LD: peregruz danniy")
		self.assertEqual(self.step()["masul"], get_fullname("Administrator"))

	def test_arrived_but_transit_open_asks_to_close(self):
		self.arrive()
		self.intake()
		self.load_kz()
		self.transit(joy="Yetib bordi — Toshkent")
		self.assertEqual(self.step()["qadam"], "KZ Transit'ni yopish")
		self.assertIn("yetib_bordi", self.codes())

	def test_delivered_row_has_no_next_step(self):
		self.arrive()
		self.intake()
		self.load_kz()
		name = self.transit(holati="Yakunlangan")
		frappe.db.set_value("KZ Transit", name, "fakt_yetib_borgan", today())
		r = self.row()
		self.assertEqual((r["bosqich"], r["keyingi"]), ("yetkazildi", None))

	# ---------- necha kun ----------
	def test_days_in_warehouse_red_after_norm(self):
		self.arrive(days=2)
		self.intake()
		self.assertEqual((self.row()["kun"]["soni"], self.row()["kun"]["kech"]), (2, False))
		self.arrive(days=6)
		self.assertEqual((self.row()["kun"]["soni"], self.row()["kun"]["kech"]), (6, True))

	def test_china_road_red_after_planned_arrival(self):
		self.set_fura(fakt_chiqish_sanasi=add_days(today(), -4), kelish_sanasi=add_days(today(), 1))
		self.assertEqual((self.row()["kun"]["soni"], self.row()["kun"]["kech"]), (4, False))
		self.set_fura(kelish_sanasi=add_days(today(), -1))
		self.assertTrue(self.row()["kun"]["kech"])

	def test_loaded_waiting_counts_from_loading_and_flags_stale_peregruz(self):
		self.arrive(days=6)
		self.intake()
		self.load_kz()
		self.export_doc()
		self.ld("Peregruz qilinyapti")
		self.assertEqual((self.row()["kun"]["soni"], self.row()["kun"]["kech"]), (0, False))
		frappe.db.set_value("KZ Truck Loading", {"kz_truck": KZ}, "sana", add_days(today(), -4))
		self.assertEqual((self.row()["kun"]["soni"], self.row()["kun"]["kech"]), (4, True))
		self.assertIn("peregruz_kech", self.codes())

	# ---------- yangi muammolar ----------
	def test_on_road_without_signal_or_location_for_a_day(self):
		self.arrive()
		self.intake()
		self.load_kz()
		self.transit(days=3)
		self.assertIn("joy_yoq", self.codes())
		frappe.db.delete("KZ Transit", {"kz_truck": KZ})
		self.transit(days=3, joy="Almaty", joy_days=0)
		self.assertNotIn("joy_yoq", self.codes())

	def test_missing_delivery_date_flagged(self):
		self.assertNotIn("sana_yoq", self.codes())
		frappe.db.set_value("Order", self.order.name, "yetkazish_sanasi", None)
		self.assertIn("sana_yoq", self.codes())

	# ---------- sahifa ----------
	def test_page_has_compact_sort_kpis_and_new_columns(self):
		js = open(frappe.get_app_path("logistika", "erp_for_logistics", "page", "yuklar_kuzatuvi", "yuklar_kuzatuvi.js")).read()
		for needle in ('ortildi: __("Ortildi — chiqish kutmoqda")', '__("Oxirgi joyi")', '__("Keyingi qadam · mas\'ul")', "ykz-compact",
				'data-sort="shoshilinch"', "ykz-kpi", '__("Necha kun")', '__("Mas\'ul")'):
			self.assertIn(needle, js)
		self.assertNotIn("Oxirgi slijeniya", js)


for _name in [n for n in dir(base.TestYuklarKuzatuvi) if n.startswith("test_")]:
	if _name not in vars(TestYkKeyingi):
		setattr(TestYkKeyingi, _name, None)
