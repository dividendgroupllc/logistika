""""Mening ishim" — Broker, Ichki logistika (Xitoy eksport hujjati), Tashqi logistika bo'limlari oxirgi
tizim bo'yicha (2026-12-08): har harakat — alohida ro'yxat, ostida "nima qilish kerak" izohi; ko'rsatkich
bosilsa o'sha ro'yxatga o'tadi; eksport hujjatlari paket (Order + KZ fura) bo'yicha; ILB'da pekin list
kutayotgan Xitoy furalar; TLB'da KZ Transit ochilmagan ortishlar va yo'ldagi furalar (necha kun, GPS)."""

import frappe
from logistika.testing import LogistikaTestCase as FrappeTestCase
from frappe.utils import add_days, now_datetime, today

from logistika.erp_for_logistics import ish_stoli, xeh_paket
from logistika.erp_for_logistics.doctype.order_detail.test_order_detail import make_order_detail
from logistika.erp_for_logistics.tests.utils import make_order, setup_logistika_settings

KZ = "_T ISR KZ1"


class TestIshStoliRollar(FrappeTestCase):
	def setUp(self):
		frappe.db.savepoint("ish_rol")
		setup_logistika_settings()
		self.order = make_order(kliyent="_T ISR Mijoz")
		self.od = make_order_detail(self.order.name, furalar=[{"xitoy_mashina_nomeri": "_T ISR CN1", "taxminiy_tonna": 20}])

	def tearDown(self):
		frappe.db.rollback(save_point="ish_rol")

	def _xeh(self, name, status, **extra):
		frappe.get_doc({"doctype": "Xitoy Eksport Hujjati", "name": name, "order": self.order.name, "status": status, **extra}).db_insert()
		return xeh_paket.ensure(self.order.name, KZ, name)

	@staticmethod
	def _list(section, key):
		return next(lst for lst in section["lists"] if lst.get("key") == key)

	# ---------- umumiy shablon ----------
	def test_lists_have_key_and_hint_and_kpis_point_to_lists(self):
		for builder in (ish_stoli._br, ish_stoli._ilb, ish_stoli._tlb):
			s = builder()
			keys = {lst["key"] for lst in s["lists"]}
			for lst in s["lists"]:
				self.assertTrue(lst["key"] and lst["hint"], (builder.__name__, lst["title"]))
			for k in s["kpis"]:
				if k.get("target"):
					self.assertIn(k["target"], keys, (builder.__name__, k["key"]))

	def test_waiting_days_tone(self):
		self.assertEqual(ish_stoli._wait_tone(0), "")
		self.assertEqual(ish_stoli._wait_tone(3), "amber")
		self.assertEqual(ish_stoli._wait_tone(7), "red")

	# ---------- Broker ----------
	def test_broker_queue_by_package(self):
		paket = self._xeh("_T ISR XEH1", "Brokerda")
		self._xeh("_T ISR XEH2", "Qoralama")
		rows = self._list(ish_stoli._br(), "queue")["rows"]
		row = next(r for r in rows if r["cells"][0] == paket)
		self.assertEqual(row["route"], ["Form", "Xitoy Eksport Paketi", paket])
		self.assertEqual(row["cells"][1:4], [self.order.name, KZ, frappe._("{0} / {1} zavod").format(1, 2)])

	def test_broker_sees_requested_documents_with_reason(self):
		self._xeh("_T ISR XEH3", "Qo'shimcha hujjat kerak")
		frappe.get_doc(
			{"doctype": "Xitoy Eksport Qaytarish", "parent": "_T ISR XEH3", "parenttype": "Xitoy Eksport Hujjati", "parentfield": "qaytarishlar", "idx": 1, "sabab": "Dosmotr"}
		).db_insert()
		rows = self._list(ish_stoli._br(), "returned")["rows"]
		row = next(r for r in rows if r["cells"][0] == "_T ISR XEH3")
		self.assertIn("Dosmotr", row["cells"])

	# ---------- Ichki logistika ----------
	def test_ilb_lists_split_by_action(self):
		send = self._xeh("_T ISR XEH4", "Qoralama")
		s = ish_stoli._ilb()
		self.assertIn(send, [r["cells"][0] for r in self._list(s, "send")["rows"]])
		self.assertNotIn(send, [r["cells"][0] for r in self._list(s, "payer")["rows"]])
		frappe.db.set_value("Xitoy Eksport Hujjati", "_T ISR XEH4", "status", "To'lovchi tanlanmoqda")
		xeh_paket.sync_status(frappe.get_doc("Xitoy Eksport Hujjati", "_T ISR XEH4"))
		s = ish_stoli._ilb()
		self.assertIn(send, [r["cells"][0] for r in self._list(s, "payer")["rows"]])
		self.assertNotIn("Xitoy Eksport Hujjati", [a["route"][1] for a in s["actions"] if a["route"][0] == "Form"])

	def test_ilb_sees_china_trucks_without_pekin_list(self):
		rows = self._list(ish_stoli._ilb(), "pekin")["rows"]
		row = next(r for r in rows if r["cells"][2] == "_T ISR CN1")
		self.assertEqual(row["route"], ["Form", "Order Detail", self.od.name])
		frappe.get_doc({"doctype": "Ichki Deklaratsiya", "name": "_T ISR ID1", "order_detail": self.od.name, "order": self.order.name, "xitoy_mashina_nomeri": "_T ISR CN1"}).db_insert()
		self.assertNotIn("_T ISR CN1", [r["cells"][2] for r in self._list(ish_stoli._ilb(), "pekin")["rows"]])

	# ---------- Tashqi logistika ----------
	def test_tlb_sees_loading_without_transit(self):
		frappe.get_doc({"doctype": "KZ Truck Loading", "name": "_T ISR KTL1", "order": self.order.name, "kz_truck": KZ, "sana": today(), "docstatus": 1}).db_insert()
		rows = self._list(ish_stoli._tlb(), "no_transit")["rows"]
		self.assertIn(KZ, [r["cells"][0] for r in rows])
		frappe.get_doc({"doctype": "KZ Transit", "name": "_T ISR KZT1", "order": self.order.name, "kz_truck": KZ, "holati": "Jo'nashga tayyor"}).db_insert()
		self.assertNotIn(KZ, [r["cells"][0] for r in self._list(ish_stoli._tlb(), "no_transit")["rows"]])

	def test_tlb_road_list_days_and_gps(self):
		frappe.get_doc(
			{"doctype": "KZ Transit", "name": "_T ISR KZT2", "order": self.order.name, "kz_truck": KZ, "holati": "Yo'lda", "gps_offline": 1, "yolga_chiqqan_vaqt": add_days(now_datetime(), -4)}
		).db_insert()
		row = next(r for r in self._list(ish_stoli._tlb(), "road")["rows"] if r["cells"][0] == KZ)
		self.assertIn(frappe._("{0} kun").format(4), row["cells"])
		self.assertEqual(row["tone"], "amber")
		self.assertNotIn("Logistic Documentation", [a["route"][1] for a in ish_stoli._tlb()["actions"]])

	def test_page_renders_hint_and_kpi_target(self):
		js = open(frappe.get_app_path("logistika", "erp_for_logistics", "page", "ish_stoli", "ish_stoli.js")).read()
		self.assertIn("l.hint", js)
		self.assertIn("data-target", js)
