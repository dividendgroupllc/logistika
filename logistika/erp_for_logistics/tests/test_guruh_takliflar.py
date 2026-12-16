"""Guruh takliflari (2026-12-16, WeChat "New Logistic company 1"):
1) KZ Transit — "Yo'lga chiqqan vaqt" tugma bosilgan vaqt edi; kech kiritilsa haqiqiy chiqish vaqtiga
   to'g'rilanadi, shu furadagi boshqa mijozlarning transitlari ham;
2) Mening ishim (Tashqi logistika) — bitta KZ furada bir nechta mijoz: bitta qator (Order'lar ichida);
3) Truck Dispatch "Omborga kirish sanasi" — qo'lda edi, ko'pi bo'sh: KZ fura omborda tortilganda
   (bo'sh vazn) yoki ortish tasdiqlanganda yoziladi."""

import frappe
from frappe.utils import add_days, add_to_date, get_datetime, now_datetime, today

from logistika.erp_for_logistics import ish_stoli, kz_reja
from logistika.erp_for_logistics.doctype.order_detail.test_order_detail import make_order_detail
from logistika.erp_for_logistics.tests.utils import make_order, setup_logistika_settings
from logistika.testing import LogistikaTestCase as FrappeTestCase

KZ = "_T GT KZ1"
TD = "Truck Dispatch"


def _list(section, key):
	return next(lst for lst in section["lists"] if lst.get("key") == key)


class TestGuruhTakliflar(FrappeTestCase):
	def setUp(self):
		frappe.db.savepoint("guruh")
		setup_logistika_settings()
		self.o1 = make_order(kliyent="_T GT Mijoz1")
		self.o2 = make_order(kliyent="_T GT Mijoz2")
		for o in (self.o1, self.o2):
			make_order_detail(o.name, furalar=[{"xitoy_mashina_nomeri": f"_T GT CN {o.name[-4:]}", "taxminiy_tonna": 10}])

	def tearDown(self):
		frappe.set_user("Administrator")
		frappe.db.rollback(save_point="guruh")

	def transit(self, name, order, when=None, holati="Yo'lda"):
		frappe.get_doc(
			{"doctype": "KZ Transit", "name": name, "sana": today(), "order": order, "kz_truck": KZ, "holati": holati,
				"yolga_chiqqan_vaqt": when}
		).db_insert()
		return name

	# ---------- 1) haqiqiy chiqish vaqti ----------
	def test_departure_time_is_editable(self):
		meta = frappe.get_meta("KZ Transit")
		self.assertFalse(meta.get_field("yolga_chiqqan_vaqt").read_only)

	def test_corrected_departure_time_applies_to_truck_siblings(self):
		pressed = add_to_date(now_datetime(), hours=-3)
		self.transit("_T GT KZT1", self.o1.name, pressed)
		self.transit("_T GT KZT2", self.o2.name, pressed)
		real = add_days(now_datetime(), -2).replace(microsecond=0)
		doc = frappe.get_doc("KZ Transit", "_T GT KZT1")
		doc.yolga_chiqqan_vaqt = real
		doc.save(ignore_permissions=True)
		self.assertEqual(get_datetime(frappe.db.get_value("KZ Transit", "_T GT KZT2", "yolga_chiqqan_vaqt")), real)

	def test_departure_time_cannot_be_in_future(self):
		self.transit("_T GT KZT1", self.o1.name, add_to_date(now_datetime(), hours=-3))
		doc = frappe.get_doc("KZ Transit", "_T GT KZT1")
		doc.yolga_chiqqan_vaqt = add_days(now_datetime(), 1)
		with self.assertRaises(frappe.ValidationError):
			doc.save(ignore_permissions=True)

	def test_departure_time_not_set_before_departure(self):
		self.transit("_T GT KZT1", self.o1.name, None, holati="Jo'nashga tayyor")
		doc = frappe.get_doc("KZ Transit", "_T GT KZT1")
		doc.yolga_chiqqan_vaqt = add_days(now_datetime(), -1)
		with self.assertRaises(frappe.ValidationError):
			doc.save(ignore_permissions=True)

	# ---------- 2) bitta fura — bitta qator ----------
	def test_group_by_truck_merges_rows_of_one_truck(self):
		rows = [
			ish_stoli.row([KZ, "O1", "Yo'lda"], ["Form", "KZ Transit", "T1"], ""),
			ish_stoli.row(["_T BOSHQA", "O3", "Yo'lda"], ["Form", "KZ Transit", "T3"], ""),
			ish_stoli.row([KZ, "O2", "Yo'lda"], ["Form", "KZ Transit", "T2"], "red"),
		]
		out = ish_stoli.group_by_truck(rows)
		self.assertEqual([r["cells"][0] for r in out], [KZ, "_T BOSHQA"])
		merged = out[0]
		self.assertEqual(merged["cells"][1], [{"t": "O1", "route": ["Form", "KZ Transit", "T1"]}, {"t": "O2", "route": ["Form", "KZ Transit", "T2"]}])
		self.assertEqual(merged["cells"][2], "Yo'lda")  # bir xil qiymat — bitta
		self.assertEqual(merged["tone"], "red")
		self.assertIsNone(merged["route"])
		self.assertEqual(out[1], rows[1])  # bitta mijozli fura o'zgarmaydi

	def test_road_list_shows_one_row_per_truck_with_actions_for_all(self):
		when = add_days(now_datetime(), -1)
		self.transit("_T GT KZT1", self.o1.name, when)
		self.transit("_T GT KZT2", self.o2.name, when)
		road = _list(ish_stoli._tlb(), "road")
		mine = [r for r in road["rows"] if r["cells"][0] == KZ]
		self.assertEqual(len(mine), 1)
		self.assertEqual(sorted(x["t"] for x in mine[0]["cells"][1]), sorted([self.o1.name, self.o2.name]))
		gps = next(a for a in mine[0]["cells"][-1] if a.get("action") == "gps")
		self.assertEqual(sorted(gps["args"]["kz_transit_names"]), ["_T GT KZT1", "_T GT KZT2"])
		blocked = [r for r in _list(ish_stoli._tlb(), "blocked")["rows"] if r["cells"][0] == KZ]
		self.assertEqual(len(blocked), 1)

	def test_desk_actions_run_for_every_transit_of_truck(self):
		js = open(frappe.get_app_path("logistika", "erp_for_logistics", "page", "ish_stoli", "ish_stoli.js")).read()
		self.assertIn("kz_transit_names", js)

	# ---------- 3) omborga kirish sanasi ----------
	def dispatch(self, name, order, sana=None):
		frappe.get_doc({"doctype": TD, "name": name, "order": order, "mashina_raqami": KZ, "omborga_kirish_sanasi": sana}).db_insert()
		return name

	def test_loading_fills_empty_dispatch_arrival_date(self):
		self.dispatch("_T GT TD1", self.o1.name)
		self.dispatch("_T GT TD2", self.o2.name, add_days(today(), -5))  # qo'lda yozilgan — tegilmaydi
		day = add_days(today(), -1)
		loading = frappe._dict(order=None, orderlar=f"{self.o1.name}, {self.o2.name}", kz_truck=KZ, sana=day, bosh_vazn=15, docstatus=0)
		kz_reja.fill_td_arrival(loading)
		self.assertEqual(str(frappe.db.get_value(TD, "_T GT TD1", "omborga_kirish_sanasi")), str(day))
		self.assertEqual(str(frappe.db.get_value(TD, "_T GT TD2", "omborga_kirish_sanasi")), str(add_days(today(), -5)))

	def test_not_weighed_draft_does_not_fill(self):
		self.dispatch("_T GT TD1", self.o1.name)
		loading = frappe._dict(order=self.o1.name, orderlar=None, kz_truck=KZ, sana=today(), bosh_vazn=0, docstatus=0)
		kz_reja.fill_td_arrival(loading)
		self.assertFalse(frappe.db.get_value(TD, "_T GT TD1", "omborga_kirish_sanasi"))

	def test_loading_controller_calls_fill(self):
		src = open(frappe.get_app_path("logistika", "erp_for_logistics", "doctype", "kz_truck_loading", "kz_truck_loading.py")).read()
		self.assertIn("kz_reja.fill_td_arrival(self)", src)
		patches = open(frappe.get_app_path("logistika", "patches.txt")).read()
		self.assertIn("logistika.patches.v1_1.td_omborga_kirish", patches)

	def test_backfill_patch_uses_submitted_loadings(self):
		from logistika.patches.v1_1 import td_omborga_kirish

		self.dispatch("_T GT TD1", self.o1.name)
		day = add_days(today(), -3)
		frappe.get_doc(
			{"doctype": "KZ Truck Loading", "name": "_T GT KZL1", "kz_truck": KZ, "order": self.o1.name, "sana": day, "docstatus": 1}
		).db_insert()
		td_omborga_kirish.execute()
		self.assertEqual(str(frappe.db.get_value(TD, "_T GT TD1", "omborga_kirish_sanasi")), str(day))
