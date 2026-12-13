"""Mening ishim — Tashqi logistika (2026-12-12):
1) ombordagi va yo'ldagi yuklar (Xitoy eksport hujjati tabidagidek);
2) ortish rejasi tuzilgan, lekin KZ fura biriktirilmagan — qator bosilsa Truck Dispatch shu reja bilan ochiladi;
3) LD — holat bo'yicha filtr;
4) yo'ldagi furalar — oxirgi slijeniya, qayerga, qachon; shu yerdan GPS yangilash va joylashuvni qo'lda yozish.
KZ Truck Loading: ro'yxatda Order va fura raqami bo'yicha filtr; reja bo'lsa tortilganda fakt = reja."""

from unittest.mock import patch

import frappe
from logistika.testing import LogistikaTestCase as FrappeTestCase
from frappe.utils import add_days, now_datetime, today

from logistika.erp_for_logistics import ish_stoli, kz_gps_tracking
from logistika.erp_for_logistics.doctype.order_detail.test_order_detail import make_order_detail
from logistika.erp_for_logistics.tests.test_ld_jarayon import ensure_user
from logistika.erp_for_logistics.tests.utils import make_order, setup_logistika_settings

KZ = "_T TLB KZ1"
TLB = "Tashqi logistika bo'limi"


def _list(section, key):
	return next(lst for lst in section["lists"] if lst.get("key") == key)


def _js(*parts):
	return open(frappe.get_app_path("logistika", "erp_for_logistics", *parts)).read()


class TestIshStoliTlb(FrappeTestCase):
	def setUp(self):
		frappe.db.savepoint("tlb")
		setup_logistika_settings()
		self.order = make_order(kliyent="_T TLB Mijoz")
		frappe.db.set_value("Order", self.order.name, {"yetkazish_manzili": "Toshkent", "yetkazish_sanasi": add_days(today(), 5)})
		self.od = make_order_detail(self.order.name, furalar=[{"xitoy_mashina_nomeri": "_T TLB CN1", "taxminiy_tonna": 20}])

	def tearDown(self):
		frappe.set_user("Administrator")
		frappe.db.rollback(save_point="tlb")

	def transit(self, name="_T TLB KZT1", **extra):
		frappe.get_doc(
			{"doctype": "KZ Transit", "name": name, "sana": today(), "order": self.order.name, "kz_truck": KZ, "holati": "Yo'lda",
				"yolga_chiqqan_vaqt": add_days(now_datetime(), -2), **extra}
		).db_insert()
		return name

	def road_row(self):
		lst = _list(ish_stoli._tlb(), "road")
		return lst, next(r for r in lst["rows"] if r["cells"][0] == KZ)

	# ---------- yuklar ----------
	def test_tab_starts_with_cargo_panel(self):
		s = ish_stoli._tlb()
		self.assertEqual((s["lists"][0]["kind"], s["lists"][0]["key"]), ("cargo", "cargo"))
		self.assertIn("ombor", [k["key"] for k in s["kpis"]])

	# ---------- rejaga fura ----------
	def test_plan_without_truck_listed_and_opens_dispatch(self):
		frappe.get_doc(
			{"doctype": "KZ Ortish Rejasi", "name": "_T TLB KOR1", "sana": today(), "holat": "Reja", "orderlar": self.order.name,
				"jami_tonna": 21.5, "jami_kub": 70, "yetkazish_manzili": "Toshkent", "yetkazish_sanasi": add_days(today(), 5), "docstatus": 1}
		).db_insert()
		lst = _list(ish_stoli._tlb(), "need_truck")
		row = next(r for r in lst["rows"] if r["cells"][0] == "_T TLB KOR1")
		self.assertEqual(row["route"], ["new_doc", "Truck Dispatch", {"ortish_rejasi": "_T TLB KOR1"}])
		self.assertIn(self.order.name, row["cells"])
		self.assertIn("Toshkent", row["cells"])
		frappe.db.set_value("KZ Ortish Rejasi", "_T TLB KOR1", {"truck_dispatch": "_T TLB TD", "kz_truck": KZ})
		self.assertNotIn("_T TLB KOR1", [r["cells"][0] for r in _list(ish_stoli._tlb(), "need_truck")["rows"]])

	def test_loaded_or_cancelled_plan_not_listed(self):
		for name, extra in (("_T TLB KOR2", {"holat": "Ortildi", "docstatus": 1}), ("_T TLB KOR3", {"holat": "Reja", "docstatus": 2})):
			frappe.get_doc({"doctype": "KZ Ortish Rejasi", "name": name, "sana": today(), "orderlar": self.order.name, **extra}).db_insert()
		names = [r["cells"][0] for r in _list(ish_stoli._tlb(), "need_truck")["rows"]]
		self.assertNotIn("_T TLB KOR2", names)
		self.assertNotIn("_T TLB KOR3", names)

	# ---------- LD ----------
	def test_ld_lists_filter_by_status(self):
		s = ish_stoli._tlb()
		blocked = _list(s, "blocked")
		self.assertEqual([blocked["columns"][i] for i in blocked["filters"]], [frappe._("Holat")])
		ld = _list(s, "ld_all")
		self.assertIn(frappe._("Holat"), [ld["columns"][i] for i in ld["filters"]])

	# ---------- yo'ldagi furalar ----------
	def test_road_row_has_last_location_destination_and_eta(self):
		name = self.transit()
		frappe.get_doc(
			{"doctype": "KZ Route Point", "parent": name, "parenttype": "KZ Transit", "parentfield": "slijeniya", "idx": 1,
				"sana": add_days(today(), -1), "vaqt": "10:30:00", "joylashuv": "Almaty"}
		).db_insert()
		lst, row = self.road_row()
		cols = lst["columns"]
		self.assertIn("Almaty", row["cells"][cols.index(frappe._("Oxirgi slijeniya"))])
		self.assertEqual(row["cells"][cols.index(frappe._("Qayerga"))], "Toshkent")
		self.assertEqual(row["cells"][cols.index(frappe._("Qachon"))], str(add_days(today(), 5)))
		self.assertEqual([cols[i] for i in lst["filters"]], [frappe._("Holat"), frappe._("GPS")])

	def test_road_row_offers_tracking_actions(self):
		name = self.transit()
		lst, row = self.road_row()
		actions = row["cells"][lst["columns"].index(frappe._("Slijeniya"))]
		self.assertEqual({a["action"] for a in actions}, {"gps", "joy"})
		self.assertTrue(all(a["args"] == {"kz_transit_name": name} for a in actions))

	def test_write_location_adds_today_row(self):
		name = self.transit()
		with patch("logistika.erp_for_logistics.telegram_jobs.enqueue") as send:
			kz_gps_tracking.write_location(name, "Shymkent", send=1)
		rows = frappe.get_all("KZ Route Point", filters={"parent": name, "sana": today()}, fields=["joylashuv", "tasdiqlangan"])
		self.assertEqual([(r.joylashuv, r.tasdiqlangan) for r in rows], [("Shymkent", 0)])
		send.assert_called_once()
		kz_gps_tracking.write_location(name, "Taraz")  # shu kun — qator yangilanadi, yangisi qo'shilmaydi
		self.assertEqual(frappe.get_all("KZ Route Point", filters={"parent": name, "sana": today()}, pluck="joylashuv"), ["Taraz"])

	def test_write_location_needs_write_right(self):
		name = self.transit()
		frappe.set_user(ensure_user("_t_tlb_omb@example.com", "Omborchi"))
		with self.assertRaises(frappe.PermissionError):
			kz_gps_tracking.write_location(name, "Shymkent")

	def test_page_runs_tracking_actions(self):
		js = _js("page", "ish_stoli", "ish_stoli.js")
		self.assertIn("logistika.erp_for_logistics.kz_gps_tracking.refresh_gps_for_kz_transit", js)
		self.assertIn("logistika.erp_for_logistics.kz_gps_tracking.write_location", js)
		self.assertIn("data-action", js)

	def test_page_lists_tlb_role(self):
		s = {x["key"]: x for x in self._sections(ensure_user("_t_tlb_page@example.com", TLB))}
		self.assertIn("need_truck", [lst.get("key") for lst in s["tlb"]["lists"]])

	@staticmethod
	def _sections(user):
		frappe.set_user(user)
		try:
			return ish_stoli.ish_stoli()["sections"]
		finally:
			frappe.set_user("Administrator")


class TestKzlRoyxatVaReja(FrappeTestCase):
	def test_list_filters_by_order_and_truck(self):
		js = _js("doctype", "kz_truck_loading", "kz_truck_loading_list.js")
		self.assertIn('fieldname: "kz_truck"', js)
		self.assertIn('condition: "like"', js)
		self.assertTrue(frappe.get_meta("KZ Truck Loading").get_field("orderlar").in_standard_filter)

	def test_pull_fills_plan_quantity(self):
		js = _js("doctype", "kz_truck_loading", "kz_truck_loading.js")
		self.assertIn("fakt_ortilgan: item.reja ? Math.min(flt(item.reja), flt(item.ombor_fakt)) : 0", js)
