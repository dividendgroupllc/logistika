"""Bitta KZ furada bir nechta mijoz (2026-12-01): bitta ortish rejasi va bitta ortish, ichida
har xil Order'lar yuki; LD har mijozga alohida o'zi yaratiladi. Ortishda qatorlar tonnasi, tarozi
farqi tonnada, Traccar ID (Truck Dispatch'ga o'tadi) va "Dosmotrga tushdi"."""

from unittest.mock import patch

import frappe
from logistika.testing import LogistikaTestCase as FrappeTestCase
from frappe.utils import today

from logistika.erp_for_logistics import kz_fura, kz_reja, omborchi
from logistika.erp_for_logistics.api import open_kz_trucks
from logistika.erp_for_logistics.ombor_ledger import pull_for_kz_loading
from logistika.erp_for_logistics.pipeline_status import resolve_order_details_for_kz_truck
from logistika.erp_for_logistics.tests import test_tannarx as base
from logistika.erp_for_logistics.tests.utils import make_order

KZ = base.KZ_A
PA, PB = "_T KM1", "_T KM2"


class TestKzKopMijoz(FrappeTestCase):
	setUp, tearDown = base.TestTannarx.setUp, base.TestTannarx.tearDown
	_od, _intake, _row = base.TestTannarx._od, base.TestTannarx._intake, base.TestTannarx._row

	def _setup(self, arrive=True):
		patch("logistika.erp_for_logistics.bosqich_xabar._queue").start()
		self.addCleanup(patch.stopall)
		self.order_b = make_order(kliyent="_T KM Mijoz B")
		self.od_a = self._od(10, xitoy_mashina_nomeri=PA)
		self.od_b = self._od(8, order=self.order_b, xitoy_mashina_nomeri=PB)
		for order in (self.order, self.order_b):
			frappe.get_doc(
				{"doctype": "Truck Dispatch", "hujjat_sanasi": today(), "order": order.name, "mashina_raqami": KZ, "tonna": 25, "kub": 90}
			).insert(ignore_permissions=True)
		if arrive:
			self._intake([(self.od_a, 100)], plate=PA)
			self._intake([(self.od_b, 100)], plate=PB)

	def _loading(self, submit=True, **values):
		doc = frappe.get_doc(
			{"doctype": "KZ Truck Loading", "sana": today(), "kz_truck": KZ, "yuklar": pull_for_kz_loading(kz_truck=KZ), **values}
		)
		for row in doc.yuklar:
			row.fakt_ortilgan = row.ombor_fakt
		doc.insert(ignore_permissions=True)
		if submit:
			doc.submit()
		return doc

	def test_open_truck_lists_both_clients(self):
		self._setup()
		truck = next(t for t in open_kz_trucks() if t["kz_truck"] == KZ)
		self.assertEqual([o["order"] for o in truck["orders"]], [self.order.name, self.order_b.name])

	def test_plan_covers_all_clients(self):
		self._setup(arrive=False)
		rows = kz_reja.plan_rows(kz_truck=KZ)
		self.assertEqual({r["order"] for r in rows}, {self.od_a.name, self.od_b.name})
		plan = frappe.get_doc({"doctype": "KZ Ortish Rejasi", "sana": today(), "kz_truck": KZ, "yuklar": rows}).insert(ignore_permissions=True)
		self.assertFalse(plan.order)
		self.assertEqual(plan.orderlar, f"{self.order.name}, {self.order_b.name}")
		self.assertAlmostEqual(plan.jami_tonna, 18)
		self.assertAlmostEqual(plan.toldirish_foiz, 72)  # 18 / 25 — ikkala mijoz bo'yicha

	def test_one_loading_for_two_clients_creates_lds(self):
		self._setup()
		doc = self._loading()
		self.assertEqual((doc.order, doc.orderlar), (None, f"{self.order.name}, {self.order_b.name}"))
		for order in (self.order.name, self.order_b.name):
			self.assertTrue(frappe.db.exists("Logistic Documentation", {"order": order, "kz_truck": KZ}), order)
			self.assertTrue(kz_fura.loaded(order, KZ))
		self.assertEqual(resolve_order_details_for_kz_truck(self.order.name, KZ), [self.od_a.name])
		self.assertEqual(resolve_order_details_for_kz_truck(self.order_b.name, KZ), [self.od_b.name])
		self.assertNotIn(KZ, kz_fura.open_trucks())

	def test_second_loading_for_same_client_blocked(self):
		self._setup()
		self._loading(submit=False)
		with self.assertRaises(frappe.DuplicateEntryError):
			self._loading(submit=False)

	def test_row_tonnage_and_scale_difference_in_tonnes(self):
		self._setup()
		doc = self._loading(submit=False, bosh_vazn=15, chiqish_vazn=33.5)
		self.assertAlmostEqual(sum(r.tonna for r in doc.yuklar), 18)
		self.assertAlmostEqual(doc.tarozi_yuk_vazni, 18.5)
		self.assertAlmostEqual(doc.tarozi_farq_tonna, 0.5)

	def test_gps_id_from_loading_goes_to_dispatch(self):
		self._setup()
		self._loading(gps_device_id=" 864512 ")
		for order in (self.order.name, self.order_b.name):
			self.assertEqual(frappe.db.get_value("Truck Dispatch", {"order": order, "mashina_raqami": KZ}, "gps_device_id"), "864512")

	def test_mark_customs_inspection(self):
		self._setup()
		draft = self._loading(submit=False)
		with self.assertRaises(frappe.ValidationError):
			omborchi.mark_dosmotr(draft.name)  # hali ortilmagan
		draft.submit()
		omborchi.mark_dosmotr(draft.name)
		vaqt, kim = frappe.db.get_value("KZ Truck Loading", draft.name, ["dosmotr_vaqti", "dosmotr_belgiladi"])
		self.assertTrue(vaqt)
		self.assertEqual(kim, frappe.session.user)
		with self.assertRaises(frappe.ValidationError):
			omborchi.mark_dosmotr(draft.name)

	def test_dispatch_fill_counts_other_clients(self):
		self._setup(arrive=False)
		td = frappe.get_doc("Truck Dispatch", {"order": self.order_b.name, "mashina_raqami": KZ})
		td.append("xitoy_furalar", {"china_truck": PB})
		td.save(ignore_permissions=True)
		self.assertAlmostEqual(td.boshqa_mijozlar_tonna, 10)  # A mijozning yuki
		self.assertAlmostEqual(td.toldirish_foiz, 72)  # (8 + 10) / 25

	# ---------- Ortishga ruxsat (Ombor Holati) ----------
	def test_client_stock_and_loading_permission(self):
		from logistika.erp_for_logistics import ortish_ruxsati
		from logistika.erp_for_logistics.doctype.truck_dispatch.truck_dispatch import china_trucks
		from logistika.erp_for_logistics.tests.test_ld_jarayon import ensure_user

		self._setup()
		kliyent_b = self.order_b.kliyent
		row = next(c for c in ortish_ruxsati.client_stock() if c["kliyent"] == kliyent_b)
		self.assertEqual((row["ruxsat"], row["tonna"], [i["part_name"] for i in row["tovarlar"]]), (True, 8, ["P0"]))

		outsider = ensure_user("_t_ruxsat_yoq@example.com", "Omborchi")
		frappe.set_user(outsider)
		with self.assertRaises(frappe.PermissionError):
			ortish_ruxsati.set_client_permission(kliyent_b, 0)
		frappe.set_user("Administrator")

		ortish_ruxsati.set_client_permission(kliyent_b, 0)
		self.assertFalse(next(c for c in ortish_ruxsati.client_stock() if c["kliyent"] == kliyent_b)["ruxsat"])
		self.assertEqual({r["order"] for r in pull_for_kz_loading(kz_truck=KZ)}, {self.od_a.name})  # B tortilmaydi
		self.assertEqual(china_trucks(self.order_b.name), [])  # Truck Dispatch topmaydi
		ortish_ruxsati.set_client_permission(kliyent_b, 1)
		self.assertEqual({r["order"] for r in pull_for_kz_loading(kz_truck=KZ)}, {self.od_a.name, self.od_b.name})

	# ---------- Order tarixi (Yuklar kuzatuvi) ----------
	def test_order_history_lists_documents_and_stages(self):
		from logistika.erp_for_logistics import order_tarixi

		# Testlarda Frappe forma tarixini (Version) yozmaydi — bu yerda prod'dagidek yozilsin.
		from logistika.testing import prod_like

		with prod_like():
			self._setup()
			loading = self._loading()
		omborchi.mark_dosmotr(loading.name)
		events = order_tarixi.timeline(self.order.name)
		seen = {(e["doctype"], e["hodisa"]) for e in events}
		self.assertIn(("Order", "yaratildi"), seen)
		self.assertIn(("KZ Truck Loading", "tasdiqlandi"), seen)
		self.assertIn(("Warehouse Intake", "tasdiqlandi"), seen)
		self.assertIn(("KZ Truck Loading", f"{KZ} KZ furasi dosmotrga tushdi"), seen)
		self.assertIn(("Order Detail", f"{PA} furasi omborga keldi"), seen)
		self.assertTrue(any(e["doctype"] == "Order Detail" and e["hodisa"].startswith("Status") for e in events))
		self.assertEqual([e["vaqt"] for e in events], sorted(e["vaqt"] for e in events))
		self.assertNotIn(self.od_b.name, {e["name"] for e in events})  # boshqa mijoz yuki emas
