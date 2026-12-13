"""KZ fura rejasi (2026-11-30):
1) Truck Dispatch — KZ fura aniq Xitoy furalariga biriktiriladi (sig'im bo'yicha tanlash, to'lish %);
   Yuklar kuzatuvida KZ fura faqat biriktirilgan Xitoy fura qatorida.
2) KZ Ortish Rejasi — ofis (Ichki logistika bo'limi) ortiladigan yukni belgilaydi; omborchining
   KZ Truck Loading'i faqat reja yuklarini tortadi; ortilgach rejaga fakt va tarozi yoziladi.
3) Tushirish/ortish xarajati — Logistika Settings'dagi kontragentga qarz; xarajatni Xitoy ichki
   logistikasi (submitdan keyin ham) kiritadi, omborchi ko'rmaydi.
4) Yuklar kuzatuvida kim tushirgani / ortgani.
5) Order'da "Xitoy eksport deklaratsiyasini / ED-CMR'ni biz qilamiz" belgilari."""

from unittest.mock import patch

import frappe
from frappe.utils import today

from logistika.erp_for_logistics import kz_reja, ombor_ledger, ombor_xizmat, yuklar_kuzatuvi
from logistika.erp_for_logistics.doctype.order_detail.test_order_detail import make_declaration, make_order_detail
from logistika.erp_for_logistics.doctype.truck_dispatch import truck_dispatch
from logistika.erp_for_logistics.tests import test_tannarx as base
from logistika.erp_for_logistics.tests.test_ld_jarayon import ensure_user, make_ld
from logistika.erp_for_logistics.tests.utils import ensure_account, ensure_supplier_group

P1, P2, P3 = "_T KR1", "_T KR2", "_T KR3"
KZ_A, KZ_B = base.KZ_A, base.KZ_B
XIL = "Xitoy Ichki Logistikasi"


def pekin(tonnes, qty=100):
	# 2026-12-05: joy — asosiy birlik; fixture'da joy = dona (eski raqamlar o'zgarmaydi).
	return [{"part_name": "P0", "quantity": qty, "total_boxes": qty, "net_weight": tonnes * 1000, "volume_cbm": tonnes * 3}]


class TestKzReja(base.TestTannarx):
	def setUp(self):
		super().setUp()
		patch("logistika.erp_for_logistics.bosqich_xabar._queue").start()
		for key in ("tushirish", "ortish"):
			frappe.db.set_single_value("Logistika Settings", f"{key}_kontragenti", None)
			frappe.db.set_single_value("Logistika Settings", f"{key}_narxi", 0)

	def tearDown(self):
		patch.stopall()
		frappe.set_user("Administrator")
		super().tearDown()

	# ---------- helpers ----------
	def multi(self, tonnes=(10, 12, 15)):
		od = make_order_detail(self.order.name, furalar=[{"xitoy_mashina_nomeri": p} for p in (P1, P2, P3)])
		for plate, t in zip((P1, P2, P3), tonnes):
			make_declaration(od, pekin(t), plate=plate)
		return od.reload()

	def dispatch(self, kz, tonna=25, plates=()):
		return frappe.get_doc(
			{
				"doctype": "Truck Dispatch",
				"hujjat_sanasi": today(),
				"order": self.order.name,
				"mashina_raqami": kz,
				"tonna": tonna,
				"kub": 90,
				"xitoy_furalar": [{"china_truck": p} for p in plates],
			}
		).insert(ignore_permissions=True)

	def plan(self, kz, reja=None, submit=True):
		rows = kz_reja.plan_rows(self.order.name, kz)
		for r in rows:
			if reja is not None:
				r["reja_miqdor"] = reja
		doc = frappe.get_doc({"doctype": "KZ Ortish Rejasi", "sana": today(), "order": self.order.name, "kz_truck": kz, "yuklar": rows})
		doc.insert(ignore_permissions=True)
		if submit:
			doc.submit()
		return doc

	def tracker(self, plate):
		return [r for r in yuklar_kuzatuvi.rows()["rows"] if r["plate"] == plate]

	# ---------- 1) Truck Dispatch: Xitoy furalarga biriktirish ----------
	def test_dispatch_assigns_china_trucks_with_fill(self):
		od = self.multi()
		td = self.dispatch(KZ_A, 25, [P1, P2])
		self.assertEqual(td.china_truck, f"{P1}, {P2}")
		self.assertEqual({r.order_detail for r in td.xitoy_furalar}, {od.name})
		self.assertAlmostEqual(td.toldirish_foiz, 88)  # (10 + 12) / 25
		with self.assertRaises(frappe.ValidationError):
			self.dispatch(KZ_B, 25, ["_T BEGONA"])

	def test_suggest_fits_capacity_and_skips_taken(self):
		self.multi()
		self.dispatch(KZ_A, 15, [P2])
		self.assertEqual(truck_dispatch.suggest_china_trucks(self.order.name, 25), [P1, P3])  # 10 + 15
		self.assertEqual(truck_dispatch.suggest_china_trucks(self.order.name, 12), [P1])

	def test_tracker_shows_kz_only_on_assigned_rows(self):
		self.multi()
		self.dispatch(KZ_A, 25, [P1])
		self.dispatch(KZ_B, 30)  # umumiy — biriktirilmagan furalarda
		kz = {p: {k["truck"]: k for k in self.tracker(p)[0]["kz"]} for p in (P1, P2)}
		self.assertEqual(set(kz[P1]), {KZ_A})
		self.assertEqual(set(kz[P2]), {KZ_B})
		self.assertAlmostEqual(kz[P1][KZ_A]["toldirish"], 40)

	# ---------- 1b) Bo'lib ortish (2026-12-03): bitta Xitoy fura — ikki KZ furaga ----------
	def test_china_truck_split_between_kz_trucks(self):
		self.multi()
		self.dispatch(KZ_A, 25, [P1, P3])
		info = {t["plate"]: t for t in truck_dispatch.china_trucks(self.order.name)}
		self.assertEqual(info[P3]["band"], [KZ_A])
		self.assertTrue(info[P3]["bolinadi"])  # boshqa KZ furaga ham biriktirsa bo'ladi
		self.assertFalse(info[P3]["ortilgan"])
		td = self.dispatch(KZ_B, 30, [P3])
		self.assertEqual(td.china_truck, P3)

	def test_partly_loaded_truck_shows_remainder(self):
		od = self._od(20)
		self._intake([(od, 100)])
		self._loading(od.reload(), 50, KZ_A)  # yarmi ortildi
		row = next(t for t in truck_dispatch.china_trucks(self.order.name) if t["plate"] == base.PLATE)
		self.assertFalse(row["ortilgan"])
		self.assertTrue(row["qisman"])
		self.assertAlmostEqual(row["tonna"], 10, places=2)  # qolgan yarmi
		self._loading(od.reload(), 50, KZ_B)  # qolgani ham
		row = next(t for t in truck_dispatch.china_trucks(self.order.name) if t["plate"] == base.PLATE)
		self.assertTrue(row["ortilgan"])

	# ---------- 2) KZ Ortish Rejasi ----------
	def test_plan_rows_from_pekin_before_arrival(self):
		self.multi()
		self.dispatch(KZ_A, 25, [P1])
		rows = kz_reja.plan_rows(self.order.name, KZ_A)
		self.assertEqual([(r["china_truck"], r["manba"], r["mavjud"]) for r in rows], [(P1, "Pekin list", 100)])
		doc = self.plan(KZ_A, reja=50, submit=False)
		self.assertEqual(doc.xodim, "Administrator")
		self.assertAlmostEqual(doc.jami_tonna, 5)
		self.assertAlmostEqual(doc.toldirish_foiz, 20)
		doc.yuklar[0].reja_miqdor = 150
		with self.assertRaises(frappe.ValidationError):
			doc.save()

	def test_loading_follows_plan_and_reports_back(self):
		od = self._od(20)
		self._intake([(od, 100)])
		self.dispatch(KZ_A, 25)
		plan = self.plan(KZ_A, reja=60)
		self.assertEqual(plan.holat, "Reja")
		pulled = ombor_ledger.pull_for_kz_loading(self.order.name, KZ_A)
		self.assertEqual([(r["part_name"], r["reja"]) for r in pulled], [("P0", 60)])
		kzl = frappe.get_doc(
			{"doctype": "KZ Truck Loading", "sana": today(), "order": self.order.name, "kz_truck": KZ_A, "bosh_vazn": 15, "chiqish_vazn": 27.5,
				"yuklar": [{**r, "fakt_ortilgan": 60} for r in pulled]}
		).insert(ignore_permissions=True)
		self.assertEqual(kzl.ortish_rejasi, plan.name)
		self.assertEqual(kzl.foydalanuvchi, "Administrator")
		kzl.submit()
		plan.reload()
		self.assertEqual((plan.holat, plan.kz_truck_loading), ("Ortildi", kzl.name))
		self.assertAlmostEqual(plan.fakt_tonna, 12)
		self.assertAlmostEqual(plan.tarozi_yuk_vazni, 12.5)
		kzl.cancel()
		plan.reload()
		self.assertEqual((plan.holat, plan.kz_truck_loading), ("Reja", None))

	def test_plan_permissions(self):
		self.assertTrue(frappe.has_permission("KZ Ortish Rejasi", "create", user=ensure_user("_t_kr_il@example.com", "Ichki logistika bo'limi")))
		omb = ensure_user("_t_kr_omb@example.com", "Omborchi")
		self.assertFalse(frappe.has_permission("KZ Ortish Rejasi", "create", user=omb))
		self.assertTrue(frappe.has_permission("KZ Ortish Rejasi", "read", user=omb))

	# ---------- 3) Ombor xizmatlari — kontragentga qarz ----------
	def test_cost_fields_hidden_from_omborchi(self):
		for dt, table in (("Warehouse Intake", "tushirish_xarajatlari"), ("KZ Truck Loading", "yuklash_xarajatlari")):
			meta = frappe.get_meta(dt)
			for field in (table, "kontragent", "valyuta", "tolov_hisobi"):
				self.assertEqual(meta.get_field(field).permlevel, 1, (dt, field))
			level1 = {p.role: p for p in meta.permissions if p.permlevel == 1}
			self.assertNotIn("Omborchi", level1, dt)
			self.assertTrue(level1[XIL].write, dt)
			self.assertTrue(level1["Buxgalter yordamchisi"].read, dt)

	def test_settings_supplier_default_cost_becomes_debt(self):
		"""2026-12-09: Settings'da narx yo'q — xizmat (harajat turi) va kontragent; summani kirituvchi yozadi."""
		from logistika.erp_for_logistics import ombor_xizmat

		supplier = base.ensure_supplier("_T Tushiruvchi", ensure_supplier_group("_T Ombor xizmati"))
		frappe.db.set_single_value("Logistika Settings", {
			"tushirish_kontragenti": supplier, "tushirish_narxi": 300, "tushirish_harajat_turi": self.acc.tushirish_leaf, "ombor_xizmat_valyuta": "USD"})
		od = self._od(20)
		wi = self._intake([(od, 100)])
		self.assertEqual(wi.kontragent, supplier)
		self.assertEqual(wi.tushirish_xarajatlari, [])  # eski narx maydoni endi qo'shilmaydi
		self.assertEqual(wi.foydalanuvchi, "Administrator")
		# Ro'yxat bo'sh — eski bitta "harajat turi" maydoni ishlatiladi
		self.assertEqual(
			ombor_xizmat.cost_defaults("Warehouse Intake"),
			{"xizmatlar": [{"harajat_turi": self.acc.tushirish_leaf, "kontragent": supplier}], "kontragent": supplier},
		)
		ombor_xizmat.save_costs("Warehouse Intake", wi.name, [{"harajat_turi": self.acc.tushirish_leaf, "summa": 300}])
		je = frappe.get_doc("Journal Entry", wi.reload().tannarx_je)
		self.assertIn(("Supplier", supplier), {(a.party_type, a.party) for a in je.accounts if a.credit})

	def _xizmatlar(self, rows):
		settings = frappe.get_single("Logistika Settings")
		settings.set("ombor_xizmatlari", rows)
		settings.save(ignore_permissions=True)

	def test_settings_service_list_gives_each_service_its_supplier(self):
		"""2026-12-09: Settings'da xizmatlar ro'yxati (xizmat -> kontragent); xarajat kiritilganda
		xizmat tanlanadi, kontragent ro'yxatdan o'zi qo'yiladi, summani kirituvchi yozadi."""
		group = frappe.db.get_value("Account", self.acc.tushirish_leaf, "parent_account")
		forklift = ensure_account("_T G Forklift rasxod", group)
		s1 = base.ensure_supplier("_T Tushiruvchi A", ensure_supplier_group("_T Ombor xizmati"))
		s2 = base.ensure_supplier("_T Forklift B", ensure_supplier_group("_T Ombor xizmati"))
		s3 = base.ensure_supplier("_T Ortuvchi C", ensure_supplier_group("_T Ombor xizmati"))
		self._xizmatlar([
			{"qayerda": "Tushirish", "harajat_turi": self.acc.tushirish_leaf, "kontragent": s1},
			{"qayerda": "Tushirish", "harajat_turi": forklift, "kontragent": s2},
			{"qayerda": "Ortish", "harajat_turi": self.acc.ombor_leaf, "kontragent": s3},
		])
		self.assertEqual(
			ombor_xizmat.cost_defaults("Warehouse Intake")["xizmatlar"],
			[{"harajat_turi": self.acc.tushirish_leaf, "kontragent": s1}, {"harajat_turi": forklift, "kontragent": s2}],
		)
		self.assertEqual(
			ombor_xizmat.cost_defaults("KZ Truck Loading")["xizmatlar"], [{"harajat_turi": self.acc.ombor_leaf, "kontragent": s3}]
		)
		od = self._od(20)
		wi = self._intake([(od, 100)])
		ombor_xizmat.save_costs("Warehouse Intake", wi.name, [
			{"harajat_turi": self.acc.tushirish_leaf, "summa": 300},
			{"harajat_turi": forklift, "summa": 50},
			{"harajat_turi": forklift, "summa": 0},  # summasi yo'q qator tashlanadi
		], valyuta="USD")
		rows = wi.reload().tushirish_xarajatlari
		self.assertEqual([(r.harajat_turi, r.summa, r.kontragent) for r in rows], [(self.acc.tushirish_leaf, 300, s1), (forklift, 50, s2)])
		je = frappe.get_doc("Journal Entry", wi.tannarx_je)
		self.assertEqual({a.party for a in je.accounts if a.credit}, {s1, s2})

	def test_settings_service_must_be_in_its_folder(self):
		s1 = base.ensure_supplier("_T Tushiruvchi A", ensure_supplier_group("_T Ombor xizmati"))
		with self.assertRaises(frappe.ValidationError):
			self._xizmatlar([{"qayerda": "Tushirish", "harajat_turi": self.acc.ombor_leaf, "kontragent": s1}])

	def test_logistics_enters_costs_after_submit(self):
		supplier = base.ensure_supplier("_T Ortuvchi", ensure_supplier_group("_T Ombor xizmati"))
		frappe.db.set_single_value("Logistika Settings", "ortish_kontragenti", supplier)
		od = self._od(20)
		self._intake([(od, 100)])
		kzl = self._loading(od.reload(), 100, KZ_A)
		self.assertEqual(kzl.kontragent, supplier)
		self.assertFalse(kzl.tannarx_je)
		def save(summa, user):
			frappe.set_user(user)
			try:
				return ombor_xizmat.save_costs("KZ Truck Loading", kzl.name, [{"harajat_turi": self.acc.ombor_leaf, "summa": summa}], valyuta="USD")
			finally:
				frappe.set_user("Administrator")

		with self.assertRaises(frappe.PermissionError):  # omborchi xarajat kirita olmaydi
			save(500, ensure_user("_t_kr_omb3@example.com", "Omborchi"))
		save(500, ensure_user("_t_kr_xil@example.com", XIL))
		first = self._sum(od.name, "Yuk ortish")
		self.assertGreater(first, 0)
		save(250, "_t_kr_xil@example.com")
		self.assertAlmostEqual(self._sum(od.name, "Yuk ortish"), first / 2, 1)
		je = frappe.get_doc("Journal Entry", frappe.db.get_value("KZ Truck Loading", kzl.name, "tannarx_je"))
		self.assertIn(("Supplier", supplier), {(a.party_type, a.party) for a in je.accounts if a.party})

	def test_omborchi_does_not_receive_costs(self):
		od = self._od(20)
		wi = self._intake([(od, 100)], costs=100)
		omb = ensure_user("_t_kr_omb2@example.com", "Omborchi")
		frappe.set_user(omb)
		doc = frappe.get_doc("Warehouse Intake", wi.name)
		doc.apply_fieldlevel_read_permissions()
		self.assertFalse(doc.get("tushirish_xarajatlari"))
		self.assertFalse(doc.get("tannarx_je"))

	# ---------- 4) kim tushirdi / ortdi ----------
	def test_tracker_shows_who_unloaded_and_loaded(self):
		od = self._od(20)
		self._intake([(od, 100)])
		self.dispatch(KZ_A, 25)
		self._loading(od.reload(), 100, KZ_A)
		row = self.tracker(base.PLATE)[0]
		admin = frappe.utils.get_fullname("Administrator")  # bazada to'liq ismi boshqacha bo'lishi mumkin
		self.assertEqual(row["qayerda"]["tushirdi"], admin)
		self.assertEqual(row["kz"][0]["ortdi"], admin)

	# ---------- 5) Order: hujjatlarni biz qilamizmi ----------
	def test_order_document_flags_default_on(self):
		meta = frappe.get_meta("Order")
		for field in ("xitoy_eksport_bizda", "ed_cmr_bizda"):
			self.assertEqual(str(meta.get_field(field).default), "1")
			self.assertTrue(meta.get_field(field).allow_on_submit)
		self.assertEqual(frappe.db.get_value("Order", self.order.name, "ed_cmr_bizda"), 1)

	def test_export_by_client_blocks_xeh(self):
		od = self._od(20)
		self._intake([(od, 100)])
		self._loading(od.reload(), 100, KZ_A)
		frappe.db.set_value("Order", self.order.name, "xitoy_eksport_bizda", 0)
		with self.assertRaisesRegex(frappe.ValidationError, "mijoz"):
			frappe.get_doc({"doctype": "Xitoy Eksport Hujjati", "sana": today(), "order": self.order.name, "furalar": [{"fura": KZ_A}]}).insert(
				ignore_permissions=True
			)
		self.dispatch(KZ_A, 25)
		self.assertTrue(self.tracker(base.PLATE)[0]["kz"][0]["xeh_mijozda"])

	def test_ed_by_client_cmr_still_required(self):  # 2026-12-03: CMR har doim biz
		from logistika.erp_for_logistics.doctype.logistic_documentation.logistic_documentation import _require_ready

		ld = make_ld(self.order.name, KZ_A)
		frappe.db.set_value("Order", self.order.name, "ed_cmr_bizda", 0)
		with self.assertRaises(frappe.ValidationError):
			_require_ready(ld)
		ld.ed_cmr_tayyor = 1
		_require_ready(ld)


for _name in dir(base.TestTannarx):
	if _name.startswith("test_") and _name not in TestKzReja.__dict__:
		setattr(TestKzReja, _name, None)
