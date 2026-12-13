"""3D yuklash sxemasi KZ Ortish Rejasi'da (2026-12-05): joy — to'g'ridan quti; ko'p mijozli fura."""

import frappe
from logistika.testing import LogistikaTestCase as FrappeTestCase
from frappe.utils import today

from logistika.erp_for_logistics import kz_reja, load_optimizer
from logistika.erp_for_logistics.doctype.order_detail.test_order_detail import make_order_detail
from logistika.erp_for_logistics.ombor_ledger import pull_for_kz_loading
from logistika.erp_for_logistics.tests.utils import ensure_ombor, make_order, setup_logistika_settings

KZ = "01KZ3D"
C1, C2 = "_T 3D1", "_T 3D2"


def box(part, joy_soni, dona=0, dims=True):
	row = {"part_name": part, "quantity": dona, "total_boxes": joy_soni, "net_weight": 100 * joy_soni, "volume_cbm": joy_soni}
	if dims:
		row.update(uzunlik=100, kenglik=100, balandlik=100, birlik="sm")
	return row


def truck_type(name, length=1360, width=245, height=270, tonna=20):
	if not frappe.db.exists("Truck Type", name):
		frappe.get_doc(
			{"doctype": "Truck Type", "davlat": "KZ", "turi": name, "tonna": tonna, "kub": 90, "ichki_uzunlik": length, "ichki_kenglik": width, "ichki_balandlik": height}
		).insert(ignore_permissions=True, set_name=name)
	return name


class TestReja3D(FrappeTestCase):
	def setUp(self):
		frappe.db.savepoint("r3d")
		setup_logistika_settings()
		self.ombor = ensure_ombor()
		self.order_a = make_order()
		self.order_b = make_order(kliyent="_T 3D Boshqa")
		self.tt = truck_type("_T KZ 3D")

	def tearDown(self):
		frappe.db.rollback(save_point="r3d")

	def od(self, order, plate, rows):
		return make_order_detail(order.name, xitoy_mashina_nomeri=plate, pekin_list=rows)

	def dispatch(self, order, tt=None):
		return frappe.get_doc(
			{"doctype": "Truck Dispatch", "hujjat_sanasi": today(), "order": order.name, "mashina_raqami": KZ, "truck_type": tt or self.tt, "tonna": 20, "kub": 90}
		).insert(ignore_permissions=True)

	def plan(self, submit=False, reja=None):
		rows = kz_reja.plan_rows(kz_truck=KZ)
		for r in rows:
			if reja is not None:
				r["reja_miqdor"] = reja
		doc = frappe.get_doc({"doctype": "KZ Ortish Rejasi", "sana": today(), "kz_truck": KZ, "yuklar": rows}).insert(ignore_permissions=True)
		if submit:
			doc.submit()
		return doc

	def intake(self, od, part, joy_soni, plate):
		frappe.get_doc(
			{
				"doctype": "Warehouse Intake",
				"sana": today(),
				"fura": plate,
				"ombor": self.ombor,
				"items": [{"order": od.name, "part_name": part, "quantity": joy_soni, "fakt_qty": joy_soni, "net_weight": 100 * joy_soni, "volume_cbm": joy_soni}],
			}
		).insert(ignore_permissions=True).submit()

	def test_reja_boxes_equal_joy(self):
		self.od(self.order_a, C1, [box("P1", 3, dona=300)])
		self.dispatch(self.order_a)
		result = load_optimizer.get_load_plan_for_reja(self.plan().name)
		self.assertEqual(result["summary"]["boxes_total"], 3)

	def test_reja_multi_client_without_order(self):
		od1 = self.od(self.order_a, C1, [box("P1", 3)])
		od2 = self.od(self.order_b, C2, [box("P2", 2)])
		self.dispatch(self.order_a)
		self.dispatch(self.order_b)
		plan = self.plan()
		self.assertFalse(plan.order)
		result = load_optimizer.get_load_plan_for_reja(plan.name)
		self.assertEqual({p["color_key"] for p in result["placed"]}, {od1.name, od2.name})

	def test_fractional_joy(self):
		self.od(self.order_a, C1, [box("P1", 2.4), box("P2", 0.4)])
		self.dispatch(self.order_a)
		result = load_optimizer.get_load_plan_for_reja(self.plan().name)
		self.assertEqual(result["summary"]["boxes_total"], 2)
		self.assertEqual([(s["part_name"], s["reason"]) for s in result["skipped"]], [("P2", "fraction")])

	def test_missing_dims_skipped(self):
		self.od(self.order_a, C1, [box("P1", 2, dims=False)])
		self.dispatch(self.order_a)
		result = load_optimizer.get_load_plan_for_reja(self.plan().name)
		self.assertEqual(result["skipped"][0]["reason"], "no_matching_product")

	def test_cache_and_stale(self):
		self.od(self.order_a, C1, [box("P1", 3)])
		self.dispatch(self.order_a)
		plan = self.plan()
		self.assertFalse(load_optimizer.get_load_plan_for_reja(plan.name)["stale"])
		self.assertTrue(frappe.db.get_value("KZ Ortish Rejasi", plan.name, "yuklash_sxemasi"))
		frappe.db.set_value("KZ Ortish Rejasi Item", plan.yuklar[0].name, "reja_miqdor", 2)
		self.assertTrue(load_optimizer.get_load_plan_for_reja(plan.name)["stale"])
		fresh = load_optimizer.get_load_plan_for_reja(plan.name, recompute=1)
		self.assertFalse(fresh["stale"])
		self.assertEqual(fresh["summary"]["boxes_total"], 2)

	def test_amended_plan_does_not_inherit_cache(self):
		self.od(self.order_a, C1, [box("P1", 3)])
		self.dispatch(self.order_a)
		plan = self.plan(submit=True)
		load_optimizer.get_load_plan_for_reja(plan.name)
		plan.reload()
		plan.cancel()
		amended = frappe.copy_doc(plan, ignore_no_copy=False)  # UI amend no_copy'ni hisobga oladi
		amended.amended_from = plan.name
		amended.docstatus = 0
		amended.insert(ignore_permissions=True)
		self.assertFalse(amended.yuklash_sxemasi)
		self.assertFalse(amended.yuklash_sxemasi_imzo)

	def test_cache_source_is_live_doc(self):
		self.od(self.order_a, C1, [box("P1", 3)])
		self.dispatch(self.order_a)
		plan = self.plan()
		load_optimizer.get_load_plan_for_reja(plan.name)
		plan.reload()
		plan.submit()
		self.assertEqual(load_optimizer.get_load_plan_for_reja(plan.name)["source"]["docstatus"], 1)

	def test_kz_truck_change_makes_cache_stale(self):
		self.od(self.order_a, C1, [box("P1", 3)])
		self.dispatch(self.order_a)
		plan = self.plan()
		load_optimizer.get_load_plan_for_reja(plan.name)
		frappe.db.set_value("KZ Ortish Rejasi", plan.name, "kz_truck", "01KZBOSHQA")
		self.assertTrue(load_optimizer.get_load_plan_for_reja(plan.name)["stale"])

	def test_trim_unfitted_reduces_plan(self):
		self.od(self.order_a, C1, [box("P1", 3)])
		self.dispatch(self.order_a, tt=truck_type("_T KZ kichik", length=200, width=100, height=100))
		plan = self.plan()
		self.assertEqual(load_optimizer.get_load_plan_for_reja(plan.name)["summary"]["boxes_unfitted"], 1)
		result = load_optimizer.trim_unfitted(plan.name)
		self.assertEqual(result["summary"]["boxes_unfitted"], 0)
		self.assertEqual(frappe.db.get_value("KZ Ortish Rejasi Item", plan.yuklar[0].name, "reja_miqdor"), 2)
		plan.reload()
		plan.submit()
		with self.assertRaises(frappe.ValidationError):
			load_optimizer.trim_unfitted(plan.name)

	def test_kzl_with_plan_shows_plan(self):
		od = self.od(self.order_a, C1, [box("P1", 3)])
		self.intake(od, "P1", 3, C1)
		self.dispatch(self.order_a)
		plan = self.plan(submit=True, reja=2)
		rows = pull_for_kz_loading(kz_truck=KZ)
		kzl = frappe.get_doc(
			{"doctype": "KZ Truck Loading", "sana": today(), "kz_truck": KZ, "ombor": self.ombor, "yuklar": [{**r, "fakt_ortilgan": r["reja"]} for r in rows]}
		).insert(ignore_permissions=True)
		self.assertEqual(kzl.ortish_rejasi, plan.name)
		result = load_optimizer.get_load_plan_for_kz_truck_loading(kzl.name)
		self.assertEqual(result["summary"]["boxes_total"], 2)
		self.assertEqual(result["source"]["doctype"], "KZ Ortish Rejasi")

	def test_kzl_without_plan_uses_fakt_directly(self):
		od = self.od(self.order_a, C1, [box("P1", 2, dona=10)])
		self.intake(od, "P1", 2, C1)
		self.dispatch(self.order_a)
		rows = pull_for_kz_loading(kz_truck=KZ)
		kzl = frappe.get_doc(
			{"doctype": "KZ Truck Loading", "sana": today(), "kz_truck": KZ, "ombor": self.ombor, "yuklar": [{**r, "fakt_ortilgan": 2} for r in rows]}
		).insert(ignore_permissions=True)
		self.assertEqual(load_optimizer.get_load_plan_for_kz_truck_loading(kzl.name)["summary"]["boxes_total"], 2)

	def test_peregruz_rows_joy_direct(self):
		dims = frappe._dict(box("P1", 4, dona=40), gross_weight=0)
		from unittest.mock import patch

		with patch.object(load_optimizer, "_resolve_box_dimensions", return_value=dims):
			row = frappe._dict(name="r1", order="OD-X", part_name="P1", ichki_deklaratsiya=None, fakt_transload=3)
			boxes, skipped = load_optimizer._expand_rows([row], "fakt_transload")
		self.assertEqual(len(boxes), 3)
		self.assertEqual(skipped, [])


class TestPackingSpeed(FrappeTestCase):
	"""Bir xil qutilar ustunlarga guruhlanib joylanadi (2026-12-05: 600 joy — 28 s edi)."""

	def boxes(self, n, row="r"):
		return [
			{"id": f"{row}-{i + 1}", "order": "OD", "part_name": "P", "length_cm": 60, "width_cm": 40, "height_cm": 40, "weight_kg": 10, "color_key": "OD"}
			for i in range(n)
		]

	def test_many_boxes_fast_and_every_box_reported(self):
		import time

		tt = frappe._dict(name="T", ichki_uzunlik=1360, ichki_kenglik=245, ichki_balandlik=270, tonna=20)
		start = time.time()
		result = load_optimizer._run_py3dbp(tt, self.boxes(1000))
		self.assertLess(time.time() - start, 30)
		self.assertEqual(result["summary"]["boxes_placed"] + result["summary"]["boxes_unfitted"], 1000)
		self.assertEqual(len({p["id"] for p in result["placed"]}), result["summary"]["boxes_placed"])

	def test_expanded_boxes_inside_truck_and_not_overlapping(self):
		tt = frappe._dict(name="T", ichki_uzunlik=300, ichki_kenglik=245, ichki_balandlik=270, tonna=20)
		placed = load_optimizer._run_py3dbp(tt, self.boxes(60))["placed"]
		for p in placed:
			self.assertLessEqual(p["x_cm"] + p["length_cm"], 300 + 1e-6)
			self.assertLessEqual(p["y_cm"] + p["width_cm"], 245 + 1e-6)
			self.assertLessEqual(p["z_cm"] + p["height_cm"], 270 + 1e-6)
			self.assertAlmostEqual(p["length_cm"] * p["width_cm"] * p["height_cm"], 60 * 40 * 40)

		def overlap(a, b):
			return all(
				a[o] < b[o] + b[s] - 1e-6 and b[o] < a[o] + a[s] - 1e-6
				for o, s in (("x_cm", "length_cm"), ("y_cm", "width_cm"), ("z_cm", "height_cm"))
			)

		for i, a in enumerate(placed):
			for b in placed[i + 1 :]:
				self.assertFalse(overlap(a, b), (a["id"], b["id"]))


class TestPrisep3D(FrappeTestCase):
	"""Prisepli fura (2026-12-07): asosiy kuzov + orqasida prisep — ikkinchi yuk bo'linmasi o'z ichki
	o'lchamlari bilan. 3D sxemada prisep asosiy kuzovdan keyin (x o'qi bo'ylab, oraliq bilan) turadi."""

	def boxes(self, n):
		return [
			{"id": f"r-{i + 1}", "order": "OD", "part_name": "P", "length_cm": 100, "width_cm": 100, "height_cm": 100, "weight_kg": 10, "color_key": "OD"}
			for i in range(n)
		]

	def truck(self, **trailer):
		return frappe._dict(name="T", ichki_uzunlik=200, ichki_kenglik=200, ichki_balandlik=100, tonna=20, **trailer)

	def test_boxes_overflow_into_trailer(self):
		tt = self.truck(prisep=1, prisep_uzunlik=300, prisep_kenglik=200, prisep_balandlik=100, prisep_tonna=10)
		result = load_optimizer._run_py3dbp(tt, self.boxes(10))
		self.assertEqual(result["summary"]["boxes_placed"], 10)  # kuzovga 4, prisepga 6
		self.assertEqual(sorted(p["bin"] for p in result["placed"]).count("prisep"), 6)
		trailer = result["truck"]["trailer"]
		self.assertEqual((trailer["length_cm"], trailer["width_cm"], trailer["height_cm"]), (300, 200, 100))
		self.assertGreater(trailer["offset_cm"], 200)
		for p in result["placed"]:
			if p["bin"] == "prisep":
				self.assertGreaterEqual(p["x_cm"], trailer["offset_cm"] - 1e-6)
				self.assertLessEqual(p["x_cm"] + p["length_cm"], trailer["offset_cm"] + 300 + 1e-6)
			else:
				self.assertLessEqual(p["x_cm"] + p["length_cm"], 200 + 1e-6)
		self.assertEqual(result["summary"]["volume_used_pct"], 100.0)
		self.assertEqual(result["truck"]["max_weight_kg"], 30000)

	def test_no_trailer_unchanged(self):
		result = load_optimizer._run_py3dbp(self.truck(), self.boxes(10))
		self.assertIsNone(result["truck"]["trailer"])
		self.assertEqual(result["summary"]["boxes_placed"], 4)
		self.assertEqual({p["bin"] for p in result["placed"]}, {"fura"})

	def test_trailer_needs_dimensions(self):
		with self.assertRaises(frappe.ValidationError):
			load_optimizer._validate_bay_dimensions(self.truck(prisep=1, prisep_uzunlik=300))

	def setUp(self):
		frappe.db.savepoint("prisep3d")

	def tearDown(self):
		frappe.db.rollback(save_point="prisep3d")

	def test_truck_type_volume_includes_trailer(self):
		name = "_T KZ prisepli"
		doc = frappe.get_doc(
			{
				"doctype": "Truck Type", "davlat": "KZ", "turi": name, "tonna": 20, "kub": 10,
				"ichki_uzunlik": 200, "ichki_kenglik": 200, "ichki_balandlik": 100,
				"prisep": 1, "prisep_uzunlik": 300, "prisep_kenglik": 200, "prisep_balandlik": 100,
			}
		)
		doc.insert(ignore_permissions=True, set_name=name)
		self.assertAlmostEqual(doc.ichki_hajm, 10)
