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

	# 2026-12-10: KZ Reys Xarajati'ga yozilib saqlanishi bilan qarz (aktivda); "Yetib bordi" pulga
	# tegmaydi; faqat "Sotuv" — sotuv va xarajat aktivdan tannarxga.
	def _debts(self):
		return [gl_party(p) for p in (self.kz_driver, self.insurer, self.kz_party)]

	def test_kz_costs_owed_when_entered(self):
		od, kzt = self._kz()
		self.assertEqual(self._debts(), [500, 50, 50])
		self.assertAlmostEqual(self._summa_for(od.name, kz_fura=KZ_A, turi="Kirim"), 600)
		self.assertFalse(self._summa_for(od.name, kz_fura=KZ_A, turi="Chiqim"))  # hali aktivda

	def test_kz_arrival_does_not_touch_money(self):
		od, kzt = self._kz()
		gl_rows = frappe.db.count("GL Entry")
		kzt.fakt_yetib_borgan = today()
		kzt.save()
		kzt.reload()
		self.assertEqual(frappe.db.count("GL Entry"), gl_rows)
		self.assertEqual((kzt.sales_invoice, kzt.yetkazish_je), (None, None))
		kzt.fakt_yetib_borgan = None  # adashib bosilgani qaytarildi
		kzt.save()
		self.assertEqual(frappe.db.count("GL Entry"), gl_rows)
		self.assertEqual(self._debts(), [500, 50, 50])

	def test_kz_sale_cancel_keeps_debts(self):
		od, kzt = self._kz()
		wip = self._wip_balance(od.name)
		kzt = self._deliver(kzt, summa=900)
		self.assertAlmostEqual(self._wip_balance(od.name), 0)
		frappe.get_doc("Sales Invoice", kzt.sales_invoice).cancel()
		self.assertEqual(self._debts(), [500, 50, 50])  # qarz to'lanmaguncha qoladi
		self.assertAlmostEqual(self._wip_balance(od.name), wip)  # tannarx yana aktivda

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

	# ---------- Ombor xizmati: har xarajat qatorida o'z kontragenti (2026-12-07) ----------
	def _intake_split(self):
		"""Tushirish: kran — sug'urtachiga (qatorda), gruzchik — qatorda bo'sh (hujjat kontragenti)."""
		self.settings(tushirish_kontragenti=self.kz_party, tushirish_narxi=0)
		od = self._od(20)
		doc = self._intake([(od, 100)], submit=False)
		doc.set(
			"tushirish_xarajatlari",
			[{"harajat_turi": self.acc.tushirish_leaf, "summa": 100, "kontragent": self.container_party}, {"harajat_turi": self.acc.tushirish_leaf, "summa": 60}],
		)
		doc.save(ignore_permissions=True)
		doc.submit()
		return doc

	def test_row_kontragent_field(self):
		field = frappe.get_meta("Ombor Xarajati Item").get_field("kontragent")
		self.assertEqual((field.fieldtype, field.options, field.allow_on_submit, field.in_list_view), ("Link", "Supplier", 1, 1))

	def test_intake_costs_owed_per_row_kontragent(self):
		self._intake_split()
		self.assertEqual([gl_party(p) for p in (self.container_party, self.kz_party)], [100, 60])

	def test_row_kontragent_change_after_submit_moves_debt(self):
		from logistika.erp_for_logistics import ombor_xizmat

		doc = self._intake_split()
		ombor_xizmat.save_costs(
			"Warehouse Intake",
			doc.name,
			[{"harajat_turi": self.acc.tushirish_leaf, "summa": 100, "kontragent": self.insurer}, {"harajat_turi": self.acc.tushirish_leaf, "summa": 60}],
		)
		self.assertEqual([gl_party(p) for p in (self.container_party, self.insurer, self.kz_party)], [0, 100, 60])
		self.assertEqual(frappe.get_doc("Warehouse Intake", doc.name).tushirish_xarajatlari[0].kontragent, self.insurer)

	def test_loading_costs_owed_per_row_kontragent(self):
		from logistika.erp_for_logistics import ombor_xizmat

		self.settings(ortish_kontragenti=self.kz_party, ortish_narxi=0)
		od = self._od(20)
		self._intake([(od, 100)])
		doc = self._loading(od, 100, KZ_A)
		ombor_xizmat.save_costs(
			"KZ Truck Loading",
			doc.name,
			[{"harajat_turi": self.acc.ombor_leaf, "summa": 40}, {"harajat_turi": self.acc.ombor_leaf, "summa": 25, "kontragent": self.container_party}],
			valyuta="USD",
		)
		self.assertEqual([gl_party(p) for p in (self.kz_party, self.container_party)], [40, 25])

	def test_ombor_payer_sees_row_kontragent_debts(self):
		from logistika.erp_for_logistics import ish_stoli

		self._intake_split()
		self.settings(tolovchi_ombor_xizmat="Administrator")
		parties = [r["cells"][0] for r in ish_stoli._tolov("Administrator")["lists"][0]["rows"]]
		self.assertIn(self.container_party, parties)
		self.assertIn(self.kz_party, parties)

	def test_cost_dialog_has_row_kontragent(self):
		js = open(frappe.get_app_path("logistika", "public", "js", "ombor_xizmat.js")).read()
		self.assertIn('fieldname: "kontragent", fieldtype: "Link", options: "Supplier", label: __("Kontragent"), in_list_view: 1', js)
		self.assertIn("kontragent: r.kontragent", js)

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

	def test_cost_entry_section_has_no_intake_list(self):
		"""2026-12-14: ombor xarajatlarida faqat KZ Truck Loading ro'yxati — tushirish (WI) ro'yxati kerak emas."""
		from logistika.erp_for_logistics import ish_stoli

		self.settings(tushirish_xarajat_xodimi="Administrator", ortish_xarajat_xodimi=None, tushirish_narxi=0)
		od = self._od(20)
		self._intake([(od, 100)])
		self.assertIsNone(ish_stoli._xarajat_kiritish("Administrator"))

	def test_cost_entry_user_sees_loadings_without_costs(self):
		from logistika.erp_for_logistics import ish_stoli

		self.settings(tushirish_xarajat_xodimi="Administrator", ortish_xarajat_xodimi="Administrator", tushirish_narxi=0)
		od = self._od(20)
		self._intake([(od, 100)])
		loading = self._loading(od, 100, KZ_A)
		section = ish_stoli._xarajat_kiritish("Administrator")
		self.assertEqual(len(section["lists"]), 1)
		self.assertIn(loading.name, [r["route"][2] for r in section["lists"][0]["rows"]])
		self.assertTrue(all(r["route"][1] == "KZ Truck Loading" for r in section["lists"][0]["rows"]))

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
		stale.gps_offline = 1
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
		krx = self._krx(kzt)
		self.assertEqual(str(frappe.db.get_value("Journal Entry", krx.tannarx_je, "posting_date")), today())  # yozilgan kuni
		krx.haydovchi_summasi = 600
		krx.save()
		self.assertEqual(str(frappe.db.get_value("Journal Entry", krx.reload().tannarx_je, "posting_date")), today())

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

	# --- KZ Reys Xarajati: pul KZ Transit'dan ajratildi (2026-12-06) ---
	def test_krx_created_with_transit_and_settings_currency(self):
		"""2026-12-09: Settings'dagi sug'urta summasi ishlatilmaydi (har reysda qo'lda) — faqat valyuta."""
		self.settings(kz_sugurta_summasi=50, kz_sugurta_valyutasi="CNY")
		_od, kzt = self._kz(sugurta_summa=None)
		krx = self._krx(kzt)
		self.assertEqual((krx.order, krx.kz_truck, krx.haydovchi), (self.order.name, KZ_A, self.kz_driver))
		self.assertEqual((flt(krx.sugurta_summa), krx.sugurta_valyutasi), (0, "CNY"))

	def test_unused_amount_fields_hidden_in_settings(self):
		meta = frappe.get_meta("Logistika Settings")
		# 2026-12-09: bitta "harajat turi" o'rniga — xizmatlar ro'yxati (xizmat -> kontragent)
		for field in ("kz_sugurta_summasi", "broker_xizmat_summa", "tushirish_narxi", "ortish_narxi", "tushirish_harajat_turi", "ortish_harajat_turi"):
			self.assertTrue(meta.get_field(field).hidden, field)
		for field in ("kz_sugurta_valyutasi", "broker_xizmat_valyuta", "ombor_xizmatlari", "ortish_kontragenti"):
			self.assertFalse(meta.get_field(field).hidden, field)

	def test_dangerous_cargo_not_insured(self):
		"""2026-12-09: Order'da "Xavfli yuk" — KZ reysida sug'urta qilinmaydi (qo'lda yozilsa ham 0)."""
		self.settings(kz_sugurta_summasi=50, kz_sugurta_valyutasi="CNY")
		frappe.db.set_value("Order", self.order.name, "xavfli_yuk", 1)
		_od, kzt = self._kz(sugurta_summa=None)
		krx = self._krx(kzt)
		self.assertEqual(flt(krx.sugurta_summa), 0)
		krx.sugurta_summa = 30
		krx.save()
		self.assertEqual(flt(krx.reload().sugurta_summa), 0)

	def test_settings_amount_does_not_reach_trips(self):
		_od, kzt = self._kz(sugurta_summa=None)
		self.assertEqual(self._krx(kzt).sugurta_summa, 0)
		settings = frappe.get_single("Logistika Settings")
		settings.kz_sugurta_summasi = 70
		settings.kz_sugurta_valyutasi = "USD"
		settings.save(ignore_permissions=True)
		self.assertEqual(self._krx(kzt).sugurta_summa, 0)

	# --- 2026-12-08: KZ reysda ovqat puli; Settings'da "Xarajatlar to'lanadigan hisob" kerak emas ---
	def test_krx_food_money_editable_and_owed_to_kz_kontragent(self):
		field = frappe.get_meta("KZ Reys Xarajati").get_field("eski_ovqat_puli")
		self.assertFalse(field.read_only)
		self.assertFalse(field.depends_on)
		_od, kzt = self._kz(kunlik_ovqat_puli=None, boshqa_harajatlar=[])
		krx = self._krx(kzt)
		krx.eski_ovqat_puli = 45
		krx.save()
		kzt.fakt_yetib_borgan = today()
		kzt.save()
		self.assertEqual(gl_party(self.kz_party), 45)
		self.assertAlmostEqual(krx.reload().jami, 500 + 50 + 45)

	def test_payment_account_hidden_in_settings(self):
		self.assertTrue(frappe.get_meta("Logistika Settings").get_field("sugurta_tolov_hisobi").hidden)

	def test_costs_with_kontragent_need_no_payment_account(self):
		self.settings(sugurta_kontragenti=self.insurer, sugurta_tolov_hisobi=None)
		self.assertTrue(tannarx.get_company())
		od = self._od(20, sugurta=1000)
		self._intake([(od, 100)])
		self.assertAlmostEqual(gl_party(self.insurer), flt(1000 * CNY_RATE, 2))

	def test_cost_without_kontragent_and_payment_account_names_the_gap(self):
		self.settings(sugurta_kontragenti=None, sugurta_tolov_hisobi=None)
		od = self._od(20, sugurta=1000)
		with self.assertRaisesRegex(frappe.ValidationError, "kontragent"):
			self._intake([(od, 100)])

	# --- KZ sug'urta o'zgaruvchan (2026-12-07): har reysda qo'lda, Settings — boshlang'ich qiymat ---
	def test_insurance_editable_per_trip(self):
		meta = frappe.get_meta("KZ Reys Xarajati")
		self.assertFalse(meta.get_field("sugurta_summa").read_only)
		self.assertFalse(meta.get_field("sugurta_valyutasi").read_only)
		self.settings(kz_sugurta_summasi=50, kz_sugurta_valyutasi="USD")
		_od, kzt = self._kz(sugurta_summa=None)
		krx = self._krx(kzt)
		krx.sugurta_summa = 90
		krx.save()
		kzt.fakt_yetib_borgan = today()
		kzt.save()
		self.assertEqual(krx.reload().sugurta_summa, 90)
		self.assertAlmostEqual(gl_party(self.insurer), 90)

	def test_trip_without_insurance_stays_zero(self):
		self.settings(kz_sugurta_summasi=50, kz_sugurta_valyutasi="USD")
		_od, kzt = self._kz(sugurta_summa=None)
		krx = self._krx(kzt)
		krx.sugurta_summa = 0
		krx.save()
		kzt.save()  # KZ Transit saqlanishi (on_transit_update) qaytadan 50 qo'ymasin
		self.assertEqual(krx.reload().sugurta_summa, 0)

	def test_krx_costs_have_krx_as_source(self):
		od, kzt = self._kz()
		kzt.fakt_yetib_borgan = today()
		kzt.save()
		krx = self._krx(kzt)
		self.assertAlmostEqual(self._summa_for(od.name, manba_doctype="KZ Reys Xarajati", manba_name=krx.name, turi="Kirim"), 600)
		self.assertEqual(self._summa_for(od.name, manba_doctype="KZ Transit", turi="Kirim"), 0)
		self.assertTrue(krx.tannarx_je)
		self.assertAlmostEqual(krx.jami, 600)

	def test_driver_amount_entered_in_krx_after_arrival(self):
		_od, kzt = self._kz(oldindan_tolov=None)
		kzt.fakt_yetib_borgan = today()
		kzt.save()
		self.assertEqual(gl_party(self.kz_driver), 0)
		krx = self._krx(kzt)
		krx.haydovchi_summasi = 700
		krx.save()
		self.assertEqual(gl_party(self.kz_driver), 700)

	def test_insurance_posted_in_its_own_currency(self):
		_od, kzt = self._kz()
		frappe.db.set_value("KZ Reys Xarajati", self._krx(kzt).name, {"sugurta_valyutasi": "CNY", "sugurta_summa": 100})
		kzt.fakt_yetib_borgan = today()
		kzt.save()
		self.assertAlmostEqual(gl_party(self.insurer), flt(100 * CNY_RATE, 2))
		self.assertEqual(gl_party(self.kz_driver), 500)

	def test_sale_from_krx_mirrors_invoice_and_cancel(self):
		from logistika.erp_for_logistics.doctype.kz_reys_xarajati import kz_reys_xarajati as krx_api

		_od, kzt = self._kz()
		kzt.fakt_yetib_borgan = today()
		kzt.save()
		krx = self._krx(kzt)
		self.assertIn("xarajatlar", krx_api.sotuv_malumoti(krx.name))
		si = krx_api.sotuv_yaratish(krx.name, 900)
		self.assertEqual((kzt.reload().sales_invoice, krx.reload().sales_invoice), (si, si))
		frappe.get_doc("Sales Invoice", si).cancel()
		self.assertEqual((kzt.reload().sales_invoice, krx.reload().sales_invoice), (None, None))

	def test_kz_transit_has_no_money_fields(self):
		meta = frappe.get_meta("KZ Transit")
		for field in ("oldindan_tolov", "sugurta_summa", "kunlik_ovqat_puli", "boshqa_harajatlar", "jami_boshqa", "valyuta", "tolov_hisobi", "tannarx_je"):
			self.assertFalse(meta.has_field(field), field)

	def test_transit_delete_removes_krx_and_its_costs(self):
		_od, kzt = self._kz()
		kzt.fakt_yetib_borgan = today()
		kzt.save()
		krx = self._krx(kzt).name
		frappe.delete_doc("KZ Transit", kzt.name, ignore_permissions=True)
		self.assertFalse(frappe.db.exists("KZ Reys Xarajati", krx))
		self.assertEqual(gl_party(self.kz_driver), 0)

	def _as_old_transit(self, kzt, **old):
		"""2026-12-06 dan oldingi holat: pul KZ Transit ustunlarida, xarajat manbasi — KZ Transit, KRX yo'q."""
		krx = self._krx(kzt)
		frappe.db.sql(
			"update `tabTannarx Harakati` set manba_doctype = 'KZ Transit', manba_name = %s where manba_doctype = 'KZ Reys Xarajati' and manba_name = %s",
			(kzt.name, krx.name),
		)
		sets = ", ".join(f"`{k}` = %s" for k in old)
		frappe.db.sql(f"update `tabKZ Transit` set {sets}, tannarx_je = %s where name = %s", (*old.values(), krx.tannarx_je, kzt.name))
		frappe.db.delete("KZ Reys Xarajati", {"name": krx.name})
		return krx.tannarx_je

	def test_patch_moves_money_to_krx_without_gl_change(self):
		from logistika.patches.v1_1 import kz_reys_xarajati_ajratish

		od, kzt = self._kz()
		kzt.fakt_yetib_borgan = today()
		kzt.save()
		je = self._as_old_transit(kzt, oldindan_tolov=500, sugurta_summa=50, kunlik_ovqat_puli=50, valyuta="USD")
		gl_rows = frappe.db.count("GL Entry")
		kz_reys_xarajati_ajratish.execute()
		krx = self._krx(kzt)
		self.assertEqual((krx.haydovchi_summasi, krx.sugurta_summa, krx.eski_ovqat_puli, krx.tannarx_je), (500, 50, 50, je))
		self.assertAlmostEqual(self._summa_for(od.name, manba_doctype="KZ Reys Xarajati", manba_name=krx.name, turi="Kirim"), 600)
		self.assertEqual(frappe.db.count("GL Entry"), gl_rows)
		krx.save()  # keyingi saqlash — farq yo'q, yangi yozuv yo'q
		self.assertEqual(frappe.db.count("GL Entry"), gl_rows)
		kz_reys_xarajati_ajratish.execute()  # qayta — o'zgarish yo'q
		self.assertEqual(frappe.db.count("KZ Reys Xarajati", {"kz_transit": kzt.name}), 1)

	def test_patch_keeps_old_posting_of_not_arrived_trip(self):  # prod: KZT-00011/13/14/15
		from logistika.patches.v1_1 import kz_reys_xarajati_ajratish

		od, kzt = self._kz()
		kzt.fakt_yetib_borgan = today()
		kzt.save()
		self._as_old_transit(kzt, oldindan_tolov=500, sugurta_summa=50, kunlik_ovqat_puli=50, valyuta="USD")
		frappe.db.set_value("KZ Transit", kzt.name, {"fakt_yetib_borgan": None, "holati": "Yo'lda"})
		kz_reys_xarajati_ajratish.execute()
		self.assertAlmostEqual(self._summa_for(od.name, manba_doctype="KZ Reys Xarajati", turi="Kirim"), 600)

	def test_settings_insurance_save_keeps_legacy_posting(self):  # tekshiruv: KZT-00011/13/14/15 teskari yozilmasin
		od, kzt = self._kz()
		kzt.fakt_yetib_borgan = today()
		kzt.save()
		krx = self._krx(kzt)
		frappe.db.set_value("KZ Transit", kzt.name, {"fakt_yetib_borgan": None, "holati": "Yo'lda"})
		frappe.db.set_value("KZ Reys Xarajati", krx.name, "fakt_yetib_borgan", None)
		gl_rows = frappe.db.count("GL Entry")
		settings = frappe.get_single("Logistika Settings")
		settings.kz_sugurta_summasi = 70
		settings.kz_sugurta_valyutasi = "USD"
		settings.save(ignore_permissions=True)
		self.assertEqual(frappe.db.count("GL Entry"), gl_rows)
		self.assertAlmostEqual(self._summa_for(od.name, manba_doctype="KZ Reys Xarajati", manba_name=krx.name, turi="Kirim"), 600)
