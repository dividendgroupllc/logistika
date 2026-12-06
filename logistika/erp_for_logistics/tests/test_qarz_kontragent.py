"""Xarajatlar — kontragentga qarz (2026-12-04, docs/superpowers/specs/2026-12-04-qarz-kontragentlar-design.md):
Xitoy sug'urtasi va konteyner fura omborga kelganda, KZ Transit xarajatlari yuk yetib borganda
Settings'dagi (yoki qatordagi) kontragentga qarz bo'ladi; to'lovchi xodim "Mening ishim"da ko'radi."""

import frappe
from frappe.utils import flt, today

from logistika.erp_for_logistics import tannarx
from logistika.erp_for_logistics.doctype.order_detail.test_order_detail import fura
from logistika.erp_for_logistics.tests import test_tannarx as base
from logistika.erp_for_logistics.tests.utils import CNY_RATE, ensure_supplier, ensure_supplier_group

KZ_A = base.KZ_A


def gl_party(supplier):
	"""Kontragentga qarz (kompaniya valyutasida): kredit − debet."""
	return flt(
		frappe.db.sql(
			"""select coalesce(sum(credit - debit), 0) from `tabGL Entry`
			where party_type = 'Supplier' and party = %s and is_cancelled = 0""",
			supplier,
		)[0][0],
		2,
	)


class TestQarzKontragent(base.TestTannarx):
	def setUp(self):
		super().setUp()
		group = ensure_supplier_group("_T Kontragentlar")
		self.insurer = ensure_supplier("_T Sugurta Kompaniyasi", group)
		self.kz_party = ensure_supplier("_T KZ Kontragent", group)
		self.container_party = ensure_supplier("_T Konteyner Egasi", group)
		self.kz_driver = ensure_supplier("_T KZ Haydovchi Q", group)

	def settings(self, **values):
		for field, value in values.items():
			frappe.db.set_single_value("Logistika Settings", field, value)
		frappe.clear_document_cache("Logistika Settings", "Logistika Settings")

	def _summa_for(self, od, **filters):
		return flt(sum(r.summa for r in frappe.get_all("Tannarx Harakati", filters={"order_detail": od, **filters}, fields=["summa"])), 2)

	# ---------- Xitoy sug'urtasi ----------
	def test_insurance_owed_to_insurer_when_truck_arrives(self):
		self.settings(sugurta_kontragenti=self.insurer)
		od = self._od(20, sugurta=1000)
		self.assertEqual(self._summa_for(od.name, xarajat_hisob=self.acc.sugurta_xarajat_hisobi), 0)  # hali kelmagan
		self._intake([(od, 100)])
		self.assertAlmostEqual(self._summa_for(od.name, xarajat_hisob=self.acc.sugurta_xarajat_hisobi, kontragent=self.insurer), 1000 * CNY_RATE)
		self.assertAlmostEqual(gl_party(self.insurer), 1000 * CNY_RATE)

	def test_intake_cancel_reverses_insurance_debt(self):
		self.settings(sugurta_kontragenti=self.insurer)
		od = self._od(20, sugurta=1000)
		intake = self._intake([(od, 100)])
		intake.cancel()
		self.assertAlmostEqual(gl_party(self.insurer), 0)
		self.assertAlmostEqual(self._wip_balance(od.name), 0)

	def test_insurance_without_insurer_uses_payment_account_then_moves(self):
		od = self._od(20, sugurta=1000)
		self._intake([(od, 100)])
		self.assertAlmostEqual(self._summa_for(od.name, kredit_hisob=self.acc.sugurta_tolov_hisobi), 1000 * CNY_RATE)
		settings = frappe.get_single("Logistika Settings")
		settings.sugurta_kontragenti = self.insurer
		settings.save(ignore_permissions=True)  # tanlanganda — qayta yoziladi
		self.assertAlmostEqual(self._summa_for(od.name, kredit_hisob=self.acc.sugurta_tolov_hisobi), 0)
		self.assertAlmostEqual(self._summa_for(od.name, kontragent=self.insurer), 1000 * CNY_RATE)
		self.assertAlmostEqual(self._wip_balance(od.name), 1000 * CNY_RATE)

	# ---------- konteyner ----------
	def test_container_owed_to_its_supplier_when_truck_arrives(self):
		od = self._od(20)
		fura(od).container = 1
		fura(od).konteyner_summasi = 70
		fura(od).konteyner_kontragenti = self.container_party
		od.save()
		self.assertAlmostEqual(gl_party(self.container_party), 0)
		self._intake([(od, 100)])
		self.assertAlmostEqual(gl_party(self.container_party), 70 * CNY_RATE)

	# ---------- KZ Transit ----------
	def _kz(self, **kw):
		self.settings(sugurta_kontragenti=self.insurer, kz_kontragenti=self.kz_party)
		od = self._od(20)
		self._intake([(od, 100)])
		self._loading(od, 100, KZ_A)
		frappe.get_doc(
			{"doctype": "Truck Dispatch", "name": "_T TD QARZ", "order": self.order.name, "mashina_raqami": KZ_A, "haydovchi_ismi": self.kz_driver}
		).db_insert()
		data = dict(oldindan_tolov=500, sugurta_summa=50, kunlik_ovqat_puli=20, boshqa_harajatlar=[{"harajat_nomi": "Yo'l", "summa": 30}])
		data.update(kw)
		return od, self._transit(KZ_A, **data)

	def test_kz_costs_owed_only_after_arrival(self):
		od, kzt = self._kz()
		self.assertEqual([gl_party(p) for p in (self.kz_driver, self.insurer, self.kz_party)], [0, 0, 0])
		kzt.fakt_yetib_borgan = today()
		kzt.save()
		self.assertEqual([gl_party(p) for p in (self.kz_driver, self.insurer, self.kz_party)], [500, 50, 50])
		self.assertAlmostEqual(self._summa_for(od.name, kz_fura=KZ_A, turi="Kirim"), 600)

	def test_kz_arrival_cleared_reverses_debts(self):
		_od, kzt = self._kz()
		kzt.fakt_yetib_borgan = today()
		kzt.save()
		kzt.reload()
		kzt.fakt_yetib_borgan = None
		kzt.save()
		self.assertEqual([gl_party(p) for p in (self.kz_driver, self.insurer, self.kz_party)], [0, 0, 0])

	def test_kz_sale_moves_owed_costs_to_cogs(self):
		od, kzt = self._kz()
		self._deliver(kzt, summa=900)
		kz_out = self._summa_for(od.name, kz_fura=KZ_A, turi="Chiqim")
		self.assertAlmostEqual(kz_out, 600)
		self.assertAlmostEqual(gl_party(self.kz_driver), 500)  # qarz to'lanmaguncha qoladi

	# ---------- LD, eksport ----------
	def test_ld_gets_tashqi_broker_supplier_by_default(self):
		from logistika.erp_for_logistics.doctype.logistic_documentation.logistic_documentation import apply_default_kontragent

		self.settings(tashqi_broker_kontragenti=self.kz_party)
		doc = frappe._dict(kontragent=None, tolov_hisobi=None)
		apply_default_kontragent(doc)
		self.assertEqual(doc.kontragent, self.kz_party)
		doc = frappe._dict(kontragent=self.insurer, tolov_hisobi=None)
		apply_default_kontragent(doc)
		self.assertEqual(doc.kontragent, self.insurer)  # qo'lda tanlangani qoladi

	# ---------- Mening ishim ----------
	def test_payer_sees_debts_with_kassa_button(self):
		from logistika.erp_for_logistics import ish_stoli

		self.settings(sugurta_kontragenti=self.insurer, tolovchi_sugurta="Administrator")
		od = self._od(20, sugurta=1000)
		self._intake([(od, 100)])
		section = ish_stoli._tolov("Administrator")
		rows = section["lists"][0]["rows"]
		row = next(r for r in rows if r["cells"][0] == self.insurer)
		self.assertEqual(row["route"][:2], ["new_doc", "Kassa"])
		self.assertEqual(row["route"][2]["party"], self.insurer)
		self.assertEqual(row["route"][2]["party_type"], "Supplier")
		self.assertIsNone(ish_stoli._tolov("guest@example.com"))

	def test_cost_entry_user_sees_intakes_without_costs(self):
		from logistika.erp_for_logistics import ish_stoli

		self.settings(tushirish_xarajat_xodimi="Administrator", tushirish_narxi=0)
		od = self._od(20)
		intake = self._intake([(od, 100)])
		section = ish_stoli._xarajat_kiritish("Administrator")
		self.assertIn(intake.name, [r["route"][2] for r in section["lists"][0]["rows"]])

	# ---------- patch ----------
	def test_patch_fills_counterparty_on_old_ld_rows(self):
		from logistika.patches.v1_1 import qarz_kontragentlar

		od = self._od(20)
		self._intake([(od, 100)])
		self._loading(od, 100, KZ_A)
		supplier = self._broker_supplier()
		ld = self._ld(KZ_A, [150], kontragent=supplier)
		frappe.db.sql("update `tabTannarx Harakati` set kontragent = null where manba_name = %s", ld.name)  # eski yozuv
		qarz_kontragentlar.execute()
		rows = frappe.get_all("Tannarx Harakati", filters={"manba_name": ld.name}, pluck="kontragent")
		self.assertEqual(set(rows), {supplier})
		je = ld.reload().tannarx_je
		ld.save(ignore_permissions=True)
		self.assertEqual(ld.reload().tannarx_je, je)  # o'zgarmagan — qayta yozilmaydi

	def test_container_supplier_list_limited_to_settings_group(self):
		from logistika.erp_for_logistics.doctype.order_detail.order_detail import konteyner_supplier_query

		group = ensure_supplier_group("_T Konteynerchilar")
		own = ensure_supplier("_T Konteynerchi 1", group)
		self.settings(konteyner_supplier_group=group)
		names = [r[0] for r in konteyner_supplier_query("Supplier", "_T", "name", 0, 50, {})]
		self.assertIn(own, names)
		self.assertNotIn(self.container_party, names)

	# ---------- tekshiruv topilmalari (2026-12-04) ----------
	def _sold_first_truck(self):
		od = self._two_truck_od()
		self._intake([(od, 100)])
		self._loading(od, 100, KZ_A)
		self._deliver(self._transit(KZ_A))
		return od

	def _china_out(self, od, manba):
		return self._summa_for(od.name, turi="Chiqim", manba_name=manba, kz_fura=["is", "not set"])

	def test_second_truck_arrival_after_first_sale_stays_in_asset(self):
		od = self._sold_first_truck()
		self._intake([(od, 100)], plate="_T B2")
		turi = {r.turi for r in frappe.get_all("Tannarx Harakati", filters={"order_detail": od.name, "manba_name": fura(od.reload(), 1).name}, fields=["turi"])}
		self.assertEqual(turi, {"Kirim"})  # sotilmagan fura — aktivda, xarajatda emas

	def test_each_sale_takes_its_own_trucks_costs(self):
		od = self._sold_first_truck()
		first = frappe.db.get_value("KZ Transit", {"order": self.order.name, "kz_truck": KZ_A})
		self.assertAlmostEqual(self._china_out(od, first), flt((100 + 300) * CNY_RATE, 2))
		self._intake([(od, 100)], plate="_T B2")
		loading = self._loading(od, 100, base.KZ_B, plate="_T B2")
		second = self._deliver(self._transit(base.KZ_B))
		self.assertAlmostEqual(self._china_out(od, second.name), flt((200 + 500) * CNY_RATE, 2))
		self.assertAlmostEqual(self._wip_balance(od.name), 0)

	def test_counterparty_change_does_not_move_delivered_cost(self):
		od = self._sold_first_truck()
		self._intake([(od, 100)], plate="_T B2")
		wip = self._wip_balance(od.name)
		expense = self._summa_for(od.name, turi=["in", ["Chiqim", "Xarajat"]])
		settings = frappe.get_single("Logistika Settings")
		settings.sugurta_kontragenti = self.insurer
		settings.save(ignore_permissions=True)
		self.assertAlmostEqual(self._wip_balance(od.name), wip)
		self.assertAlmostEqual(self._summa_for(od.name, turi=["in", ["Chiqim", "Xarajat"]]), expense)
		self.assertAlmostEqual(self._summa_for(od.name, kontragent=self.insurer, turi="Kirim"), flt((100 + 200) * CNY_RATE, 2))

	def test_stale_form_cannot_erase_sale(self):
		_od, kzt = self._kz()
		kzt.fakt_yetib_borgan = today()
		kzt.save()
		stale = frappe.get_doc("KZ Transit", kzt.name)
		si = tannarx.create_sale(frappe.get_doc("KZ Transit", kzt.name), 900)
		stale.kunlik_ovqat_puli = 25
		try:
			stale.save()
		except frappe.TimestampMismatchError:
			pass
		self.assertEqual(frappe.db.get_value("KZ Transit", kzt.name, "sales_invoice"), si)

	def test_cancelled_kz_sale_cannot_be_amended(self):
		_od, kzt = self._kz()
		kzt = self._deliver(kzt, summa=900)
		si = frappe.get_doc("Sales Invoice", kzt.sales_invoice)
		si.cancel()
		amended = frappe.copy_doc(si)
		amended.docstatus = 0
		amended.amended_from = si.name
		amended.insert(ignore_permissions=True)
		with self.assertRaises(frappe.ValidationError):
			amended.submit()  # yangi sotuv — faqat KZ Transit'dagi "Sotuv" orqali

	def test_later_correction_posts_today(self):
		from frappe.utils import add_days

		_od, kzt = self._kz()
		frappe.db.sql("update `tabKZ Truck Loading` set sana = %s where `order` = %s", (add_days(today(), -6), self.order.name))
		kzt.db_set("sana", add_days(today(), -6))
		kzt.reload()
		kzt.fakt_yetib_borgan = add_days(today(), -5)
		kzt.save()
		first = kzt.reload().tannarx_je
		self.assertEqual(str(frappe.db.get_value("Journal Entry", first, "posting_date")), add_days(today(), -5))
		kzt.kunlik_ovqat_puli = 40
		kzt.save()
		self.assertEqual(str(frappe.db.get_value("Journal Entry", kzt.reload().tannarx_je, "posting_date")), today())

	def test_kz_driver_only_from_own_order(self):
		other = base.make_order(kliyent="_T Boshqa Mijoz Q")
		frappe.get_doc(
			{"doctype": "Truck Dispatch", "name": "_T TD BOSHQA", "order": other.name, "mashina_raqami": KZ_A, "haydovchi_ismi": self.kz_driver}
		).db_insert()
		self.assertIsNone(tannarx.kz_driver(frappe._dict(order=self.order.name, kz_truck=KZ_A)))

	def test_sale_split_falls_back_to_tonnage_when_some_kub_missing(self):
		amounts = tannarx._sale_amounts(900, [("A", 20, 10), ("B", 10, 0)], kub=True)
		self.assertAlmostEqual(amounts["A"], 600)
		self.assertAlmostEqual(amounts["B"], 300)

	# --- Sotuv oynasi: tannarx tafsiloti va foyda (2026-12-06) ---
	def _preview_after_arrival(self):
		od, kzt = self._kz()
		kzt.fakt_yetib_borgan = today()
		kzt.save()
		return od, tannarx.sale_preview(kzt.reload())

	def test_sale_preview_breaks_down_costs(self):
		_od, info = self._preview_after_arrival()
		costs = {r["key"]: r["summa"] for r in info["xarajatlar"]}
		self.assertAlmostEqual(costs["haydovchi"], 500)  # haydovchi bilan kelishilgan — alohida qator
		self.assertAlmostEqual(costs["tashqi"], 100)  # sug'urta 50 + ovqat 20 + boshqa 30
		self.assertAlmostEqual(sum(costs.values()), info["tannarx"])
		self.assertEqual(info["kurs"], 1)  # kompaniya va sotuv valyutasi bir xil (USD)
		self.assertEqual(info["eksport_hujjati"], [])

	def test_sale_preview_lists_export_doc_paid_by_customer(self):
		od, _info = self._preview_after_arrival()
		decl = fura(od).ichki_deklaratsiya
		for name, payer in (("_T XEH M", "Mijoz"), ("_T XEH Z", "Zavod")):
			frappe.get_doc(
				{"doctype": "Xitoy Eksport Hujjati", "name": name, "order": self.order.name, "ichki_deklaratsiya": decl if payer == "Mijoz" else None,
				 "status": "Yakunlandi", "kim_tolaydi": payer, "summa": 600, "valyuta": "CNY"}
			).db_insert()
		kzt = frappe.get_doc("KZ Transit", {"order": self.order.name, "kz_truck": "01A111AA"})
		info = tannarx.sale_preview(kzt)
		self.assertEqual([x["name"] for x in info["eksport_hujjati"]], ["_T XEH M"])
		self.assertAlmostEqual(info["eksport_hujjati"][0]["summa_sotuv"], flt(600 * CNY_RATE, 2))
