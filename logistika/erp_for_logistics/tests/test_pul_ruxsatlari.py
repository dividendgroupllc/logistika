"""Pul ruxsatlari (2026-12-06, docs/superpowers/specs/2026-12-06-kz-transit-pul-ajratish-design.md):
"Ichki logistika bo'limi" va "Tashqi logistika bo'limi" hech qaysi hujjatda pulni ko'rmaydi; Order narxi —
faqat System Manager va Zakaz oluvchi; Order Detail xarajatlari — Xitoy Ichki Logistikasi va Buxgalter."""

from unittest.mock import patch

import frappe
from frappe.permissions import setup_custom_perms
from logistika.testing import LogistikaTestCase as FrappeTestCase

from logistika.erp_for_logistics import ish_stoli, ruxsatlar
from logistika.erp_for_logistics.doctype.order_detail.test_order_detail import make_order_detail
from logistika.erp_for_logistics.tests.test_ld_jarayon import ensure_user
from logistika.erp_for_logistics.tests.utils import make_order, setup_logistika_settings

ILB, TLB, XIL, ZO, BX = "Ichki logistika bo'limi", "Tashqi logistika bo'limi", "Xitoy Ichki Logistikasi", "Zakaz oluvchi", "Buxgalter yordamchisi"


def levels(doctype, user, ptype="read"):
	return frappe.get_meta(doctype).get_permlevel_access(ptype, user=user)


class TestPulRuxsatlari(FrappeTestCase):
	def setUp(self):
		frappe.db.savepoint("pul_rx")
		setup_logistika_settings()
		self.users = {role: ensure_user(f"_t_pul_{frappe.scrub(role)}@example.com", role) for role in (ILB, TLB, XIL, ZO, BX)}

	def tearDown(self):
		frappe.set_user("Administrator")
		frappe.db.rollback(save_point="pul_rx")

	def test_logistics_roles_see_no_money(self):
		for role in (ILB, TLB):
			user = self.users[role]
			for doctype in ("Order", "Order Detail", "Peregruz", "Logistic Documentation", "KZ Transit"):
				self.assertNotIn(1, levels(doctype, user), f"{role} {doctype}")
			self.assertNotIn(2, levels("Xitoy Eksport Hujjati", user) if role == ILB else [], role)
			self.assertFalse(frappe.has_permission("KZ Reys Xarajati", "read", user=user))
		meta = frappe.get_meta("Order Detail Fura")
		for field in ("xitoy_fura_summasi", "sugurta", "konteyner_summasi", "fura_pi", "tannarx_je"):
			self.assertEqual(meta.get_field(field).permlevel, 1, field)
		self.assertEqual(meta.get_field("sugurta_hujjat").permlevel, 0)

	def test_ichki_still_picks_payer_on_export_doc(self):
		meta = frappe.get_meta("Xitoy Eksport Hujjati")
		self.assertEqual([meta.get_field(f).permlevel for f in ("kim_tolaydi", "tolovchi", "rad_izohi")], [4, 4, 4])
		self.assertIn(4, levels("Xitoy Eksport Hujjati", self.users[ILB], "write"))
		self.assertIn(4, levels("Xitoy Eksport Hujjati", self.users[BX]))
		broker = ensure_user("_t_pul_broker@example.com", "Broker")
		self.assertNotIn(4, levels("Xitoy Eksport Hujjati", broker))
		self.assertEqual([meta.get_field(f).permlevel for f in ("summa", "chek", "valyuta", "tolov_hisobi", "sales_invoice", "payment_entry")], [2] * 6)

	def test_order_price_only_for_zakaz_oluvchi(self):
		self.assertIn(1, levels("Order", self.users[ZO], "write"))
		for role in (XIL, BX):
			self.assertNotIn(1, levels("Order", self.users[role]), role)

	def test_od_costs_for_xil_and_buxgalter(self):
		self.assertIn(1, levels("Order Detail", self.users[XIL], "write"))
		self.assertIn(1, levels("Order Detail", self.users[BX]))
		self.assertIn(1, levels("Peregruz", self.users[XIL], "write"))
		self.assertIn(1, levels("Logistic Documentation", self.users[BX], "write"))

	def test_custom_docperm_gets_order_price_rows(self):  # prod: Order'da Custom DocPerm bor, pl1 qatori yo'q
		setup_custom_perms("Order")
		frappe.db.delete("Custom DocPerm", {"parent": "Order", "permlevel": 1})
		before = frappe.db.count("Custom DocPerm", {"parent": "Order", "permlevel": 0})
		frappe.clear_cache(doctype="Order")
		self.assertNotIn(1, levels("Order", self.users[ZO]))
		ruxsatlar.apply()
		self.assertEqual(frappe.db.count("Custom DocPerm", {"parent": "Order", "permlevel": 0}), before)
		self.assertEqual(set(frappe.get_all("Custom DocPerm", filters={"parent": "Order", "permlevel": 1}, pluck="role")), {"System Manager", ZO})
		self.assertIn(1, levels("Order", self.users[ZO], "write"))
		self.assertNotIn(1, levels("Order", self.users[XIL]))

	def test_umumiy_info_hides_costs(self):
		from logistika.erp_for_logistics.doctype.order_detail.order_detail import umumiy_info

		od = make_order_detail(make_order(kliyent="_T PUL Mijoz").name, xitoy_mashina_nomeri="_T PUL1")
		self.assertTrue(umumiy_info(od.name)["costs"])
		frappe.set_user(self.users[ILB])
		info = umumiy_info(od.name)
		self.assertEqual((info["costs"], info["costs_total"]), ([], 0))

	def test_ish_stoli_money_columns_need_od_costs_access(self):
		with patch.object(ish_stoli, "_open_trucks", return_value=[]):
			frappe.set_user(self.users[XIL])
			self.assertIn("Fura summasi", ish_stoli._xil()["lists"][0]["columns"])
			frappe.set_user(self.users[ILB])
			columns = ish_stoli._xil()["lists"][0]["columns"]
		self.assertNotIn("Fura summasi", columns)
		self.assertNotIn("Sug'urta", columns)

	def test_ilb_payment_kpi_renamed(self):
		labels = [k["label"] for k in ish_stoli._ilb()["kpis"]]
		self.assertIn("To'lovchi tanlanmoqda", labels)  # 2026-12-08: navbat ichki logistikaning o'zida
		self.assertNotIn("To'lov kutilmoqda", labels)

	def test_pre_model_sync_patch_adds_order_price_rows(self):  # tekshiruv: migrate oralig'ida narx yo'qolmasin
		from logistika.patches.v1_1 import order_narx_ruxsat

		setup_custom_perms("Order")
		frappe.db.delete("Custom DocPerm", {"parent": "Order", "permlevel": 1})
		order_narx_ruxsat.execute()
		self.assertEqual(set(frappe.get_all("Custom DocPerm", filters={"parent": "Order", "permlevel": 1}, pluck="role")), {"System Manager", ZO})

	def test_open_trucks_hide_money_without_od_costs_access(self):
		from logistika.erp_for_logistics.doctype.order_detail import order_detail
		from logistika.erp_for_logistics.tests.utils import ensure_truck_type

		truck_type = ensure_truck_type()
		row = frappe._dict(truck_type=truck_type, reys=None, xitoy_fura_summasi=25000, sugurta=140, konteyner_summasi=0, order_detail=None)
		with patch.object(order_detail.furalar, "plates", return_value=["_T PULF"]), patch.object(
			order_detail.furalar, "rows_on_plate", return_value=[row]
		), patch.object(order_detail, "_plate_load", return_value=frappe._dict(tonna=0, kub=0)):
			self.assertEqual(order_detail.get_open_trucks()[0]["xitoy_fura_summasi"], 25000)
			frappe.set_user(self.users[ILB])
			truck = order_detail.get_open_trucks()[0]
		for key in ("xitoy_fura_summasi", "sugurta", "konteyner_summasi", "valyuta"):
			self.assertNotIn(key, truck)
