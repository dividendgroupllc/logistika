import frappe
from logistika.testing import LogistikaTestCase as FrappeTestCase
from frappe.utils import flt, today

from logistika.erp_for_logistics import tannarx
from logistika.erp_for_logistics.doctype.order_detail.test_order_detail import fura, make_order_detail
from logistika.erp_for_logistics.tests.test_warehouse_chain import ensure_ombor
from logistika.erp_for_logistics.tests.utils import (
	CNY_RATE,
	ensure_customer,
	ensure_supplier,
	make_order,
	setup_tannarx_settings,
)

PLATE = "粤B12345"
KZ_A = "01A111AA"
KZ_B = "01B222BB"


def pekin(tonnes, qty=100):
	# 2026-12-05: joy — asosiy birlik; fixture'da joy = dona (eski raqamlar o'zgarmaydi).
	return [{"part_name": "P0", "quantity": qty, "total_boxes": qty, "net_weight": tonnes * 1000, "volume_cbm": tonnes * 3}]


class TestTannarx(FrappeTestCase):
	def setUp(self):
		frappe.db.savepoint("tannarx_test")
		self.acc = setup_tannarx_settings()
		self.ombor = ensure_ombor()
		self.order = make_order(kliyent="_T Tannarx Mijoz")
		self.driver = ensure_supplier(
			"_T Tannarx Haydovchi",
			frappe.db.get_single_value("Logistika Settings", "haydovchi_supplier_group"),
			"+8613800138000",
			PLATE,
		)

	def tearDown(self):
		frappe.db.rollback(save_point="tannarx_test")

	# ---------- helpers ----------
	def _od(self, tonnes=20, order=None, **kw):
		data = dict(xitoy_mashina_nomeri=PLATE, xitoy_haydovchi=self.driver, pekin_list=pekin(tonnes))
		data.update(kw)
		return make_order_detail((order or self.order).name, **data)

	def _rows(self, od, **filters):
		return frappe.get_all(
			"Tannarx Harakati",
			filters={"order_detail": od, **filters},
			fields=["turi", "kategoriya", "wip_hisob", "xarajat_hisob", "summa", "kz_fura", "voucher_type", "voucher_no", "tonna"],
		)

	def _sum(self, od, kategoriya):
		return flt(sum(r.summa for r in self._rows(od, kategoriya=kategoriya)), 2)

	def _wip_balance(self, od):
		rows = self._rows(od)
		return flt(
			sum(r.summa for r in rows if r.turi == "Kirim") - sum(r.summa for r in rows if r.turi == "Chiqim"), 2
		)

	def _row(self, od, plate=PLATE):
		return next(r for r in od.furalar if r.xitoy_mashina_nomeri == plate)

	def _intake(self, items, submit=True, plate=PLATE, costs=0, account=None):
		doc = frappe.get_doc(
			{
				"doctype": "Warehouse Intake",
				"sana": today(),
				"fura": plate,
				"ombor": self.ombor,
				"valyuta": "USD",
				"tushirish_xarajatlari": [{"harajat_turi": account or self.acc.tushirish_leaf, "summa": costs}] if costs else [],
				"items": [
					{"order": od.name, "part_name": "P0", "quantity": 100, "fakt_qty": fakt, "net_weight": self._row(od, plate).fakt_tonna * 1000, "volume_cbm": self._row(od, plate).fakt_kub}
					for od, fakt in items
				],
			}
		).insert(ignore_permissions=True)
		if submit:
			doc.submit()
		return doc

	def _loading(self, od, qty, kz, costs=0, plate=PLATE):
		doc = frappe.get_doc(
			{
				"doctype": "KZ Truck Loading",
				"sana": today(),
				"order": od.order,
				"kz_truck": kz,
				"ombor": self.ombor,
				"yuklar": [
					{"order": od.name, "china_truck": plate, "part_name": "P0", "quantity": 100, "fakt_ortilgan": qty, "net_weight": self._row(od, plate).fakt_tonna * 1000, "volume_cbm": self._row(od, plate).fakt_kub}
				],
				"yuklash_xarajatlari": [{"harajat_turi": self.acc.ombor_leaf, "summa": costs}] if costs else [],
			}
		).insert(ignore_permissions=True)
		doc.submit()
		return doc

	# KZ Transit'dagi eski pul maydonlari → KZ Reys Xarajati (2026-12-06).
	KRX_FIELDS = {"oldindan_tolov": "haydovchi_summasi", "kunlik_ovqat_puli": "eski_ovqat_puli", "sugurta_summa": "sugurta_summa", "valyuta": "valyuta", "tolov_hisobi": "tolov_hisobi"}

	def _transit(self, kz, **kw):
		"""KZ Transit + uning reys puli (KZ Reys Xarajati). Pul kwarg'lari eski nomlarda; None — berilmagan."""
		money = {self.KRX_FIELDS[k]: kw.pop(k) for k in list(kw) if k in self.KRX_FIELDS}
		money = {k: v for k, v in money.items() if v is not None}
		extra = kw.pop("boshqa_harajatlar", None) or []
		if extra:
			money["eski_ovqat_puli"] = flt(money.get("eski_ovqat_puli")) + sum(flt(r["summa"]) for r in extra)
		money.setdefault("valyuta", "USD")
		if "sugurta_summa" in money:
			money.setdefault("sugurta_valyutasi", money["valyuta"])
		data = {"doctype": "KZ Transit", "sana": today(), "order": self.order.name, "kz_truck": kz}
		data.update(kw)
		kzt = frappe.get_doc(data).insert(ignore_permissions=True)
		krx = self._krx(kzt)
		krx.update(money)
		krx.save(ignore_permissions=True)
		return kzt.reload()

	def _krx(self, kzt):
		return frappe.get_doc("KZ Reys Xarajati", {"kz_transit": kzt.name})

	def _arrive(self, od, plates=(PLATE,)):
		"""Fura omborga keldi — sug'urta va konteyner shundan keyin yoziladi (2026-12-04)."""
		from logistika.erp_for_logistics import furalar

		for plate in plates:
			furalar.mark_arrived([od.name], plate, today())
		return od.reload()

	def _deliver(self, kzt, summa=1000):
		"""Yuk yetib bordi (sana) va sotuv yaratildi — tannarx shu paytda aktivdan xarajatga o'tadi."""
		kzt.fakt_yetib_borgan = today()
		kzt.save()
		tannarx.create_sale(kzt.reload(), summa)
		return kzt.reload()

	# ---------- tests ----------
	def test_allocate_by_tonnage(self):
		self.assertEqual(tannarx.allocate_by_tonnage(300, {"a": 20, "b": 10}), {"a": 200, "b": 100})
		alloc = tannarx.allocate_by_tonnage(100, {"a": 1, "b": 1, "c": 1})
		self.assertAlmostEqual(sum(alloc.values()), 100)

	def test_truck_row_insurance_to_wip(self):
		od = self._od(sugurta=700)
		self.assertFalse(self._rows(od.name))  # fura hali kelmagan
		od = self._arrive(od)
		rows = {r.kategoriya: r for r in self._rows(od.name)}
		self.assertAlmostEqual(rows["Ichki logistika"].summa, 700 * CNY_RATE)
		self.assertEqual(rows["Ichki logistika"].wip_hisob, self.acc.wip_ichki_hisobi)
		od.reload()
		self.assertFalse(od.tannarx_je)  # Order Detail'ning o'z xarajati yo'q
		je = frappe.get_doc("Journal Entry", fura(od).tannarx_je)
		debit = [a for a in je.accounts if a.debit]
		self.assertTrue(all(a.order_detail == od.name for a in debit))
		self.assertEqual({a.account for a in debit}, {self.acc.wip_ichki_hisobi})

		fura(od).sugurta = 1400
		od.save()
		self.assertEqual(frappe.db.get_value("Journal Entry", je.name, "docstatus"), 1)  # tarix saqlanadi
		self.assertAlmostEqual(self._sum(od.name, "Ichki logistika"), 1400 * CNY_RATE)

		od.reload()
		fura(od).sugurta = 0
		od.save()
		self.assertAlmostEqual(self._wip_balance(od.name), 0)

	def test_each_truck_row_has_own_journal_entry(self):
		od = make_order_detail(
			self.order.name,
			furalar=[
				{"xitoy_mashina_nomeri": "_T T1", "sugurta": 100},
				{"xitoy_mashina_nomeri": "_T T2", "sugurta": 200},
			],
		)
		od = self._arrive(od, ("_T T1", "_T T2"))
		self.assertTrue(fura(od, 0).tannarx_je and fura(od, 1).tannarx_je)
		self.assertNotEqual(fura(od, 0).tannarx_je, fura(od, 1).tannarx_je)
		self.assertAlmostEqual(self._sum(od.name, "Ichki logistika"), 300 * CNY_RATE)
		# Kelgan furani jadvaldan olib tashlab bo'lmaydi; kelmagan fura qatorida xarajat yozilmagan.

	def test_container_cost_on_fura_row(self):
		# 2026-12-02: konteyner — Order Detail'ning har fura qatorida (sarlavhada emas).
		od = self._arrive(self._od(container=1, container_raqami="TGHU1234567", konteyner_summasi=500))
		self.assertAlmostEqual(self._sum(od.name, "Ichki logistika"), 500 * CNY_RATE)
		self.assertEqual(fura(od.reload()).container_raqami, "TGHU1234567")
		self.assertTrue(fura(od).tannarx_je)
		self.assertFalse(frappe.get_meta("Order Detail").has_field("konteyner_summasi"))

	def test_status_change_does_not_repost(self):
		od = self._od(sugurta=700)
		je = fura(od.reload()).tannarx_je
		od.status = "Подготовка фура КЗ"
		od.save()
		self.assertEqual(fura(od.reload()).tannarx_je, je)

	def test_intake_fura_pi(self):
		od1 = self._od(20, xitoy_fura_summasi=1400)
		od2 = self._od(10, order=make_order(kliyent="_T Tannarx Mijoz 2"))
		wi = self._intake([(od1, 100), (od2, 100)])

		pi = frappe.get_doc("Purchase Invoice", fura(od1.reload()).fura_pi)
		self.assertEqual((pi.docstatus, pi.supplier), (1, self.driver))
		self.assertEqual(pi.items[0].expense_account, self.acc.wip_ichki_hisobi)
		# Umumiy fura (2026-12-01): 1400 — butun fura uchun, pekin list 20 t : 10 t bo'yicha.
		self.assertAlmostEqual(pi.base_grand_total, flt(1400 * 2 / 3, 2) * CNY_RATE, places=2)
		pi2 = fura(od2.reload()).fura_pi
		self.assertAlmostEqual(frappe.db.get_value("Purchase Invoice", pi2, "base_grand_total"), flt(1400 / 3, 2) * CNY_RATE, places=2)

		# Tushirish xarajati kiritilmagan — "Yuk tushirib olish" yozuvi yo'q.
		self.assertEqual(self._rows(od1.name, kategoriya="Yuk tushirib olish"), [])

		wi.cancel()
		self.assertEqual(frappe.db.get_value("Purchase Invoice", pi.name, "docstatus"), 2)
		self.assertEqual(frappe.db.get_value("Purchase Invoice", pi2, "docstatus"), 2)
		self.assertFalse(fura(od1.reload()).fura_pi)
		self.assertAlmostEqual(self._wip_balance(od1.name), 0)
		self.assertAlmostEqual(self._wip_balance(od2.name), 0)

	def test_shared_costs_split_by_kub_for_kub_orders(self):
		from logistika.erp_for_logistics.tannarx import allocate_by_tonnage, allocation_weights

		kub_order_1 = make_order(kliyent="_T Tannarx Kub 1", xizmat_olchovi="Kub")
		kub_order_2 = make_order(kliyent="_T Tannarx Kub 2", xizmat_olchovi="Kub")
		# 1-chisi og'ir, lekin kichik (20 t, 10 m³); 2-chisi yengil, lekin katta (10 t, 30 m³).
		od1 = self._od(order=kub_order_1, pekin_list=[{"part_name": "P0", "quantity": 100, "total_boxes": 10, "net_weight": 20000, "volume_cbm": 10}])
		od2 = self._od(order=kub_order_2, pekin_list=[{"part_name": "P0", "quantity": 100, "total_boxes": 10, "net_weight": 10000, "volume_cbm": 30}])
		split = allocate_by_tonnage(400, allocation_weights({od1.name: (20, 10), od2.name: (10, 30)}))
		self.assertAlmostEqual(split[od1.name], 100)
		self.assertAlmostEqual(split[od2.name], 300)

	def test_fractional_tonnage_invoice(self):
		"""2026-12-04: 19.935 t — xizmat mahsuloti "Nos" (butun son) bo'lsa ham Sales Invoice yaratiladi."""
		frappe.db.set_value("UOM", "Nos", "must_be_whole_number", 1)
		od = self._od(20)
		self._intake([(od, 100)])
		self._loading(od, 99.675, KZ_A)  # 19.935 t
		kzt = self._transit(KZ_A)
		self._deliver(kzt, summa=997.55)
		si = frappe.get_doc("Sales Invoice", kzt.sales_invoice)
		self.assertAlmostEqual(si.grand_total, 997.55)  # summa aynan, tonna — tavsifda
		self.assertIn("19.935", si.items[0].description)

	def test_intake_requires_driver_when_fura_sum(self):
		od = self._od(20, xitoy_fura_summasi=1400, xitoy_haydovchi=None)
		with self.assertRaises(frappe.ValidationError):
			self._intake([(od, 100)])

	def test_partial_then_final_delivery(self):
		od = self._od(20, sugurta=1000)
		self._intake([(od, 100)])
		self._loading(od, 60, KZ_A, costs=100)  # 12 t
		self._loading(od, 40, KZ_B)  # 8 t
		china_total = 1000 * CNY_RATE

		kzt_a = self._transit(KZ_A, sugurta_summa=50)
		# KZ sug'urtasi yozilishi bilan aktivga (2026-12-10; avval — yetib borganda): ortish + sug'urta.
		self.assertAlmostEqual(sum(r.summa for r in self._rows(od.name, kz_fura=KZ_A, turi="Kirim")), 50 + 100 * CNY_RATE)
		self._deliver(kzt_a)
		kzt_a.reload()
		out = self._rows(od.name, turi="Chiqim")
		self.assertAlmostEqual(sum(r.summa for r in out if not r.kz_fura), china_total * 12 / 20)
		self.assertAlmostEqual(sum(r.summa for r in out if r.kz_fura == KZ_A), 50 + 100 * CNY_RATE)
		si = frappe.get_doc("Sales Invoice", kzt_a.sales_invoice)
		self.assertEqual((si.docstatus, si.customer), (1, "_T Tannarx Mijoz"))
		self.assertAlmostEqual(si.grand_total, 1000)
		self.assertIn("12", si.items[0].description)

		kzt_b = self._transit(KZ_B)
		self._deliver(kzt_b)
		self.assertAlmostEqual(self._wip_balance(od.name), 0)

	def test_shortage_clears_balance(self):
		od = self._od(20, sugurta=1000)
		self._intake([(od, 90)])  # 18 t keldi
		self._loading(od, 90, KZ_A)
		kzt = self._transit(KZ_A)
		self._deliver(kzt)
		self.assertAlmostEqual(self._wip_balance(od.name), 0)

	def test_undo_delivery(self):
		"""Sotuv (Sales Invoice) bekor qilinsa — tannarx aktivga qaytadi, "Sotuv" tugmasi yana chiqadi."""
		od = self._od(20, sugurta=1000)
		self._intake([(od, 100)])
		self._loading(od, 100, KZ_A)
		kzt = self._deliver(self._transit(KZ_A))
		je, si = kzt.yetkazish_je, kzt.sales_invoice
		frappe.get_doc("Sales Invoice", si).cancel()
		kzt.reload()
		self.assertEqual(frappe.db.get_value("Journal Entry", je, "docstatus"), 2)
		self.assertEqual((kzt.sales_invoice, kzt.yetkazish_je), (None, None))
		self.assertAlmostEqual(self._wip_balance(od.name), 1000 * CNY_RATE)
		tannarx.create_sale(kzt, 1200)  # qayta sotuv
		self.assertAlmostEqual(frappe.db.get_value("Sales Invoice", kzt.reload().sales_invoice, "grand_total"), 1200)
		self.assertAlmostEqual(self._wip_balance(od.name), 0)

	# ---------- sotuv (2026-12-04) ----------
	def test_arrival_alone_keeps_costs_in_asset(self):
		od = self._od(20, sugurta=1000)
		self._intake([(od, 100)])
		self._loading(od, 100, KZ_A)
		kzt = self._transit(KZ_A)
		kzt.fakt_yetib_borgan = today()
		kzt.save()
		kzt.reload()
		self.assertEqual((kzt.sales_invoice, kzt.yetkazish_je), (None, None))
		self.assertAlmostEqual(self._wip_balance(od.name), 1000 * CNY_RATE)
		self.assertFalse(self._rows(od.name, turi="Chiqim"))

	def test_sale_needs_arrival_and_amount(self):
		od = self._od(20)
		self._intake([(od, 100)])
		self._loading(od, 100, KZ_A)
		kzt = self._transit(KZ_A)
		with self.assertRaises(frappe.ValidationError):
			tannarx.create_sale(kzt, 1000)  # hali yetib bormagan
		kzt.fakt_yetib_borgan = today()
		kzt.save()
		with self.assertRaises(frappe.ValidationError):
			tannarx.create_sale(kzt.reload(), 0)
		tannarx.create_sale(kzt, 500)
		with self.assertRaises(frappe.ValidationError):
			tannarx.create_sale(kzt.reload(), 500)  # ikkinchi marta emas

	def test_sale_split_between_order_details_by_load(self):
		od1 = self._od(20, sugurta=1000)
		od2 = self._od(10)
		self._intake([(od1, 100), (od2, 100)])
		loading = frappe.get_doc(
			{
				"doctype": "KZ Truck Loading",
				"sana": today(),
				"order": self.order.name,
				"kz_truck": KZ_A,
				"ombor": self.ombor,
				"yuklar": [
					{"order": od.name, "china_truck": PLATE, "part_name": "P0", "quantity": 100, "fakt_ortilgan": 100, "net_weight": self._row(od).fakt_tonna * 1000, "volume_cbm": self._row(od).fakt_kub}
					for od in (od1, od2)
				],
			}
		).insert(ignore_permissions=True)
		loading.submit()
		kzt = self._deliver(self._transit(KZ_A), summa=900)
		si = frappe.get_doc("Sales Invoice", kzt.sales_invoice)
		amounts = {r.order_detail: r.amount for r in si.items}
		self.assertAlmostEqual(amounts[od1.name], 600)
		self.assertAlmostEqual(amounts[od2.name], 300)
		self.assertEqual({r.income_account for r in si.items}, {frappe.db.get_single_value("Logistika Settings", "daromad_hisobi")})
		self.assertAlmostEqual(self._wip_balance(od1.name), 0)

	def test_arrival_cannot_be_cleared_after_sale(self):
		od = self._od(20)
		self._intake([(od, 100)])
		self._loading(od, 100, KZ_A)
		kzt = self._deliver(self._transit(KZ_A))
		kzt.fakt_yetib_borgan = None
		with self.assertRaises(frappe.ValidationError):
			kzt.save()

	def test_sale_preview_shows_cost_to_move(self):
		od = self._od(20, sugurta=1000)
		self._intake([(od, 100)])
		self._loading(od, 100, KZ_A)
		kzt = self._transit(KZ_A)
		info = tannarx.sale_preview(kzt)
		self.assertAlmostEqual(info["tannarx"], 1000 * CNY_RATE)
		self.assertEqual([r["order_detail"] for r in info["rows"]], [od.name])
		self.assertEqual(info["valyuta"], "USD")

	def test_late_cost_after_full_delivery_goes_to_expense(self):
		od = self._od(20, sugurta=1000)
		self._intake([(od, 100)])
		self._loading(od, 100, KZ_A)
		kzt = self._transit(KZ_A)
		self._deliver(kzt)
		od.reload()
		fura(od).container = 1
		fura(od).konteyner_summasi = 70
		od.save()
		late = self._rows(od.name, xarajat_hisob=self.acc.fura_xarajat_hisobi)
		self.assertEqual([r.turi for r in late], ["Xarajat"])
		self.assertAlmostEqual(self._wip_balance(od.name), 0)

	def test_change_after_delivery_keeps_wip_consistent(self):
		od = self._od(20, sugurta=1000)
		self._intake([(od, 100)])
		self._loading(od, 100, KZ_A)
		kzt = self._transit(KZ_A)
		self._deliver(kzt)
		od.reload()
		fura(od).sugurta = 500  # yetkazilgandan keyin kamaytirildi
		od.save()
		self.assertAlmostEqual(self._wip_balance(od.name), 0)
		expense = sum(
			r.summa for r in self._rows(od.name, xarajat_hisob=self.acc.sugurta_xarajat_hisobi) if r.turi in ("Chiqim", "Xarajat")
		)
		self.assertAlmostEqual(expense, 500 * CNY_RATE)


	def test_report(self):
		from logistika.erp_for_logistics.report.order_tannarxi.order_tannarxi import execute

		od = self._od(20, sugurta=1000)
		self._intake([(od, 100)])
		_cols, data = execute({"order_detail": od.name})
		self.assertEqual(len(data), 1)
		self.assertAlmostEqual(data[0].ichki, 1000 * CNY_RATE)
		self.assertAlmostEqual(data[0].aktivda, 1000 * CNY_RATE)
		self.assertAlmostEqual(data[0].qabul_tonna, 20)
		self.assertAlmostEqual(data[0].tonna_tannarxi, 7)

	# ---------- hisobot: sotuv va foyda (2026-12-04) ----------
	def _report(self, **filters):
		from logistika.erp_for_logistics.report.order_tannarxi.order_tannarxi import execute

		return execute(filters)[1]

	def test_report_sale_and_profit(self):
		od = self._od(20, sugurta=1000)
		self._intake([(od, 100)])
		self._loading(od, 100, KZ_A)
		self._deliver(self._transit(KZ_A), summa=1000)
		row = self._report(order_detail=od.name)[0]
		self.assertAlmostEqual(row.sotuv, 1000)
		self.assertAlmostEqual(row.cogs, 1000 * CNY_RATE)
		self.assertAlmostEqual(row.foyda, flt(1000 - 1000 * CNY_RATE, 2))
		self.assertAlmostEqual(row.foyda_foiz, flt((1000 - 1000 * CNY_RATE) / 10, 2))

	def test_report_counts_export_service_sale(self):
		"""Eksport (broker xizmati) sotuvi Order Detail o'lchovisiz — eksport hujjati → ichki
		deklaratsiya → Order Detail orqali shu yukka yoziladi."""
		od = self._od(20)
		declaration = frappe.db.get_value("Ichki Deklaratsiya", {"order_detail": od.name})
		si = frappe.get_doc(
			{
				"doctype": "Sales Invoice",
				"company": tannarx.get_company(),
				"customer": self.order.kliyent,
				"currency": "USD",
				"items": [{"item_code": frappe.db.get_single_value("Logistika Settings", "logistika_xizmat_item"), "qty": 1, "rate": 150, "uom": "Nos", "conversion_factor": 1, "income_account": frappe.db.get_single_value("Logistika Settings", "daromad_hisobi")}],
				"taxes": [],
			}
		)
		tannarx._ensure_uom(si.items[0].item_code, "Nos")
		si.insert(ignore_permissions=True)
		si.submit()
		frappe.get_doc(
			{"doctype": "Xitoy Eksport Hujjati", "name": "_T XEH SOTUV", "order": self.order.name, "ichki_deklaratsiya": declaration, "sales_invoice": si.name}
		).db_insert()
		self.assertAlmostEqual(self._report(order_detail=od.name)[0].sotuv, 150)

	def test_report_tree_by_documents(self):
		od = self._od(20, sugurta=1000)
		self._intake([(od, 100)])
		self._loading(od, 100, KZ_A)
		kzt = self._deliver(self._transit(KZ_A), summa=1000)
		data = self._report(order=self.order.name, batafsil=1)
		self.assertEqual((data[0].indent, data[0].hujjat_turi, data[0].hujjat), (0, "Order", self.order.name))
		self.assertAlmostEqual(data[0].sotuv, 1000)
		self.assertEqual((data[1].indent, data[1].hujjat), (1, od.name))
		docs = {(r.hujjat_turi, r.hujjat): r for r in data if r.indent == 2}
		self.assertAlmostEqual(docs[("Sales Invoice", kzt.sales_invoice)].sotuv, 1000)
		self.assertAlmostEqual(docs[("KZ Transit", kzt.name)].cogs, 1000 * CNY_RATE)
		self.assertAlmostEqual(docs[("Order Detail", od.name)].jami, 1000 * CNY_RATE)

	# ---------- xarajat guruhlari (2026-11-24) ----------
	def test_groups_per_source(self):
		od = self._od(20, sugurta=1000)
		self._intake([(od, 100)])
		self._loading(od, 100, KZ_A, costs=100)
		self._transit(KZ_A, sugurta_summa=50, fakt_yetib_borgan=today())
		groups = {(r.kategoriya, r.wip_hisob, r.kz_fura or None) for r in self._rows(od.name, turi="Kirim")}
		self.assertEqual(
			groups,
			{
				("Ichki logistika", self.acc.wip_ichki_hisobi, None),
				("Yuk ortish", self.acc.wip_ortish_hisobi, KZ_A),
				("Tashqi logistika", self.acc.wip_tashqi_hisobi, KZ_A),
			},
		)

	def test_peregruz_costs_to_yuk_ortish_with_kz_truck(self):
		od = self._od(20)
		doc = frappe.get_doc(
			{
				"doctype": "Peregruz",
				"sana": today(),
				"order": self.order.name,
				"kz_truck": KZ_A,
				"manba_china_truck": PLATE,
				"valyuta": "USD",
				"yuklar": [{"order": od.name, "china_truck": PLATE, "part_name": "P0", "quantity": 100, "fakt_transload": 100, "net_weight": 20000, "volume_cbm": 60}],
				"yuklash_xarajatlari": [{"harajat_turi": self.acc.ombor_leaf, "summa": 200}],
			}
		).insert(ignore_permissions=True)
		doc.submit()
		rows = self._rows(od.name, turi="Kirim", voucher_type="Journal Entry")
		self.assertEqual(
			[(r.kategoriya, r.wip_hisob, r.kz_fura, r.summa) for r in rows],
			[("Yuk ortish", self.acc.wip_ortish_hisobi, KZ_A, 200)],
		)

	def test_intake_unloading_costs_to_yuk_tushirib_olish(self):
		od = self._od(20)
		wi = self._intake([(od, 100)], costs=300)
		rows = self._rows(od.name, turi="Kirim", voucher_type="Journal Entry")
		self.assertEqual(
			[(r.kategoriya, r.wip_hisob, r.kz_fura, r.summa) for r in rows],
			[("Yuk tushirib olish", self.acc.wip_tushirish_hisobi, None, 300)],
		)
		self.assertTrue(wi.reload().tannarx_je)
		wi.cancel()
		self.assertAlmostEqual(self._wip_balance(od.name), 0)
		self.assertFalse(wi.reload().tannarx_je)

	def test_intake_cost_account_must_be_in_tushirish_group(self):
		od = self._od(20)
		with self.assertRaises(frappe.ValidationError):
			self._intake([(od, 100)], costs=300, account=self.acc.ombor_leaf)

	def _ld(self, kz, costs, account=None, **values):
		values.setdefault("kontragent", self._broker_supplier())
		data = {
			"valyuta": "USD",
			"xarajatlar": [{"harajat_turi": account or self.acc.dokument_leaf, "summa": c} for c in costs],
			**values,
		}
		# 2026-12-01: ortish submit bo'lganda LD o'zi yaratiladi — bo'lsa o'sha to'ldiriladi.
		existing = frappe.db.get_value("Logistic Documentation", {"order": self.order.name, "kz_truck": kz})
		if existing:
			doc = frappe.get_doc("Logistic Documentation", existing)
			doc.update(data)
			doc.save(ignore_permissions=True)
			return doc
		return frappe.get_doc({"doctype": "Logistic Documentation", "order": self.order.name, "kz_truck": kz, **data}).insert(ignore_permissions=True)

	def _broker_supplier(self, name="_T Tashqi hujjatchi"):
		return ensure_supplier(name, frappe.db.get_single_value("Logistika Settings", "haydovchi_supplier_group"))

	def _payable(self, je, supplier):
		return [
			(r.debit, r.credit)
			for r in frappe.get_all("Journal Entry Account", filters={"parent": je, "party_type": "Supplier", "party": supplier}, fields=["debit", "credit"])
		]

	# 2026-11-28: tashqi hujjat — xizmat + summa; JE kontragentga qarz (kreditor, party bilan).
	def test_ld_cost_credits_counterparty_payable(self):
		od = self._od(20)
		self._intake([(od, 100)])
		self._loading(od, 100, KZ_A)
		supplier = self._broker_supplier()
		ld = self._ld(KZ_A, [150], kontragent=supplier)
		je = ld.reload().tannarx_je
		self.assertEqual(self._payable(je, supplier), [(0, 150)])
		account = frappe.db.get_value("Journal Entry Account", {"parent": je, "party": supplier}, "account")
		self.assertEqual(frappe.db.get_value("Account", account, "account_type"), "Payable")

	def test_ld_counterparty_change_moves_debt(self):
		od = self._od(20)
		self._intake([(od, 100)])
		self._loading(od, 100, KZ_A)
		a, b = self._broker_supplier("_T Hujjatchi A"), self._broker_supplier("_T Hujjatchi B")
		ld = self._ld(KZ_A, [150], kontragent=a)
		ld.reload()
		ld.kontragent = b
		ld.save(ignore_permissions=True)
		balance = lambda s: flt(sum(r.credit - r.debit for r in frappe.get_all("GL Entry", filters={"party": s, "is_cancelled": 0}, fields=["debit", "credit"])), 2)  # noqa: E731
		self.assertEqual((balance(a), balance(b)), (0, 150))
		self.assertAlmostEqual(self._sum(od.name, "Dokument"), 150)

	def test_ld_with_counterparty_deleted_reverses_debt(self):
		od = self._od(20)
		self._intake([(od, 100)])
		self._loading(od, 100, KZ_A)
		supplier = self._broker_supplier()
		ld = self._ld(KZ_A, [150], kontragent=supplier)
		frappe.delete_doc("Logistic Documentation", ld.name, ignore_permissions=True)
		balance = flt(sum(r.credit - r.debit for r in frappe.get_all("GL Entry", filters={"party": supplier, "is_cancelled": 0}, fields=["debit", "credit"])), 2)
		self.assertEqual(balance, 0)
		self.assertAlmostEqual(self._sum(od.name, "Dokument"), 0)

	def test_ld_cost_needs_counterparty(self):
		with self.assertRaises(frappe.ValidationError):
			self._ld(KZ_A, [150], kontragent=None)

	def test_ld_costs_to_dokument_after_loading(self):
		od = self._od(20)
		self._intake([(od, 100)])
		self._loading(od, 100, KZ_A)
		ld = self._ld(KZ_A, [150])
		rows = self._rows(od.name, turi="Kirim", kategoriya="Dokument")
		self.assertEqual([(r.wip_hisob, r.kz_fura, r.summa) for r in rows], [(self.acc.wip_dokument_hisobi, KZ_A, 150)])
		self.assertTrue(ld.reload().tannarx_je)
		kzt = self._transit(KZ_A)
		self._deliver(kzt)
		self.assertAlmostEqual(self._wip_balance(od.name), 0)

	def test_ld_costs_posted_when_loading_submitted_later(self):
		od = self._od(20)
		self._ld(KZ_A, [150])  # yuk hali ortilmagan — ogohlantirish, yozuv yo'q
		self.assertEqual(self._rows(od.name, kategoriya="Dokument"), [])
		self._intake([(od, 100)])
		self._loading(od, 100, KZ_A)
		self.assertAlmostEqual(self._sum(od.name, "Dokument"), 150)

	def test_ld_cost_account_must_be_dokument(self):
		with self.assertRaises(frappe.ValidationError):
			self._ld(KZ_A, [150], account=self.acc.ombor_leaf)

	def test_ld_costs_hidden_from_tashqi_broker(self):
		meta = frappe.get_meta("Logistic Documentation")
		self.assertEqual(meta.get_field("xarajatlar").permlevel, 1)
		perms = {(p.role, p.permlevel) for p in meta.permissions}
		self.assertNotIn(("Tashqi broker", 1), perms)
		self.assertNotIn(("Tashqi logistika bo'limi", 1), perms)  # 2026-12-06: pulni Tashqi ko'rmaydi
		self.assertIn(("Buxgalter yordamchisi", 1), perms)

	def _kassa(self, amount, account=None, order=True, submit=True):
		from logistika.erp_for_logistics.tests.utils import TEST_COMPANY, _abbr

		mop = "_T Naqd tannarx"
		if not frappe.db.exists("Mode of Payment", mop):
			frappe.get_doc(
				{"doctype": "Mode of Payment", "mode_of_payment": mop, "type": "Cash", "accounts": [{"company": TEST_COMPANY, "default_account": f"Cash - {_abbr()}"}]}
			).insert(ignore_permissions=True)
		doc = frappe.get_doc(
			{
				"doctype": "Kassa",
				"date": today(),
				"transaction_type": "Расход",
				"mode_of_payment": mop,
				"company": TEST_COMPANY,
				"party_type": "Расходы",
				"expense_account": account or self.acc.kutilmagan_leaf,
				"order": self.order.name if order else None,
				"amount": amount,
			}
		).insert(ignore_permissions=True)
		if submit:
			doc.submit()
		return doc

	def test_kassa_unexpected_cost_split_over_order(self):
		od1 = self._od(30)
		od2 = self._od(10, xitoy_mashina_nomeri="_T K2")
		kassa = self._kassa(400)
		rows = frappe.get_all(
			"Tannarx Harakati",
			filters={"manba_doctype": "Kassa", "manba_name": kassa.name, "turi": "Kirim"},
			fields=["order_detail", "kategoriya", "wip_hisob", "kredit_hisob", "summa"],
		)
		self.assertEqual({r.kategoriya for r in rows}, {"Kutilmagan"})
		self.assertEqual({r.wip_hisob for r in rows}, {self.acc.wip_kutilmagan_hisobi})
		self.assertEqual({r.kredit_hisob for r in rows}, {kassa.cash_account})
		self.assertEqual({r.order_detail: r.summa for r in rows}, {od1.name: 300, od2.name: 100})
		kassa.cancel()
		self.assertAlmostEqual(self._wip_balance(od1.name), 0)
		self.assertAlmostEqual(self._wip_balance(od2.name), 0)

	def test_kassa_order_needs_kutilmagan_account(self):
		self._od(20)
		with self.assertRaises(frappe.ValidationError):
			self._kassa(100, account=self.acc.ombor_leaf, submit=False)

	def test_kassa_without_order_stays_plain_expense(self):
		self._od(20)
		kassa = self._kassa(100, account=self.acc.kutilmagan_leaf, order=False)
		self.assertFalse(frappe.db.exists("Tannarx Harakati", {"manba_doctype": "Kassa", "manba_name": kassa.name}))
		self.assertTrue(kassa.reload().linked_entry)

	def test_ld_costs_not_readable_by_broker_via_child_list(self):
		from logistika.erp_for_logistics.tests.test_ld_jarayon import ensure_user

		self._ld(KZ_A, [150])
		frappe.set_user(ensure_user("_t_tn_broker@example.com", "Tashqi broker"))
		try:
			try:
				rows = frappe.client.get_list(
					frappe.get_meta("Logistic Documentation").get_field("xarajatlar").options,
					parent="Logistic Documentation",
					fields=["parent", "summa"],
				)
			except frappe.PermissionError:
				rows = []
		finally:
			frappe.set_user("Administrator")
		self.assertFalse(any(r.get("summa") for r in rows))

	def test_late_ld_cost_after_truck_delivery_goes_to_expense(self):
		od = self._two_truck_od()
		self._intake([(od, 100)])
		self._loading(od, 100, KZ_A)
		kzt = self._transit(KZ_A)
		self._deliver(kzt)
		before = self._wip_balance(od.name)
		self._ld(KZ_A, [150])  # broker hisobi kech keldi — KZ_A allaqachon yetkazilgan
		self.assertEqual([r.turi for r in self._rows(od.name, kategoriya="Dokument")], ["Xarajat"])
		self.assertAlmostEqual(self._wip_balance(od.name), before)

	def test_cancelled_loading_releases_ld_costs(self):
		od = self._od(20)
		self._intake([(od, 100)])
		kzl = self._loading(od, 100, KZ_A)
		self._ld(KZ_A, [150])
		kzl.cancel()
		rows = self._rows(od.name, kategoriya="Dokument")
		self.assertAlmostEqual(sum(r.summa for r in rows), 0)

	def test_loading_submit_survives_ld_sync_failure(self):
		from unittest.mock import patch

		od = self._od(20)
		self._intake([(od, 100)])
		self._ld(KZ_A, [150])
		with patch.object(tannarx, "sync_ld_costs", side_effect=frappe.ValidationError("LD xato")):
			kzl = self._loading(od, 100, KZ_A)
		self.assertEqual(kzl.docstatus, 1)

	def test_ld_status_move_does_not_resync_costs(self):
		from unittest.mock import patch

		ld = self._ld(KZ_A, [150])
		ld.flags.status_transition = True
		with patch.object(tannarx, "sync_ld_costs") as sync:
			ld.save()
		sync.assert_not_called()

	def test_report_has_six_group_columns(self):
		from logistika.erp_for_logistics.report.order_tannarxi.order_tannarxi import get_columns

		names = [c["fieldname"] for c in get_columns()]
		for field in ("ichki", "tushirish", "ortish", "dokument", "tashqi", "kutilmagan"):
			self.assertIn(field, names)
		self.assertNotIn("sugurta", names)

	# ---------- bir nechta furali yuk ----------
	def _two_truck_od(self):
		from logistika.erp_for_logistics.doctype.order_detail.test_order_detail import make_declaration

		od = make_order_detail(
			self.order.name,
			furalar=[
				{"xitoy_mashina_nomeri": PLATE, "xitoy_haydovchi": self.driver, "sugurta": 100, "xitoy_fura_summasi": 300},
				{"xitoy_mashina_nomeri": "_T B2", "xitoy_haydovchi": self.driver, "sugurta": 200, "xitoy_fura_summasi": 500},
			],
		)
		make_declaration(od, pekin(10), plate=PLATE)
		make_declaration(od, pekin(10), plate="_T B2")
		return od.reload()

	def test_delivering_one_truck_keeps_other_trucks_cost_in_wip(self):
		od = self._two_truck_od()
		self._intake([(od, 100)])
		self._loading(od, 100, KZ_A)
		kzt = self._transit(KZ_A)
		self._deliver(kzt)
		# Kelgan 10 t yetkazildi — birinchi fura xarajati to'liq sotuvga; ikkinchi fura (yo'lda)
		# xarajati u kelganda aktivga yoziladi va o'z sotuviga tushadi.
		self.assertAlmostEqual(self._wip_balance(od.name), 0, places=1)
		self.assertFalse(tannarx.is_fully_delivered(od.name))

	def test_peregruz_with_two_trucks_marks_both_and_bills_both(self):
		od = self._two_truck_od()
		doc = frappe.get_doc(
			{
				"doctype": "Peregruz",
				"sana": today(),
				"order": self.order.name,
				"kz_truck": KZ_A,
				"manba_china_truck": "_T B2",
				"yuklar": [
					{"order": od.name, "china_truck": plate, "part_name": "P0", "quantity": 100, "fakt_transload": 50, "net_weight": 10000, "volume_cbm": 30}
					for plate in (PLATE, "_T B2")
				],
			}
		).insert(ignore_permissions=True)
		doc.submit()
		od.reload()
		self.assertTrue(all(r.fakt_kelish_sanasi for r in od.furalar))
		self.assertTrue(all(r.fura_pi for r in od.furalar))
		doc.cancel()
		od.reload()
		self.assertFalse(any(r.fakt_kelish_sanasi for r in od.furalar))
		self.assertFalse(any(r.fura_pi for r in od.furalar))

	def test_cancelling_one_arrival_keeps_other_documents_mark(self):
		od = self._od(20)
		intake = self._intake([(od, 50)])
		frappe.get_doc(
			{
				"doctype": "Peregruz",
				"sana": today(),
				"order": self.order.name,
				"kz_truck": KZ_A,
				"manba_china_truck": PLATE,
				"yuklar": [{"order": od.name, "china_truck": PLATE, "part_name": "P0", "quantity": 100, "fakt_transload": 50, "net_weight": 20000, "volume_cbm": 60}],
			}
		).insert(ignore_permissions=True).submit()
		intake.cancel()
		self.assertTrue(fura(od.reload()).fakt_kelish_sanasi)

	def test_kub_split_falls_back_to_tonnage_without_volumes(self):
		kub_order = make_order(kliyent="_T Tannarx Kub 3", xizmat_olchovi="Kub")
		od = self._od(order=kub_order, pekin_list=[{"part_name": "P0", "quantity": 100, "total_boxes": 10, "net_weight": 20000, "volume_cbm": 0}])
		from logistika.erp_for_logistics.tannarx import allocate_by_tonnage, allocation_weights

		self.assertAlmostEqual(allocate_by_tonnage(400, allocation_weights({od.name: (20, 0)}))[od.name], 400)

	# ---------- Order Detail'ni o'chirish ----------
	def test_order_detail_with_own_costs_can_be_deleted(self):
		od = self._arrive(self._od(sugurta=700, container=1, konteyner_summasi=100))
		od.status = "Подготовка фура КЗ"
		od.save()  # status tarixi yoziladi
		jes = {r.voucher_no for r in self._rows(od.name)}
		self.assertTrue(jes)
		frappe.get_doc("Ichki Deklaratsiya", fura(od.reload()).ichki_deklaratsiya).delete()
		frappe.delete_doc("Order Detail", od.name)
		self.assertFalse(frappe.db.exists("Order Detail", od.name))
		self.assertEqual(self._rows(od.name), [])
		self.assertEqual({frappe.db.get_value("Journal Entry", je, "docstatus") for je in jes}, {2})
		self.assertFalse(frappe.db.exists("Order Item Status Log", {"order": od.name}))

	def test_order_detail_received_in_warehouse_cannot_be_deleted(self):
		od = self._od(20, sugurta=700)
		self._intake([(od, 100)])
		# WI'da xarajat yo'q (2026-11-19) — bu yerda faqat havola (WI qatori) to'xtatadi.
		frappe.get_doc("Ichki Deklaratsiya", fura(od.reload()).ichki_deklaratsiya).delete()
		with self.assertRaises(frappe.ValidationError) as ctx:
			frappe.delete_doc("Order Detail", od.name)
		# Frappe bog'langan hujjatlarni tartibsiz tekshiradi — WI yoki uning ombor yozuvi (Ombor Harakati).
		self.assertRegex(str(ctx.exception), "Warehouse Intake|Ombor Harakati")
		self.assertTrue(frappe.db.exists("Order Detail", od.name))

	def test_order_detail_can_be_deleted_after_intake_cancelled(self):
		od = self._od(20, xitoy_fura_summasi=1400, sugurta=700)
		wi = self._intake([(od, 100)])
		pi = fura(od.reload()).fura_pi
		wi.cancel()
		wi.delete()  # bekor qilingan hujjat ham havola — Frappe'da avval o'chiriladi
		frappe.get_doc("Ichki Deklaratsiya", fura(od.reload()).ichki_deklaratsiya).delete()
		frappe.delete_doc("Order Detail", od.name)
		self.assertFalse(frappe.db.exists("Order Detail", od.name))
		self.assertEqual(frappe.db.get_value("Purchase Invoice", pi, "docstatus"), 2)
		self.assertFalse(frappe.db.exists("GL Entry", {"order_detail": od.name}))

	def test_active_accounting_document_blocks_delete_with_clear_message(self):
		od = self._od(20)
		je = frappe.get_doc(
			{
				"doctype": "Journal Entry",
				"company": tannarx.get_company(),
				"posting_date": today(),
				"accounts": [
					{"account": self.acc.wip_ichki_hisobi, "debit_in_account_currency": 10, "order_detail": od.name},
					{"account": frappe.db.get_single_value("Logistika Settings", "sugurta_tolov_hisobi"), "credit_in_account_currency": 10},
				],
			}
		).insert(ignore_permissions=True)
		je.submit()
		frappe.get_doc("Ichki Deklaratsiya", fura(od.reload()).ichki_deklaratsiya).delete()
		with self.assertRaises(frappe.ValidationError) as ctx:
			frappe.delete_doc("Order Detail", od.name)
		self.assertIn(je.name, str(ctx.exception))
		self.assertNotIn("GL Entry", str(ctx.exception))
