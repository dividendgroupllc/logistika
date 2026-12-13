"""Pekin list bitta oynada (2026-12-02): Order Detail'dan fura + zavod tanlanadi, fayl Kimi orqali
o'qiladi va saqlanadi — Ichki Deklaratsiya (fura + zavod + pekin list raqami) o'zi yaratiladi;
bitta zavodning bir nechta pekin listi bo'lishi mumkin (2026-12-02). Zavod Order'da bo'lmasa
Order'ga qo'shiladi; Order Detail'dagi "Zavodlar" — yuklangan pekin listlardan."""

import json

import frappe
from logistika.testing import LogistikaTestCase as FrappeTestCase

from logistika.erp_for_logistics import pekin_yuklash, zavodlar
from logistika.erp_for_logistics.doctype.order_detail.test_order_detail import make_order_detail
from logistika.erp_for_logistics.tests import test_tannarx as base
from logistika.erp_for_logistics.tests.utils import ensure_customer, make_order

PLATE = "_T PY1"
ID = "Ichki Deklaratsiya"


def rows(tonnes, name="P"):
	return [{"part_name": name, "quantity": 10, "total_boxes": 5, "gross_weight": tonnes * 1000, "volume_cbm": tonnes * 3, "begona": "x"}]


class TestPekinYuklash(FrappeTestCase):
	setUp, tearDown = base.TestTannarx.setUp, base.TestTannarx.tearDown

	def _zavod(self, name):
		group = frappe.db.get_single_value("Logistika Settings", "postavshik_customer_group")
		return ensure_customer(name, "+8613800138001", group)

	def _od(self):
		self.z1, self.z2 = self._zavod("_T PY Zavod 1"), self._zavod("_T PY Zavod 2")
		self.order2 = make_order(kliyent="_T PY Mijoz", zavodlar=[{"zavod": self.z1}])
		return make_order_detail(self.order2.name, xitoy_mashina_nomeri=PLATE, xitoy_haydovchi=self.driver)

	def _save(self, od, zavod, tonnes, replace=0, name="P", raqam="PL-1"):
		return pekin_yuklash.save(od.name, PLATE, zavod, json.dumps(rows(tonnes, name)), replace, raqam)

	def test_upload_per_factory_creates_lists_and_fills_factories(self):
		od = self._od()
		first = self._save(od, self.z1, 4)
		self.assertEqual((first["qatorlar"], first["jami_tonna"], first["jami_kub"]), (1, 4, 12))
		self._save(od, self.z2, 6)  # Order'da yo'q zavod — o'zi qo'shiladi
		self.assertEqual([r.zavod for r in frappe.get_doc("Order", self.order2.name).zavodlar], [self.z1, self.z2])
		od.reload()
		self.assertEqual([r.zavod for r in od.zavodlar], [self.z1, self.z2])
		self.assertAlmostEqual(od.furalar[0].fakt_tonna, 10)
		lists = pekin_yuklash.uploaded(od.name)
		self.assertEqual([(r["fura"], r["zavod"], r["jami_tonna"]) for r in lists], [(PLATE, self.z1, 4), (PLATE, self.z2, 6)])
		decl = frappe.get_doc(ID, first["name"])
		self.assertEqual((decl.xitoy_postavshik, decl.pekin_list[0].part_name), (self.z1, "P"))

	def test_reupload_asks_then_replaces(self):
		od = self._od()
		first = self._save(od, self.z1, 4)
		again = self._save(od, self.z1, 9, name="Yangi")
		self.assertEqual(again, {"exists": first["name"], "qatorlar": 1})
		self.assertAlmostEqual(frappe.db.get_value(ID, first["name"], "jami_tonna"), 4)  # o'zgarmadi
		replaced = self._save(od, self.z1, 9, replace=1, name="Yangi")
		self.assertEqual(replaced["name"], first["name"])
		doc = frappe.get_doc(ID, first["name"])
		self.assertEqual([r.part_name for r in doc.pekin_list], ["Yangi"])
		self.assertAlmostEqual(doc.jami_tonna, 9)

	def test_rejects_non_factory_and_bad_input(self):
		od = self._od()
		with self.assertRaises(frappe.ValidationError):
			self._save(od, self.order2.kliyent, 1)  # mijoz — zavod emas
		with self.assertRaises(frappe.ValidationError):
			pekin_yuklash.save(od.name, PLATE, self.z1, "[]", 0, "PL-1")  # bo'sh fayl
		with self.assertRaises(frappe.ValidationError):
			pekin_yuklash.save(od.name, "_T BOSHQA", self.z1, json.dumps(rows(1)), 0, "PL-1")  # furalarda yo'q
		self.assertFalse(frappe.db.exists(ID, {"order_detail": od.name}))
		self.assertEqual([r.zavod for r in frappe.get_doc("Order", self.order2.name).zavodlar], [self.z1])

	def test_single_factory_list_saved_without_number(self):
		"""Raqam ixtiyoriy (2026-12-05) — faylda bo'lmasa ham saqlanadi; qayta yuklansa so'raladi."""
		od = self._od()
		first = self._save(od, self.z1, 4, raqam="  ")
		self.assertFalse(frappe.db.get_value(ID, first["name"], "pekin_raqami"))
		self.assertEqual(self._save(od, self.z1, 5, raqam=None), {"exists": first["name"], "qatorlar": 1})

	def test_deleting_list_updates_factories(self):
		od = self._od()
		self._save(od, self.z1, 4)
		second = self._save(od, self.z2, 6)
		frappe.delete_doc(ID, second["name"], ignore_permissions=True)
		self.assertEqual([r.zavod for r in od.reload().zavodlar], [self.z1])
		self.assertAlmostEqual(od.furalar[0].fakt_tonna, 4)

	def test_factory_search_lists_order_factories_first(self):
		od = self._od()
		self._zavod("_T PY Zavod 2")
		found = [r[0] for r in pekin_yuklash.zavod_search("Customer", "_T PY Zavod", "name", 0, 20, {"order": od.order})]
		self.assertEqual(found[:2], [self.z1, self.z2])
		self.assertNotIn(self.order2.kliyent, [r[0] for r in pekin_yuklash.zavod_search("Customer", "_T PY", "name", 0, 50, {"order": od.order})])

	def test_factory_of_saved_list_cannot_change(self):
		"""Saqlangan pekin listda zavodni almashtirib, boshqa zavod faylini qo'shib bo'lmaydi
		(prod 2026-12-02: 3 zavod qatorlari bitta pekin listga tushib, hammasi oxirgi zavodda qoldi)."""
		od = self._od()
		first = self._save(od, self.z1, 4)
		zavodlar.add_to_order(self.order2.name, self.z2)
		doc = frappe.get_doc(ID, first["name"])
		doc.xitoy_postavshik = self.z2
		with self.assertRaises(frappe.ValidationError):
			doc.save(ignore_permissions=True)
		self.assertEqual(frappe.db.get_value(ID, first["name"], "xitoy_postavshik"), self.z1)

	def test_same_factory_several_lists_by_number(self):
		"""Bitta zavod, bitta fura — ikki pekin list (raqami har xil); zavod tanlovda qoladi."""
		od = self._od()
		first = self._save(od, self.z1, 4, raqam="PL-1")
		second = self._save(od, self.z1, 6, raqam="PL-2")
		self.assertNotEqual(first["name"], second["name"])
		self.assertEqual(self._save(od, self.z1, 9, raqam="PL-2"), {"exists": second["name"], "qatorlar": 1})
		lists = pekin_yuklash.uploaded(od.name)
		self.assertEqual([(r["zavod"], r["pekin_raqami"], r["jami_tonna"]) for r in lists], [(self.z1, "PL-1", 4), (self.z1, "PL-2", 6)])
		self.assertAlmostEqual(od.reload().furalar[0].fakt_tonna, 10)
		self.assertEqual([r.zavod for r in od.zavodlar], [self.z1])
		search = [r[0] for r in pekin_yuklash.zavod_search("Customer", "_T PY Zavod", "name", 0, 20, {"order": od.order, "order_detail": od.name, "fura": PLATE})]
		self.assertEqual(search[0], self.z1)  # yana pekin list qo'shsa bo'ladi
		query = [r[0] for r in zavodlar.zavod_query("Customer", "", "name", 0, 20, {"order_detail": od.name, "fura": PLATE})]
		self.assertIn(self.z1, query)
		dup = frappe.get_doc({"doctype": ID, "order_detail": od.name, "xitoy_mashina_nomeri": PLATE, "xitoy_postavshik": self.z1, "pekin_raqami": "PL-1", "pekin_list": rows(1)})
		with self.assertRaises(frappe.DuplicateEntryError):
			dup.insert(ignore_permissions=True)

	# ---------- Mix zakaz (2026-12-02): bitta Loading List — har qatorga zavod ----------
	def _mix(self):
		od = self._od()
		order = frappe.get_doc("Order", self.order2.name)
		order.append("zavodlar", {"zavod": self.z2})
		order.mix_zakaz = 1
		order.save(ignore_permissions=True)
		return od

	def _mix_rows(self, *spec):
		return json.dumps([{**rows(t, name)[0], "zavod": z, "raqam": r, "supplier": "莱尼"} for name, t, z, r in spec])

	def test_mix_info_lists_order_factories(self):
		od = self._mix()
		info = pekin_yuklash.mix_info(od.name)
		self.assertEqual((info["mix"], info["zavodlar"]), (1, [self.z1, self.z2]))

	def test_mix_splits_by_factory_and_number(self):
		od = self._mix()
		res = pekin_yuklash.save_mix(od.name, PLATE, self._mix_rows(("A", 1, self.z1, ""), ("B", 2, self.z2, "1687-3"), ("C", 3, self.z2, "1652-2"), ("D", 4, self.z1, "")))
		self.assertEqual(len(res["saved"]), 3)
		docs = frappe.get_all(ID, filters={"order_detail": od.name}, fields=["name", "xitoy_postavshik", "pekin_raqami", "jami_tonna"], order_by="creation asc")
		self.assertEqual([(d.xitoy_postavshik, d.pekin_raqami or "", d.jami_tonna) for d in docs], [(self.z1, "", 5), (self.z2, "1687-3", 2), (self.z2, "1652-2", 3)])

	def test_mix_change_factory_of_saved_rows(self):
		# Saqlangandan keyin zavodni o'zgartirish (2026-12-02): oyna saqlangan qatorlarni zavodi bilan
		# ko'rsatadi; o'zgartirib saqlansa — fura pekin listlari jadval bo'yicha qayta bo'linadi.
		od = self._mix()
		pekin_yuklash.save_mix(od.name, PLATE, self._mix_rows(("A", 1, self.z1, ""), ("B", 2, self.z2, "1687-3"), ("C", 3, self.z2, "1652-2"), ("D", 4, self.z1, "")))
		before = {(d.xitoy_postavshik, d.pekin_raqami or ""): d.name for d in frappe.get_all(ID, filters={"order_detail": od.name}, fields=["name", "xitoy_postavshik", "pekin_raqami"])}
		saved = pekin_yuklash.mix_rows(od.name, PLATE)
		self.assertEqual([(r["part_name"], r["zavod"], r["raqam"]) for r in saved], [("A", self.z1, ""), ("D", self.z1, ""), ("B", self.z2, "1687-3"), ("C", self.z2, "1652-2")])
		self.assertEqual(saved[1]["gross_weight"], 4000)
		for r in saved:
			if r["zavod"] == self.z1:
				r["zavod"], r["raqam"] = self.z2, "1687-3"
		self.assertEqual(len(pekin_yuklash.save_mix(od.name, PLATE, json.dumps(saved))["exists"]), 3)  # avval so'raladi
		pekin_yuklash.save_mix(od.name, PLATE, json.dumps(saved), replace=1)
		after = frappe.get_all(ID, filters={"order_detail": od.name}, fields=["name", "xitoy_postavshik", "pekin_raqami", "jami_tonna"], order_by="creation asc")
		self.assertEqual([(d.xitoy_postavshik, d.pekin_raqami, d.jami_tonna) for d in after], [(self.z2, "1687-3", 7), (self.z2, "1652-2", 3)])
		self.assertEqual(after[0].name, before[(self.z2, "1687-3")])  # nomi saqlanadi (eksport hujjati havolasi)
		self.assertFalse(frappe.db.exists(ID, before[(self.z1, "")]))  # bo'shab qolgan pekin list o'chadi

	def test_mix_regroup_blocked_after_intake(self):
		from frappe.utils import today

		from logistika.erp_for_logistics.ombor_ledger import pull_for_warehouse_intake

		od = self._mix()
		pekin_yuklash.save_mix(od.name, PLATE, self._mix_rows(("A", 1, self.z1, "")))
		wi = frappe.get_doc({"doctype": "Warehouse Intake", "sana": today(), "fura": PLATE, "ombor": self.ombor, "items": pull_for_warehouse_intake(PLATE)})
		for row in wi.items:
			row.fakt_qty = row.quantity
		wi.insert(ignore_permissions=True)
		with self.assertRaises(frappe.ValidationError):
			pekin_yuklash.save_mix(od.name, PLATE, self._mix_rows(("A", 1, self.z2, "")), replace=1)

	# ---------- Mix: yangi fayl qo'shiladi (2026-12-13, "之前的箱单还是会被覆盖") ----------
	def _lists(self, od):
		return {(d.xitoy_postavshik, d.pekin_raqami or ""): d.jami_tonna for d in frappe.get_all(ID, filters={"order_detail": od.name}, fields=["xitoy_postavshik", "pekin_raqami", "jami_tonna"])}

	def test_mix_add_keeps_other_lists(self):
		od = self._mix()
		pekin_yuklash.save_mix(od.name, PLATE, self._mix_rows(("A", 1, self.z1, "XD-1")))
		res = pekin_yuklash.save_mix(od.name, PLATE, self._mix_rows(("B", 2, self.z2, "SL-5"), ("C", 3, self.z2, "SL-5")), qoshish=1)
		self.assertNotIn("exists", res)  # boshqa zavodning pekin listi so'ralmaydi ham
		self.assertEqual(self._lists(od), {(self.z1, "XD-1"): 1, (self.z2, "SL-5"): 5})

	def test_mix_add_same_list_asks_then_replaces_only_it(self):
		od = self._mix()
		pekin_yuklash.save_mix(od.name, PLATE, self._mix_rows(("A", 1, self.z1, "XD-1"), ("B", 2, self.z2, "SL-5")))
		res = pekin_yuklash.save_mix(od.name, PLATE, self._mix_rows(("B", 7, self.z2, "SL-5")), qoshish=1)
		self.assertEqual([(e["zavod"], e["raqam"]) for e in res["exists"]], [(self.z2, "SL-5")])  # faqat almashadigani
		self.assertEqual(self._lists(od), {(self.z1, "XD-1"): 1, (self.z2, "SL-5"): 2})  # so'ralguncha o'zgarmaydi
		pekin_yuklash.save_mix(od.name, PLATE, self._mix_rows(("B", 7, self.z2, "SL-5")), replace=1, qoshish=1)
		self.assertEqual(self._lists(od), {(self.z1, "XD-1"): 1, (self.z2, "SL-5"): 7})

	def test_mix_add_new_list_allowed_after_intake(self):
		from frappe.utils import today

		from logistika.erp_for_logistics.ombor_ledger import pull_for_warehouse_intake

		od = self._mix()
		pekin_yuklash.save_mix(od.name, PLATE, self._mix_rows(("A", 1, self.z1, "XD-1")))
		wi = frappe.get_doc({"doctype": "Warehouse Intake", "sana": today(), "fura": PLATE, "ombor": self.ombor, "items": pull_for_warehouse_intake(PLATE)})
		for row in wi.items:
			row.fakt_qty = row.quantity
		wi.insert(ignore_permissions=True)
		pekin_yuklash.save_mix(od.name, PLATE, self._mix_rows(("B", 2, self.z2, "SL-5")), qoshish=1)  # qabul qilinganiga tegmaydi
		self.assertEqual(self._lists(od), {(self.z1, "XD-1"): 1, (self.z2, "SL-5"): 2})
		with self.assertRaises(frappe.ValidationError):  # qabul qilingan pekin listni almashtirish — avvalgidek yo'q
			pekin_yuklash.save_mix(od.name, PLATE, self._mix_rows(("A", 9, self.z1, "XD-1")), replace=1, qoshish=1)

	def test_mix_requires_factory_per_row(self):
		od = self._mix()
		with self.assertRaises(frappe.ValidationError):
			pekin_yuklash.save_mix(od.name, PLATE, self._mix_rows(("A", 1, self.z1, ""), ("B", 2, "", "")))
		self.assertFalse(frappe.db.exists(ID, {"order_detail": od.name}))

	def test_mix_creates_missing_factories(self):
		# 2026-12-02: zavod nomi fayldan (Kimi) — yo'q bo'lsa Customer ochiladi (Xitoy postavshik
		# guruhida) va Order'ga qo'shiladi; bor bo'lsa (katta-kichik harf farqi bilan ham) o'sha.
		od = self._mix()
		group = frappe.db.get_single_value("Logistika Settings", "postavshik_customer_group")
		match = pekin_yuklash.match_zavodlar(json.dumps(["_t py zavod 1", "_T PY Yangi Zavod", "_T PY Mijoz"]))
		self.assertEqual(match["_t py zavod 1"], {"zavod": self.z1, "yangi": 0, "xato": None})
		self.assertEqual(match["_T PY Yangi Zavod"]["yangi"], 1)
		self.assertTrue(match["_T PY Mijoz"]["xato"])  # mijoz guruhidagi karta — zavod emas
		pekin_yuklash.save_mix(od.name, PLATE, self._mix_rows(("A", 1, "_t py zavod 1", ""), ("B", 2, "_T PY Yangi Zavod", "")))
		self.assertEqual(frappe.db.get_value("Customer", "_T PY Yangi Zavod", "customer_group"), group)
		self.assertEqual(zavodlar.order_zavodlar(self.order2.name)[-1], "_T PY Yangi Zavod")
		lists = frappe.get_all(ID, filters={"order_detail": od.name}, pluck="xitoy_postavshik", order_by="creation asc")
		self.assertEqual(lists, [self.z1, "_T PY Yangi Zavod"])

	def test_mix_new_factory_added_to_order(self):
		od = self._mix()
		yangi = self._zavod("_T PY Yangi")
		pekin_yuklash.save_mix(od.name, PLATE, self._mix_rows(("A", 1, yangi, "")))
		self.assertIn(yangi, zavodlar.order_zavodlar(self.order2.name))
		with self.assertRaises(frappe.ValidationError):  # zavodlar guruhida bo'lmagan mijoz
			pekin_yuklash.save_mix(od.name, PLATE, self._mix_rows(("A", 1, "_T PY Mijoz", "")), replace=1)

	def test_mix_only_for_mix_orders(self):
		od = self._od()
		with self.assertRaises(frappe.ValidationError):
			pekin_yuklash.save_mix(od.name, PLATE, self._mix_rows(("A", 1, self.z1, "")))

	def test_mix_order_list_not_created_from_form(self):
		# 2026-12-02 (prod ID-...-74): mix zakazda butun Loading List ID formasidan bitta zavodga
		# yozilib qolgan — mix Order'da yangi pekin list faqat Order Detail oynasidan.
		od = self._mix()
		with self.assertRaises(frappe.ValidationError):
			frappe.get_doc(
				{"doctype": ID, "order_detail": od.name, "xitoy_mashina_nomeri": PLATE, "xitoy_postavshik": self.z1, "pekin_list": rows(1)}
			).insert(ignore_permissions=True)
		pekin_yuklash.save_mix(od.name, PLATE, self._mix_rows(("A", 1, self.z1, "")))
		self.assertEqual(frappe.db.count(ID, {"order_detail": od.name}), 1)
