"""LD qatorlari ortishdan oldin (2026-12-15, LD-2026-00049 / 393AC19): LD reja va ortishdan oldin ochilsa, qatorlar
Order'ning hamma pekin listlari bo'lib qolardi (19 ta, rejada 2 ta). Endi ortish bo'lmasa — tasdiqlangan ortish
rejasidagi pekin listlar; reja ham bo'lmasa — avvalgidek hammasi."""

import frappe

from logistika.erp_for_logistics import ld_zavodlar
from logistika.erp_for_logistics.tests import test_kz_reja as base


class TestLdRejaQator(base.TestKzReja):
	def names(self):
		return [d.name for d in ld_zavodlar.truck_declarations(self.order.name, base.KZ_A)]

	def decl(self, plate):
		return frappe.db.get_value("Ichki Deklaratsiya", {"xitoy_mashina_nomeri": plate}, "name")

	def test_before_loading_rows_follow_submitted_plan(self):
		self.multi()
		self.assertEqual(len(self.names()), 3)  # reja ham, ortish ham yo'q — hammasi (eski)
		self.dispatch(base.KZ_A, plates=(base.P1,))
		plan = self.plan(base.KZ_A, submit=False)
		self.assertEqual(len(self.names()), 3)  # qoralama reja hisobga kirmaydi
		plan.submit()
		self.assertEqual(self.names(), [self.decl(base.P1)])

	def test_cancelled_plan_ignored(self):
		self.multi()
		self.dispatch(base.KZ_A, plates=(base.P1,))
		plan = self.plan(base.KZ_A)
		plan.cancel()
		self.assertEqual(len(self.names()), 3)

	def test_form_hides_rows_not_loaded(self):
		js = open(frappe.get_app_path("logistika", "erp_for_logistics", "doctype", "logistic_documentation", "logistic_documentation.js")).read()
		self.assertIn("ld_chiqgan_ochiq", js)


for _name in dir(base.TestKzReja):
	if _name.startswith("test_") and _name not in TestLdRejaQator.__dict__:
		setattr(TestLdRejaQator, _name, None)
