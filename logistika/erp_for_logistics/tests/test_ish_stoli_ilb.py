"""Mening ishim — Ichki logistika "Xitoy eksport hujjati" tabi (2026-12-12):
1) birinchi — ombordagi va yo'ldagi yuklar (KZ ortish rejasi "Yuk qo'shish" oynasidagidek): jami, ochilsa ichidagi
   mahsulotlar, pekin list (Ichki Deklaratsiya) va omborga tushirish (Warehouse Intake) havolasi; belgilangan
   yuklardan shu yerning o'zida KZ ortish rejasi tuziladi;
2) Xitoy eksport hujjatlari — holati, kimda turgani, filtrlar; yonida LD hujjatlari — holati, kimda, filtrlar."""

import frappe

from logistika.erp_for_logistics import ish_stoli, ish_stoli_ilb, kz_reja
from logistika.erp_for_logistics.tests import test_kz_reja as base
from logistika.erp_for_logistics.tests.test_kz_reja_mashina import KOR, ROAD, TestKzRejaMashina
from logistika.erp_for_logistics.tests.test_ld_jarayon import ensure_user
from logistika.erp_for_logistics.tests.test_ld_qatorlar import JarayonBase

ILB = "Ichki logistika bo'limi"


def _section(user, key="ilb"):
	frappe.set_user(user)
	try:
		return {s["key"]: s for s in ish_stoli.ish_stoli()["sections"]}.get(key)
	finally:
		frappe.set_user("Administrator")


def _list(section, key):
	return next(lst for lst in section["lists"] if lst.get("key") == key)


class TestIlbYuklar(TestKzRejaMashina):
	def panel(self):
		return {(g["od"], g["plate"]): g for g in ish_stoli_ilb.cargo_panel()["groups"]}

	def test_warehouse_and_road_cargo_with_links(self):
		g = self.panel()
		wh, road = g[(self.od1.name, base.base.PLATE)], g[(self.od2.name, ROAD)]
		self.assertEqual((wh["manba"], road["manba"]), ("ombor", "yolda"))
		intake = frappe.get_all("Warehouse Intake Item", filters={"order": self.od1.name, "docstatus": 1}, pluck="parent")
		self.assertEqual(wh["wh"], intake[0])
		self.assertIsNone(road["wh"])
		self.assertAlmostEqual(wh["tonna"], 20, 3)
		self.assertTrue(wh["items"] and all(i["pekin"] for i in wh["items"]))
		self.assertEqual(set(wh["items"][0]), {"nomi", "joy", "tonna", "kub", "pekin"})
		self.assertEqual((wh["order"], wh["kliyent"]), (self.order.name, self.order.kliyent))

	def test_totals_by_place(self):
		p = ish_stoli_ilb.cargo_panel()
		for place in ("ombor", "yolda"):
			mine = [g for g in p["groups"] if g["manba"] == place]
			self.assertEqual(p["jami"][place]["soni"], len(mine))
			self.assertAlmostEqual(p["jami"][place]["tonna"], sum(g["tonna"] for g in mine), 3)

	def test_existing_plan_shown(self):
		plan = self.mixed_plan()
		self.assertEqual(self.panel()[(self.od2.name, ROAD)]["rejalar"], [plan.name])

	def test_plan_from_selected_cargo(self):
		name = kz_reja.create_plan([[self.od1.name, base.base.PLATE], [self.od2.name, ROAD]])
		plan = frappe.get_doc(KOR, name)
		self.assertEqual(plan.docstatus, 0)
		self.assertEqual({(r.order, r.china_truck) for r in plan.yuklar}, {(self.od1.name, base.base.PLATE), (self.od2.name, ROAD)})
		self.assertGreater(plan.jami_tonna, 20)

	def test_plan_needs_create_right(self):
		user = ensure_user("_t_ilb_omb@example.com", "Omborchi")
		frappe.set_user(user)
		try:
			with self.assertRaises(frappe.PermissionError):
				kz_reja.create_plan([[self.od1.name, base.base.PLATE]])
		finally:
			frappe.set_user("Administrator")

	def test_tab_starts_with_cargo(self):
		s = _section(ensure_user("_t_ilb_yuk@example.com", ILB))
		self.assertEqual((s["lists"][0]["kind"], s["lists"][0]["key"]), ("cargo", "cargo"))
		self.assertEqual([k["key"] for k in s["kpis"][:2]], ["ombor", "yolda"])

	def test_page_renders_cargo_and_filters(self):
		js = open(frappe.get_app_path("logistika", "erp_for_logistics", "page", "ish_stoli", "ish_stoli.js")).read()
		self.assertIn("logistika.erp_for_logistics.kz_reja.create_plan", js)
		self.assertIn("function cargo_html(", js)
		self.assertIn("function filters_html(", js)


class TestIlbHujjatlar(JarayonBase):
	def setUp(self):
		super().setUp()
		self.ilb = ensure_user("_t_ilb_doc@example.com", ILB)

	def test_export_documents_with_status_holder_and_filters(self):
		lst = _list(_section(self.ilb), "xeh_all")
		self.assertTrue(lst["half"])
		cols = lst["columns"]
		self.assertEqual([cols[i] for i in lst["filters"]], [frappe._("Holat"), frappe._("Kimda")])
		paket = frappe.db.get_value("Xitoy Eksport Paketi", {"order": self.order2.name})
		xeh = frappe.get_all("Xitoy Eksport Hujjati", filters={"order": self.order2.name}, fields=["name", "status"])[0]
		row = next(r for r in lst["rows"] if r["cells"][0] == xeh.name)
		self.assertEqual(row["route"], ["Form", "Xitoy Eksport Hujjati", xeh.name])
		self.assertEqual(row["cells"][1]["route"], ["Form", "Xitoy Eksport Paketi", paket])
		self.assertEqual(row["cells"][cols.index(frappe._("Holat"))], frappe._(xeh.status))
		self.assertTrue(row["cells"][cols.index(frappe._("Kimda"))])

	def test_ld_documents_with_holder(self):
		lst = _list(_section(self.ilb), "ld_all")
		self.assertTrue(lst["half"])
		cols = lst["columns"]
		row = next(r for r in lst["rows"] if r["cells"][0] == self.ld)
		self.assertEqual(row["route"], ["Form", "Logistic Documentation", self.ld])
		status = frappe.db.get_value("Logistic Documentation", self.ld, "status")
		self.assertEqual(row["cells"][cols.index(frappe._("Holat"))], frappe._(status))
		self.assertEqual(row["cells"][cols.index(frappe._("Kimda"))], frappe.utils.get_fullname(self.per))  # peregruz bosqichi

	def test_ld_holder_follows_step(self):
		from logistika.erp_for_logistics.doctype.logistic_documentation import logistic_documentation as m

		for status, user in ((m.TAYYORLASH, self.edc), (m.YETISHMAYDI, self.edc), (m.INVOICE, self.per)):
			frappe.db.set_value("Logistic Documentation", self.ld, "status", status)
			row = next(r for r in _list(_section(self.ilb), "ld_all")["rows"] if r["cells"][0] == self.ld)
			self.assertIn(frappe.utils.get_fullname(user), row["cells"], status)

	def test_finished_ld_without_pending_work_hidden(self):
		from logistika.erp_for_logistics.doctype.logistic_documentation import logistic_documentation as m

		frappe.db.set_value("Logistic Documentation", self.ld, {"status": m.YAKUN, "ed_tayyor": 1})
		rows = _list(_section(self.ilb), "ld_all")["rows"]
		self.assertFalse([r for r in rows if r["cells"][0] == self.ld])


for _name in [n for n in dir(TestKzRejaMashina) if n.startswith("test_")]:
	if _name not in vars(TestIlbYuklar):
		setattr(TestIlbYuklar, _name, None)
for _name in [n for n in dir(JarayonBase) if n.startswith("test_")]:
	if _name not in vars(TestIlbHujjatlar):
		setattr(TestIlbHujjatlar, _name, None)
