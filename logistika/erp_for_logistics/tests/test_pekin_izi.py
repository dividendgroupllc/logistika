"""Pekin list izi (2026-12-02, mix zakaz): har yuk qatori o'z pekin listini (Ichki Deklaratsiya)
ombor qabuli → ombor harakati → ortish rejasi → KZ ortish bo'ylab olib yuradi; LD va Xitoy eksport
hujjati faqat haqiqatan ortilgan pekin listlar uchun."""

from unittest.mock import patch

import frappe
from logistika.testing import LogistikaTestCase as FrappeTestCase
from frappe.utils import today

from logistika.erp_for_logistics import kz_reja
from logistika.erp_for_logistics.doctype.logistic_documentation import logistic_documentation as ld_module
from logistika.erp_for_logistics.ombor_ledger import pull_for_kz_loading
from logistika.erp_for_logistics.tests import test_tannarx as base
from logistika.erp_for_logistics.tests import test_zavodlar as tz

LD = "Logistic Documentation"
XEH = "Xitoy Eksport Hujjati"
DECL = "ichki_deklaratsiya"


class TestPekinIzi(FrappeTestCase):
	setUp, tearDown = base.TestTannarx.setUp, base.TestTannarx.tearDown
	_arrive, _zavod, _two, _decl = tz.TestZavodlar._arrive, tz.TestZavodlar._zavod, tz.TestZavodlar._two, tz.TestZavodlar._decl

	def _setup(self, same_name=False):
		patch("logistika.erp_for_logistics.bosqich_xabar._queue").start()
		self.addCleanup(patch.stopall)
		od = self._two()
		self.d1, self.d2 = self._decl(od, 5, self.z1), self._decl(od, 7, self.z2)
		if same_name:  # ikki zavodda bir xil nomli detal
			for d in (self.d1, self.d2):
				frappe.db.set_value("Internal Logistics Item", d.pekin_list[0].name, "part_name", "Davodchik")
		self._arrive()
		frappe.get_doc(
			{"doctype": "Truck Dispatch", "hujjat_sanasi": today(), "order": self.order2.name, "mashina_raqami": base.KZ_A, "tonna": 25, "kub": 90}
		).insert(ignore_permissions=True)
		return od

	def _loading(self, rows):
		doc = frappe.get_doc({"doctype": "KZ Truck Loading", "sana": today(), "kz_truck": base.KZ_A, "yuklar": rows})
		return doc.insert(ignore_permissions=True)

	def test_trace_flows_intake_to_loading(self):
		self._setup()
		wi = frappe.get_all("Warehouse Intake Item", filters={"order": ["is", "set"]}, fields=["part_name", DECL])
		self.assertEqual({(r.part_name, r[DECL]) for r in wi if r[DECL] in (self.d1.name, self.d2.name)}, {(f"P-{self.z1}", self.d1.name), (f"P-{self.z2}", self.d2.name)})
		ledger = frappe.get_all("Ombor Harakati", filters={DECL: ["in", [self.d1.name, self.d2.name]]}, pluck=DECL)
		self.assertEqual(sorted(ledger), sorted([self.d1.name, self.d2.name]))
		rows = pull_for_kz_loading(kz_truck=base.KZ_A)
		self.assertEqual({r[DECL] for r in rows}, {self.d1.name, self.d2.name})
		# Reja: faqat 1-zavod pekin listi ortiladi
		plan_rows = [r for r in kz_reja.plan_rows(kz_truck=base.KZ_A) if r[DECL] == self.d1.name]
		self.assertEqual(len(plan_rows), 1)
		plan = frappe.get_doc({"doctype": "KZ Ortish Rejasi", "sana": today(), "kz_truck": base.KZ_A, "yuklar": plan_rows}).insert(ignore_permissions=True)
		plan.submit()
		self.assertEqual([r[DECL] for r in pull_for_kz_loading(kz_truck=base.KZ_A)], [self.d1.name])

	def test_unloaded_factory_not_in_ld_or_xeh(self):
		self._setup()
		rows = pull_for_kz_loading(kz_truck=base.KZ_A)
		for row in rows:
			row["fakt_ortilgan"] = row["ombor_fakt"] if row[DECL] == self.d1.name else 0
		loading = self._loading(rows)
		loading.submit()
		self.assertEqual(frappe.get_all(XEH, filters={"order": self.order2.name}, pluck="ichki_deklaratsiya"), [self.d1.name])
		ld = frappe.get_doc(LD, {"order": self.order2.name, "kz_truck": base.KZ_A})
		self.assertEqual([r.zavod for r in ld.co_zavodlar], [self.z1])
		self.assertEqual([g["zavod"] for g in ld_module.form_info(ld.name)["zavodlar"]], [self.z1])

	def test_overissue_per_pekin_list(self):
		self._setup(same_name=True)
		rows = pull_for_kz_loading(kz_truck=base.KZ_A)
		self.assertEqual(len(rows), 2)  # bir xil nom — lekin ikki pekin list, ikki qator
		for row in rows:
			row["fakt_ortilgan"] = 0
		rows[0]["fakt_ortilgan"] = rows[0]["ombor_fakt"] + 50  # o'z pekin listidan ko'p (jami yetadi)
		with self.assertRaises(frappe.ValidationError):
			self._loading(rows)

	def test_patch_backfills_unambiguous(self):
		from logistika.patches.v1_1 import pekin_izi

		self._setup()
		frappe.db.sql("update `tabWarehouse Intake Item` set ichki_deklaratsiya = null where ichki_deklaratsiya in %s", ((self.d1.name, self.d2.name),))
		frappe.db.sql("update `tabOmbor Harakati` set ichki_deklaratsiya = null where ichki_deklaratsiya in %s", ((self.d1.name, self.d2.name),))
		pekin_izi.execute()
		got = frappe.get_all("Ombor Harakati", filters={"fura": tz.PLATE}, fields=["part_name", DECL])
		self.assertEqual({(r.part_name, r[DECL]) for r in got}, {(f"P-{self.z1}", self.d1.name), (f"P-{self.z2}", self.d2.name)})
		self.assertEqual(len(frappe.get_all("Warehouse Intake Item", filters={DECL: ["in", [self.d1.name, self.d2.name]]})), 2)

	def test_patch_leaves_ambiguous_rows(self):
		from logistika.patches.v1_1 import pekin_izi

		self._setup(same_name=True)
		frappe.db.sql("update `tabOmbor Harakati` set ichki_deklaratsiya = null where fura = %s", tz.PLATE)
		pekin_izi.execute()
		self.assertEqual(set(frappe.get_all("Ombor Harakati", filters={"fura": tz.PLATE}, pluck=DECL)), {None})
