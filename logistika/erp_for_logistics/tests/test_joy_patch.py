"""Patch `joy_birlik` (2026-12-05): eski dona-birlikli ombor/ortish ma'lumoti joyga o'tkaziladi."""

import frappe
from logistika.testing import LogistikaTestCase as FrappeTestCase
from frappe.utils import add_days, flt, getdate, today

from logistika.erp_for_logistics import furalar, kz_reja, ombor_ledger, tannarx
from logistika.erp_for_logistics.doctype.order_detail.test_order_detail import make_order_detail
from logistika.erp_for_logistics.ombor_tarozi import intake_kub, intake_tonnage
from logistika.erp_for_logistics.tests.utils import CNY_RATE, ensure_ombor, ensure_supplier, make_order, setup_tannarx_settings
from logistika.patches.v1_1 import joy_birlik

PLATE = "_T JP1"
KZ = "01KZJP"
FLAG = "logistika_joy_birlik"
ITEM = "Internal Logistics Item"
PAST = add_days(today(), -5)


def pekin(part, dona, joy_soni):
	return {"part_name": part, "quantity": dona, "total_boxes": joy_soni, "net_weight": 1000, "volume_cbm": 5}


class TestJoyPatch(FrappeTestCase):
	def setUp(self):
		frappe.db.savepoint("joy_patch")
		self.acc = setup_tannarx_settings()
		self.ombor = ensure_ombor()
		self.order = make_order(kliyent="_T Joy Patch")
		self.driver = ensure_supplier(
			"_T Joy Patch Haydovchi", frappe.db.get_single_value("Logistika Settings", "haydovchi_supplier_group"), "+8613800138009", PLATE
		)
		if not frappe.db.exists("Currency Exchange", {"from_currency": "CNY", "to_currency": "USD", "date": PAST}):
			frappe.get_doc(
				{"doctype": "Currency Exchange", "date": PAST, "from_currency": "CNY", "to_currency": "USD", "exchange_rate": CNY_RATE}
			).insert(ignore_permissions=True)
		frappe.defaults.clear_default(FLAG)

	def tearDown(self):
		frappe.db.rollback(save_point="joy_patch")
		frappe.defaults._clear_cache("__default")

	# ---------- eski (dona) holatni yasash ----------
	def od(self, rows):
		od = make_order_detail(self.order.name, xitoy_mashina_nomeri=PLATE, xitoy_haydovchi=self.driver, pekin_list=rows)
		decl = frappe.get_all("Ichki Deklaratsiya", filters={"order_detail": od.name}, pluck="name")[0]
		# Eski fura: qabuldan oldin chiqqan.
		frappe.db.set_value(furalar.CHILD, furalar.find_row(od.name, PLATE).name, "fakt_chiqish_sanasi", add_days(PAST, -5))
		frappe.db.sql(f"update `tab{ITEM}` set qadoq_turi = NULL where parent = %s", decl)
		return od, decl

	def old_pekin(self, decl, part, dona, joy_soni):
		frappe.db.sql(f"update `tab{ITEM}` set quantity = %s, total_boxes = %s where parent = %s and part_name = %s", (dona, joy_soni, decl, part))

	def intake(self, od, decl, rows, sana=PAST):
		"""rows: [(part, joy_soni, eski_reja_dona, eski_fakt_dona)] — joyda tasdiqlanadi, keyin eski
		dona qiymatlari va ulardan qurilgan eski ledger yoziladi."""
		doc = frappe.get_doc(
			{
				"doctype": "Warehouse Intake",
				"sana": sana,
				"fura": PLATE,
				"ombor": self.ombor,
				"valyuta": "USD",
				"items": [
					{"order": od.name, "ichki_deklaratsiya": decl, "part_name": p, "quantity": j, "fakt_qty": j, "total_boxes": j, "net_weight": 1000, "volume_cbm": 5}
					for p, j, _q, _f in rows
				],
			}
		).insert(ignore_permissions=True)
		doc.submit()
		for item, (_p, _j, q, f) in zip(doc.items, rows):
			frappe.db.set_value("Warehouse Intake Item", item.name, {"quantity": q, "fakt_qty": f, "farq": f - q}, update_modified=False)
		old = frappe.get_doc("Warehouse Intake", doc.name)
		ombor_ledger.sync_warehouse_intake_ledger(old)
		frappe.db.set_value("Warehouse Intake", doc.name, {"jami_tonna": intake_tonnage(old), "jami_kub": intake_kub(old)}, update_modified=False)
		return doc

	def dispatch(self, kz=KZ):
		return frappe.get_doc(
			{"doctype": "Truck Dispatch", "hujjat_sanasi": today(), "order": self.order.name, "mashina_raqami": kz}
		).insert(ignore_permissions=True)

	def loading(self, od, decl, dona_fakt, dona_reja=100, kz=KZ):
		self.dispatch(kz)
		doc = frappe.get_doc(
			{
				"doctype": "KZ Truck Loading",
				"sana": today(),
				"kz_truck": kz,
				"ombor": self.ombor,
				"yuklar": [
					{"order": od.name, "ichki_deklaratsiya": decl, "china_truck": PLATE, "part_name": "P", "quantity": dona_reja, "ombor_fakt": dona_reja, "reja": dona_reja, "fakt_ortilgan": dona_fakt, "net_weight": 1000, "volume_cbm": 5}
				],
			}
		).insert(ignore_permissions=True)
		doc.submit()
		frappe.db.set_value("KZ Load Item", doc.yuklar[0].name, "dona", 0, update_modified=False)
		return doc

	def fura_summa(self, od, summa=23500):
		row = furalar.find_row(od.name, PLATE)
		frappe.db.set_value(furalar.CHILD, row.name, {"xitoy_fura_summasi": summa, "fura_pi": None}, update_modified=False)

	def ledger(self, doc, turi):
		return frappe.get_all("Ombor Harakati", filters={"reference_name": doc.name, "harakat_turi": turi}, fields=["miqdor", "tonna"])

	def balance(self, od):
		return flt(
			frappe.db.sql(
				"""select sum(if(harakat_turi = 'Kirim', miqdor, -miqdor)) from `tabOmbor Harakati` where `order` = %s""", od.name
			)[0][0]
		)

	def item(self, row_name):
		return frappe.db.get_value("Warehouse Intake Item", row_name, ["quantity", "fakt_qty"], as_dict=True)

	# ---------- testlar ----------
	def test_pekin_rows_without_boxes_become_dona(self):
		_od, decl = self.od([pekin("A", 5, 1), pekin("B", 50, 5)])
		self.old_pekin(decl, "A", 5, 0)
		joy_birlik.run()
		a = frappe.db.get_value(ITEM, {"parent": decl, "part_name": "A"}, ["total_boxes", "qadoq_turi"], as_dict=True)
		b = frappe.db.get_value(ITEM, {"parent": decl, "part_name": "B"}, ["total_boxes", "qadoq_turi"], as_dict=True)
		self.assertEqual((a.total_boxes, a.qadoq_turi), (5, "Dona"))
		self.assertEqual((b.total_boxes, b.qadoq_turi), (5, "Karobka"))

	def test_zero_dona_intake_gets_fakt_and_ledger(self):
		od, decl = self.od([pekin("P", 0, 81)])
		wi = self.intake(od, decl, [("P", 81, 0, 0)])
		self.assertEqual(self.ledger(wi, "Kirim"), [])
		joy_birlik.run()
		self.assertEqual(self.item(wi.items[0].name), {"quantity": 81, "fakt_qty": 81})
		kirim = self.ledger(wi, "Kirim")
		self.assertEqual(kirim[0].miqdor, 81)
		self.assertGreater(kirim[0].tonna, 0)
		self.dispatch()
		rows = [r for r in ombor_ledger.pull_for_kz_loading(kz_truck=KZ) if r["order"] == od.name]
		self.assertEqual(rows[0]["ombor_fakt"], 81)

	def test_manual_fakt_kept_when_pekin_had_no_pieces(self):
		od, decl = self.od([pekin("P", 0, 81)])
		wi = self.intake(od, decl, [("P", 81, 0, 70)])
		joy_birlik.run()
		self.assertEqual(self.item(wi.items[0].name), {"quantity": 81, "fakt_qty": 70})
		self.assertEqual(self.ledger(wi, "Kirim")[0].miqdor, 70)

	def test_fakt_converted_by_own_row_ratio(self):
		od, decl = self.od([pekin("P", 100, 10), pekin("P", 50, 1)])
		wi = self.intake(od, decl, [("P", 10, 100, 100), ("P", 1, 50, 50)])
		joy_birlik.run()
		self.assertEqual([self.item(r.name).fakt_qty for r in wi.items], [10, 1])
		self.assertEqual(frappe.db.get_value("Warehouse Intake", wi.name, "holati"), "To'liq")

	def test_loading_rows_converted_and_ledger_rebuilt(self):
		od, decl = self.od([pekin("P", 100, 10)])
		self.intake(od, decl, [("P", 10, 100, 100)])
		kzl = self.loading(od, decl, 40)
		joy_birlik.run()
		row = frappe.db.get_value("KZ Load Item", kzl.yuklar[0].name, ["quantity", "ombor_fakt", "reja", "fakt_ortilgan", "dona"], as_dict=True)
		self.assertEqual((row.quantity, row.ombor_fakt, row.reja, row.fakt_ortilgan, row.dona), (10, 10, 10, 4, 40))
		self.assertEqual(self.ledger(kzl, "Chiqim")[0].miqdor, 4)

	def test_unmatched_row_left_and_logged(self):
		od, decl = self.od([pekin("P", 100, 10)])
		wi = self.intake(od, decl, [("P", 10, 100, 100)])
		frappe.db.sql(f"delete from `tab{ITEM}` where parent = %s", decl)
		report = joy_birlik.run()
		self.assertEqual(self.item(wi.items[0].name), {"quantity": 100, "fakt_qty": 100})
		self.assertIn(wi.items[0].name, [s["row"] for s in report["skipped_rows"]])

	def test_cancel_after_patch_restores_stock_in_joy(self):
		od, decl = self.od([pekin("P", 100, 10)])
		self.intake(od, decl, [("P", 10, 100, 100)])
		kzl = self.loading(od, decl, 40)
		joy_birlik.run()
		self.assertEqual(self.balance(od), 6)
		frappe.get_doc("KZ Truck Loading", kzl.name).cancel()
		self.assertEqual(self.balance(od), 10)

	def test_missing_truck_pi_created_with_intake_date(self):
		od, decl = self.od([pekin("P", 0, 81)])
		self.intake(od, decl, [("P", 81, 0, 0)])
		self.fura_summa(od)
		report = joy_birlik.run()
		pi = furalar.find_row(od.name, PLATE).fura_pi
		self.assertTrue(pi)
		self.assertIn(pi, report["purchase_invoices"])
		self.assertEqual(frappe.db.get_value("Purchase Invoice", pi, ["docstatus", "posting_date"]), (1, getdate(PAST)))

	def test_closed_period_uses_today(self):
		od, decl = self.od([pekin("P", 0, 81)])
		self.intake(od, decl, [("P", 81, 0, 0)])
		self.fura_summa(od)
		company = tannarx.get_company()
		if frappe.get_meta("Company").has_field("accounts_frozen_till_date"):  # ERPNext v16
			frappe.db.set_value("Company", company, "accounts_frozen_till_date", PAST)
		else:
			frappe.db.set_single_value("Accounts Settings", "acc_frozen_upto", PAST)
		joy_birlik.run()
		pi = furalar.find_row(od.name, PLATE).fura_pi
		self.assertEqual(frappe.db.get_value("Purchase Invoice", pi, "posting_date"), getdate(today()))

	def test_posting_date_in_closed_accounting_period(self):
		self.assertEqual(joy_birlik.posting_date(PAST), getdate(PAST))
		frappe.get_doc(
			{
				"doctype": "Accounting Period",
				"period_name": "_T Joy Yopiq",
				"company": tannarx.get_company(),
				"start_date": add_days(PAST, -1),
				"end_date": add_days(PAST, 1),
				"closed_documents": [{"document_type": "Purchase Invoice", "closed": 1}],
			}
		).insert(ignore_permissions=True)
		self.assertEqual(joy_birlik.posting_date(PAST), getdate(today()))

	def test_idempotent(self):
		od, decl = self.od([pekin("P", 0, 81)])
		wi = self.intake(od, decl, [("P", 81, 0, 0)])
		self.fura_summa(od)
		joy_birlik.run()
		self.assertEqual(joy_birlik.run(), {"already": True})
		self.assertEqual(frappe.db.count("Purchase Invoice", {"supplier": self.driver, "docstatus": 1}), 1)
		self.assertEqual(self.item(wi.items[0].name), {"quantity": 81, "fakt_qty": 81})

	def test_reports_plans_with_zero_dona_orders(self):
		od, _decl = self.od([pekin("P", 0, 81)])
		self.dispatch()
		plan = frappe.get_doc(
			{"doctype": "KZ Ortish Rejasi", "sana": today(), "kz_truck": KZ, "yuklar": kz_reja.plan_rows(kz_truck=KZ)}
		).insert(ignore_permissions=True)
		plan.submit()
		self.assertIn(plan.name, joy_birlik.run()["plans_with_zero_dona_orders"])
		self.assertTrue(any(r.order == od.name for r in plan.yuklar))

	# ---------- yakuniy ko'rib chiqish (2026-12-05) ----------
	def test_partial_loadings_leave_no_ghost_stock(self):
		od, decl = self.od([pekin("P", 240, 20)])
		self.intake(od, decl, [("P", 20, 240, 240)])
		self.loading(od, decl, 100, dona_reja=240)
		self.loading(od, decl, 100, dona_reja=240, kz="01KZJP2")
		self.loading(od, decl, 40, dona_reja=240, kz="01KZJP3")
		joy_birlik.run()
		self.assertAlmostEqual(self.balance(od), 0, places=6)

	def test_short_receipt_mixed_packing_loading_matches_kirim(self):
		od, decl = self.od([pekin("P", 100, 10), pekin("P", 50, 1)])
		self.intake(od, decl, [("P", 10, 100, 100), ("P", 1, 50, 25)])
		self.loading(od, decl, 125, dona_reja=125)
		report = joy_birlik.run()
		self.assertAlmostEqual(self.balance(od), 0, places=6)
		self.assertEqual([g for g in report["ghost_balances"] if g["order"] == od.name], [])

	def test_fakt_uses_old_reja_when_pekin_pieces_edited(self):
		od, decl = self.od([pekin("P", 100, 10)])
		wi = self.intake(od, decl, [("P", 10, 100, 90)])
		self.old_pekin(decl, "P", 50, 10)
		joy_birlik.run()
		self.assertEqual(self.item(wi.items[0].name), {"quantity": 10, "fakt_qty": 9})

	def test_repeated_product_matched_by_pieces(self):
		od, decl = self.od([pekin("P", 50, 1), pekin("P", 100, 10)])
		wi = self.intake(od, decl, [("P", 10, 100, 100), ("P", 1, 50, 50)])
		joy_birlik.run()
		self.assertEqual([self.item(r.name).fakt_qty for r in wi.items], [10, 1])

	def test_posting_date_after_period_closing_voucher(self):
		frappe.db.sql(
			"""insert into `tabPeriod Closing Voucher` (name, company, period_end_date, docstatus, creation, modified)
			values ('_T JOY PCV', %s, %s, 1, now(), now())""",
			(tannarx.get_company(), PAST),
		)
		self.assertEqual(joy_birlik.posting_date(PAST), getdate(today()))

	def test_intake_totals_recomputed(self):
		od, decl = self.od([pekin("P", 0, 81)])
		wi = self.intake(od, decl, [("P", 81, 0, 0)])
		self.assertEqual(frappe.db.get_value("Warehouse Intake", wi.name, "jami_tonna"), 0)
		joy_birlik.run()
		self.assertGreater(frappe.db.get_value("Warehouse Intake", wi.name, "jami_tonna"), 0)

	def test_status_failure_lands_in_errors(self):
		from unittest.mock import patch

		od, decl = self.od([pekin("P", 0, 81)])
		wi = self.intake(od, decl, [("P", 81, 0, 0)])
		with patch.object(ombor_ledger, "advance_warehouse_intake_status", side_effect=frappe.ValidationError("x")):
			report = joy_birlik.run()
		self.assertIn(wi.name, [e["name"] for e in report["errors"]])
		self.assertEqual(self.item(wi.items[0].name).fakt_qty, 81)

	def test_manual_fakt_intake_gets_truck_pi(self):
		od, decl = self.od([pekin("P", 0, 81)])
		self.intake(od, decl, [("P", 81, 0, 70)])
		self.fura_summa(od)
		report = joy_birlik.run()
		pi = furalar.find_row(od.name, PLATE).fura_pi
		self.assertTrue(pi)
		self.assertIn(pi, report["purchase_invoices"])

	def test_ghost_balance_reported(self):
		from unittest.mock import patch

		od, decl = self.od([pekin("P", 100, 10)])
		self.intake(od, decl, [("P", 10, 100, 100)])
		self.loading(od, decl, 100)
		with patch.object(joy_birlik.Ratios, "intake", return_value=0.05):
			report = joy_birlik.run()
		self.assertEqual([round(g["qoldiq"], 6) for g in report["ghost_balances"] if g["order"] == od.name], [5])
