"""Rol bo'yicha shaxsiy ish sahifasi (/app/ish-stoli, 2026-11-24): har kim faqat o'z roli bo'limini."""

import frappe
from logistika.testing import LogistikaTestCase as FrappeTestCase
from frappe.utils import add_days, fmt_money, today

from logistika.erp_for_logistics import ish_stoli
from logistika.erp_for_logistics.doctype.order_detail.test_order_detail import make_order_detail
from logistika.erp_for_logistics.tests.test_ld_jarayon import ensure_user
from logistika.erp_for_logistics.tests.utils import make_order, setup_logistika_settings

ROLES = {
	"xil": "Xitoy Ichki Logistikasi",
	"om": "Omborchi",
	"ilb": "Ichki logistika bo'limi",
	"tlb": "Tashqi logistika bo'limi",
	"br": "Broker",
	"tb": "Tashqi broker",
	"bx": "Buxgalter yordamchisi",
	"zo": "Zakaz oluvchi",
}


class TestIshStoli(FrappeTestCase):
	def setUp(self):
		frappe.db.savepoint("ish")
		setup_logistika_settings()
		self.order = make_order(kliyent="_T ISH Mijoz")
		self.od = make_order_detail(
			self.order.name,
			furalar=[
				{"xitoy_mashina_nomeri": "_T IS1", "kelish_sanasi": add_days(today(), -3), "taxminiy_tonna": 30},
				{"xitoy_mashina_nomeri": "_T IS2", "kelish_sanasi": today(), "taxminiy_tonna": 20},
			],
		)
		self.users = {k: ensure_user(f"_t_ish_{k}@example.com", role) for k, role in ROLES.items()}

	def tearDown(self):
		frappe.set_user("Administrator")
		frappe.db.rollback(save_point="ish")

	def sections(self, key):
		frappe.set_user(self.users[key])
		try:
			return {s["key"]: s for s in ish_stoli.ish_stoli()["sections"]}
		finally:
			frappe.set_user("Administrator")

	def test_each_role_sees_only_own_section(self):
		for key in ROLES:
			self.assertEqual(list(self.sections(key)), [key], key)

	def test_section_shape(self):
		for key in ROLES:
			s = self.sections(key)[key]
			self.assertTrue(s["title"] and s["kpis"], key)
			for lst in s["lists"]:
				# 2026-12-12: yuklar paneli (ochiladigan guruhlar) — alohida tur.
				need = {"title", "groups", "jami"} if lst.get("kind") == "cargo" else {"title", "columns", "rows"}
				self.assertTrue(need <= set(lst), key)

	def test_china_logistics_sees_late_truck(self):
		s = self.sections("xil")["xil"]
		late = next(k for k in s["kpis"] if k["key"] == "late")
		self.assertGreaterEqual(late["value"], 1)
		rows = [r for lst in s["lists"] for r in lst["rows"]]
		self.assertIn("_T IS1", [r["cells"][0] for r in rows])

	def test_china_logistics_rows_coloured_by_action(self):
		"""Rang va "Nima qilish kerak" (2026-12-05): kechikkan — qizil, pekin list / sana yo'q — sariq,
		2 kun ichida keladi — ko'k (kuzatish), hammasi joyida — yashil; tartib shu bo'yicha."""
		od = make_order_detail(
			self.order.name,
			furalar=[
				{"xitoy_mashina_nomeri": "_T ISB", "kelish_sanasi": add_days(today(), 1)},
				{"xitoy_mashina_nomeri": "_T ISG", "kelish_sanasi": add_days(today(), 10)},
				{"xitoy_mashina_nomeri": "_T ISD", "kelish_sanasi": None},
			],
		)
		for f in od.furalar:
			if f.xitoy_mashina_nomeri in ("_T ISB", "_T ISG"):
				frappe.db.set_value(f.doctype, f.name, "fakt_tonna", 5)
		s = self.sections("xil")["xil"]
		lst = s["lists"][0]
		self.assertIn("Nima qilish kerak", lst["columns"])
		mine = {r["cells"][0]: r for r in lst["rows"] if r["cells"][0].startswith("_T IS")}
		self.assertEqual(
			{p: r["tone"] for p, r in mine.items()},
			{"_T IS1": "red", "_T IS2": "amber", "_T ISD": "amber", "_T ISB": "blue", "_T ISG": "green"},
		)
		action = lst["columns"].index("Nima qilish kerak")
		self.assertIn("pekin list", mine["_T IS1"]["cells"][action].lower())
		self.assertIn("kelish sana", mine["_T ISD"]["cells"][action].lower())
		order = [r["tone"] for r in lst["rows"]]
		rank = {"red": 0, "amber": 1, "blue": 2, "green": 3}
		self.assertEqual(order, sorted(order, key=rank.get))
		no_date = next(k for k in s["kpis"] if k["key"] == "no_date")
		self.assertGreaterEqual(no_date["value"], 1)

	def test_warehouse_sees_arriving_today(self):
		s = self.sections("om")["om"]
		rows = [r["cells"][0] for lst in s["lists"] for r in lst["rows"]]
		self.assertIn("_T IS2", rows)

	def test_outside_broker_sees_only_own_ld(self):
		from logistika.erp_for_logistics.tests.mini_app_utils import make_ld

		own = make_ld(self.order.name, kz_truck="_T ISKZ1")
		other = make_ld(self.order.name, kz_truck="_T ISKZ2")
		frappe.db.set_value("Logistic Documentation", own, {"status": "Tranzitniy oformleniya qilinyapti", "broker": self.users["tb"]})
		frappe.db.set_value("Logistic Documentation", other, {"status": "Tranzitniy oformleniya qilinyapti", "broker": "Administrator"})
		rows = [r["route"][-1] for lst in self.sections("tb")["tb"]["lists"] for r in lst["rows"]]
		self.assertIn(own, rows)
		self.assertNotIn(other, rows)

	def test_system_manager_gets_admin_link(self):
		data = ish_stoli.ish_stoli()
		self.assertEqual(data["sections"][0]["key"], "admin")
		self.assertEqual({r.role for r in frappe.get_doc("Page", "ish-stoli").roles} >= set(ROLES.values()), True)

	def test_no_role_no_sections(self):
		user = ensure_user("_t_ish_none@example.com", "Blogger")
		frappe.set_user(user)
		try:
			self.assertEqual(ish_stoli.ish_stoli()["sections"], [])
		finally:
			frappe.set_user("Administrator")

	def test_accountant_sees_warehouse_costs(self):  # 2026-11-29
		from logistika.erp_for_logistics.tests.mini_app_utils import raw_insert

		wi = raw_insert({"doctype": "Warehouse Intake", "sana": today(), "fura": "_T IS1", "valyuta": "USD",
			"tushirish_xarajatlari": [{"harajat_turi": "_T acc", "summa": 120}, {"harajat_turi": "_T acc", "summa": 30}]})
		s = self.sections("bx")["bx"]
		costs = next(lst for lst in s["lists"] if lst["title"] == "Ombor xarajatlari (30 kun)")
		row = next(r for r in costs["rows"] if r["route"][-1] == wi.name)
		self.assertIn("150", " ".join(str(c) for c in row["cells"]))


# ---------------------------------------------------------------- 2026-12-04: qayta qurish ----


	def test_china_logistics_columns(self):
		"""2026-12-06: Yuk o'rniga mijoz; fura summasi, sug'urta, zavoddan chiqqan va kelish sanasi;
		oxirgi ustun — oxirgi kuzatuv (slijeniya) joyi va sanasi."""
		self.od.reload()
		row = next(f for f in self.od.furalar if f.xitoy_mashina_nomeri == "_T IS1")
		row.xitoy_fura_summasi, row.sugurta = 25000, 140
		self.od.append("kunlik_kuzatuv", {"fura": "_T IS1", "sana": add_days(today(), -2), "vaqt": "09:00:00", "qayerdaligi": "Lanzhou"})
		self.od.append("kunlik_kuzatuv", {"fura": "_T IS1", "sana": add_days(today(), -1), "vaqt": "10:30:00", "qayerdaligi": "Urumqi"})
		self.od.save(ignore_permissions=True)
		frappe.db.set_value(row.doctype, row.name, "zavoddan_chiqish_sanasi", add_days(today(), -6))
		lst = self.sections("xil")["xil"]["lists"][0]
		self.assertEqual(
			lst["columns"],
			["Fura", "Mijoz", "Fura summasi", "Sug'urta", "Zavoddan chiqqan", "Kelish sanasi", "Kechikish", "Pekin list", "Nima qilish kerak", "Oxirgi slijeniya"],
		)
		cells = dict(zip(lst["columns"], next(r["cells"] for r in lst["rows"] if r["cells"][0] == "_T IS1")))
		self.assertEqual(cells["Mijoz"], "_T ISH Mijoz")
		self.assertEqual(cells["Fura summasi"], fmt_money(25000, currency="CNY"))  # Order Detail valyutasi — CNY
		self.assertEqual(cells["Sug'urta"], fmt_money(140, currency="CNY"))
		self.assertIn(str(add_days(today(), -6)), cells["Zavoddan chiqqan"])
		self.assertEqual(cells["Kelish sanasi"], str(add_days(today(), -3)))
		self.assertEqual(cells["Oxirgi slijeniya"], f"Urumqi · {add_days(today(), -1)} 10:30")


	def test_warehouse_sees_expected_china_and_kz_trucks_with_phones(self):
		"""2026-12-06: omborchi (telefondan) — omborga keladigan Xitoy furalari va ortishga keladigan
		KZ furalar: raqam, yuk, qachon, haydovchi telefoni."""
		make_order_detail(self.order.name, furalar=[{"xitoy_mashina_nomeri": "_T IS3", "kelish_sanasi": add_days(today(), 7), "xitoy_fura_telefon": "+8613800000001"}])
		for name, plate in (("_T TD ISH", "_T KZ ISH"), ("_T TD ISH2", "_T KZ DONE")):
			frappe.get_doc({"doctype": "Truck Dispatch", "name": name, "order": self.order.name, "mashina_raqami": plate,
				"omborga_kirish_sanasi": add_days(today(), 1), "haydovchi_telefon": "+77011234567"}).db_insert()
		frappe.get_doc({"doctype": "KZ Truck Loading", "name": "_T KZL ISH", "order": self.order.name, "kz_truck": "_T KZ DONE", "sana": today(), "docstatus": 1}).db_insert()
		lists = {l["title"]: l for l in self.sections("om")["om"]["lists"]}
		china = lists["Omborga keladigan Xitoy furalari"]
		self.assertEqual(china["columns"], ["Fura", "Mijoz", "Kelish sanasi", "Tonna", "Telefon"])
		self.assertEqual(china["tel"], [4])
		cells = {r["cells"][0]: r["cells"] for r in china["rows"]}
		self.assertIn("_T IS3", cells)  # bugun-ertaga emas — hammasi
		self.assertEqual(cells["_T IS3"][4], "+8613800000001")
		self.assertEqual(cells["_T IS3"][1], "_T ISH Mijoz")
		kz = lists["Ortishga keladigan KZ furalar"]
		self.assertEqual(kz["columns"], ["KZ fura", "Yuk", "Kirish sanasi", "Haydovchi", "Telefon"])
		self.assertEqual(kz["tel"], [4])
		rows = {r["cells"][0]: r for r in kz["rows"]}
		self.assertEqual(set(rows) & {"_T KZ ISH", "_T KZ DONE"}, {"_T KZ ISH"})  # ortilgani — yo'q
		self.assertEqual(rows["_T KZ ISH"]["cells"][1], f"{self.order.name} · _T ISH Mijoz")
		self.assertEqual(rows["_T KZ ISH"]["cells"][2], str(add_days(today(), 1)))
		self.assertEqual(rows["_T KZ ISH"]["cells"][4], "+77011234567")
		self.assertEqual(rows["_T KZ ISH"]["route"], ["new_doc", "KZ Truck Loading", {"order": self.order.name, "kz_truck": "_T KZ ISH"}])

	def test_multi_order_loading_removes_kz_truck_from_expected(self):
		"""2026-12-12 (prod 511BYY02: KZL-2026-00041-1 — ikki Order, sarlavhada Order bo'sh): bir nechta Orderli ortish
		ham KZ furani "Ortishga keladigan" ro'yxatidan chiqaradi — Order qatorlar (Order Detail) orqali."""
		od = make_order_detail(self.order.name)
		frappe.get_doc({"doctype": "Truck Dispatch", "name": "_T TD ISH3", "order": self.order.name, "mashina_raqami": "_T KZ MULTI",
			"omborga_kirish_sanasi": today()}).db_insert()
		kzl = frappe.get_doc({"doctype": "KZ Truck Loading", "name": "_T KZL MULTI", "kz_truck": "_T KZ MULTI", "sana": today(), "docstatus": 1,
			"yuklar": [{"order": od.name, "part_name": "P0", "fakt_ortilgan": 1}]})
		kzl.db_insert()
		for d in kzl.yuklar:
			d.db_insert()
		self.assertNotIn("_T KZ MULTI", [r.plate for r in ish_stoli._kz_expected([])])

class TestIshStoliOmbor(TestIshStoli):
	"""Omborchi faqat o'ziga biriktirilgan omborni ko'radi (biriktirilmagan — hammasini)."""

	def test_each_role_sees_only_own_section(self):  # ota sinf testlari bu yerda takrorlanmaydi
		pass

	test_section_shape = test_china_logistics_sees_late_truck = test_warehouse_sees_arriving_today = test_each_role_sees_only_own_section
	test_outside_broker_sees_only_own_ld = test_system_manager_gets_admin_link = test_no_role_no_sections = test_each_role_sees_only_own_section
	test_multi_order_loading_removes_kz_truck_from_expected = test_each_role_sees_only_own_section
	test_accountant_sees_warehouse_costs = test_each_role_sees_only_own_section

	def plates(self):
		return [r["cells"][0] for lst in self.sections("om")["om"]["lists"] for r in lst["rows"]]

	def test_warehouse_user_sees_own_ombor_only(self):
		from logistika.erp_for_logistics.tests.utils import ensure_ombor

		mine, other = ensure_ombor("_T ISH Ombor A"), ensure_ombor("_T ISH Ombor B")
		frappe.db.set_value("Order Detail", self.od.name, "ombor", other)
		self.assertIn("_T IS2", self.plates())  # biriktirilmagan omborchi — hammasi
		doc = frappe.get_doc("Ombor", mine)
		doc.append("omborchilar", {"user": self.users["om"]})
		doc.save(ignore_permissions=True)
		self.assertNotIn("_T IS2", self.plates())  # boshqa ombor yuki ko'rinmaydi
		frappe.db.set_value("Order Detail", self.od.name, "ombor", mine)
		self.assertIn("_T IS2", self.plates())


class TestIshStoliLd(__import__("logistika.erp_for_logistics.tests.test_ld_qatorlar", fromlist=["x"]).JarayonBase):
	"""LD qadam egalari (peregruz, ED/CMR, CO) — zavod qatorlari bo'yicha navbat."""

	def section(self, user, key="ld"):
		frappe.set_user(user)
		try:
			return {s["key"]: s for s in ish_stoli.ish_stoli()["sections"]}.get(key)
		finally:
			frappe.set_user("Administrator")

	def cells(self, s):
		return [r["cells"] for lst in s["lists"] for r in lst["rows"]] if s else []

	def test_peregruz_owner_sees_rows_to_send_and_invoice(self):
		s = self.section(self.per)
		self.assertEqual(len([c for c in self.cells(s) if c[0] == self.ld]), 2)  # 2 zavod — peregruz kerak
		self.send(0)
		s = self.section(self.per)
		titles = {lst["title"]: [r["cells"] for r in lst["rows"] if r["cells"][0] == self.ld] for lst in s["lists"]}
		self.assertEqual(len(titles[_t("Peregruz — yuklash va jo'natish")]), 1)
		self.assertEqual(len(titles[_t("Mijoz invoice'i kutilmoqda")]), 1)

	def test_ed_cmr_owner_sees_rows_without_cmr(self):
		self.assertIsNone(self.section(self.edc))  # hali ishi yo'q — bo'lim chiqmaydi
		for i in (0, 1):
			self.send(i)
			self.invoice(i)
		rows = self.cells(self.section(self.edc))
		self.assertEqual(len([c for c in rows if c[0] == self.ld]), 4)  # 2 qator ED + 2 qator CMR (2026-12-09: ED qatorda)

	def test_unfinished_ld_transit_listed(self):  # 2026-12-06: LD'siz ham jo'naydi — yo'ldagisi ham ro'yxatda
		frappe.get_doc({"doctype": "KZ Transit", "order": self.order2.name, "kz_truck": frappe.db.get_value("Logistic Documentation", self.ld, "kz_truck"), "holati": "Yo'lda"}).db_insert()
		user = __import__("logistika.erp_for_logistics.tests.test_ld_jarayon", fromlist=["x"]).ensure_user("_t_ish_tl@example.com", "Tashqi logistika bo'limi")
		s = self.section(user, "tlb")
		self.assertIsNone(next((lst for lst in s["lists"] if lst["title"] == _t("Jo'nay olmayapti — LD yakunlanmagan")), None))
		pending = next(lst for lst in s["lists"] if lst["title"] == _t("LD yakunlanmagan KZ furalar"))
		self.assertTrue(any(self.ld in r["cells"] for r in pending["rows"]))

	def test_export_listed_by_package(self):
		user = __import__("logistika.erp_for_logistics.tests.test_ld_jarayon", fromlist=["x"]).ensure_user("_t_ish_ilb@example.com", "Ichki logistika bo'limi")
		s = self.section(user, "ilb")
		# 2026-12-08: paketlar harakat bo'yicha alohida ro'yxatlarda (qoralama — "Brokerga yuborish kerak").
		lst = next(lst for lst in s["lists"] if lst["key"] == "send")
		paket = frappe.db.get_value("Xitoy Eksport Paketi", {"order": self.order2.name})
		self.assertEqual([r["route"] for r in lst["rows"] if r["cells"][0] == paket], [["Form", "Xitoy Eksport Paketi", paket]])

	def test_manager_overview(self):
		s = self.section("Administrator", "admin")
		keys = {k["key"] for k in s["kpis"]}
		self.assertTrue({"late", "stock", "ld_open", "xeh_draft"} <= keys)
		steps = next(lst for lst in s["lists"] if lst["title"] == _t("Kimda nechta ish turibdi"))
		self.assertTrue(steps["rows"])


def _t(text):
	return frappe._(text)
