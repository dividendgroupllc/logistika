"""Fura darajasidagi holat (2026-12-06, spec 3): Reja → Yo'lda → Omborda → KZ'ga ortildi; Order Detail xulosasi."""

from unittest.mock import patch

import frappe
from frappe.utils import flt, today

from logistika.erp_for_logistics.ombor_ledger import pull_for_kz_loading
from logistika.erp_for_logistics.tests import test_tannarx as base
from logistika.erp_for_logistics.tests import test_zavodlar as tz
from logistika.erp_for_logistics.tests.test_ld_qatorlar import LdQatorBase


class TestFuraHolati(LdQatorBase):
	def _setup(self):
		patch("logistika.erp_for_logistics.bosqich_xabar._queue").start()
		self.addCleanup(patch.stopall)
		self.od = self._two()
		self._decl(self.od, 5, self.z1)
		self._decl(self.od, 7, self.z2)

	def holat(self):
		return frappe.db.get_value("Order Detail Fura", {"parent": self.od.name, "xitoy_mashina_nomeri": tz.PLATE}, "fura_holati")

	def summary(self, field):
		return frappe.db.get_value("Order Detail", self.od.name, field)

	def _dispatch(self):
		from logistika.erp_for_logistics.doctype.order_detail.order_detail import send_dispatched

		row = frappe.db.get_value("Order Detail Fura", {"parent": self.od.name, "xitoy_mashina_nomeri": tz.PLATE}, "name")
		with patch("logistika.erp_for_logistics.telegram_jobs.enqueue"):
			send_dispatched(self.od.name, row_name=row, dates={row: today()})

	def _load_kz(self, share=1.0):
		frappe.get_doc(
			{"doctype": "Truck Dispatch", "hujjat_sanasi": today(), "order": self.order2.name, "mashina_raqami": base.KZ_A, "tonna": 25, "kub": 90}
		).insert(ignore_permissions=True)
		loading = frappe.get_doc({"doctype": "KZ Truck Loading", "sana": today(), "kz_truck": base.KZ_A, "yuklar": pull_for_kz_loading(kz_truck=base.KZ_A)})
		for row in loading.yuklar:
			row.fakt_ortilgan = flt(row.ombor_fakt) * share
		loading.insert(ignore_permissions=True)
		loading.submit()
		return loading

	def test_status_flow(self):
		self._setup()
		self.assertEqual(self.holat(), "Reja")
		self.od.reload()
		self.od.save(ignore_permissions=True)
		self.assertEqual(self.summary("reja_soni"), 1)
		self._dispatch()
		self.assertEqual(self.summary("reja_soni"), 0)
		self.assertEqual(self.holat(), "Yo'lda")
		self.assertEqual(self.summary("yolda_soni"), 1)
		self._arrive()
		self.assertEqual(self.holat(), "Omborda")
		self.assertEqual(self.summary("holat_xulosa"), "0 reja · 0 yo'lda · 1 omborda · 0 KZ'ga ortilgan")
		loading = self._load_kz()
		self.assertEqual(self.holat(), "KZ'ga ortildi")
		self.assertEqual(self.summary("ortilgan_soni"), 1)
		loading.reload()
		loading.cancel()
		self.assertEqual(self.holat(), "Omborda")
		self.assertEqual(self.summary("omborda_soni"), 1)

	def test_partial_loading_stays_in_warehouse(self):
		self._setup()
		self._arrive()
		self._load_kz(share=0.5)
		self.assertEqual(self.holat(), "Omborda")

	def test_summary_totals(self):
		self._setup()
		self.od.reload()
		self.od.save(ignore_permissions=True)
		joy = frappe.db.sql(
			"""select sum(i.total_boxes) from `tabInternal Logistics Item` i join `tabIchki Deklaratsiya` d on d.name = i.parent
			where d.order_detail = %s""",
			self.od.name,
		)[0][0]
		self.assertTrue(joy)
		self.assertEqual(flt(self.summary("jami_joy")), flt(joy))
		self.assertEqual(self.summary("fura_soni"), 1)
		self.assertEqual(flt(self.summary("reja_tonna")), flt(sum(flt(r.taxminiy_tonna) for r in self.od.furalar)))
		self.assertEqual(self.summary("holat_xulosa"), "1 reja · 0 yo'lda · 0 omborda · 0 KZ'ga ortilgan")

	def test_patch_recomputes(self):
		from logistika.patches.v1_1 import fura_holati_hisoblash

		self._setup()
		self._arrive()
		frappe.db.sql("update `tabOrder Detail Fura` set fura_holati = null where parent = %s", self.od.name)
		frappe.db.set_value("Order Detail", self.od.name, "holat_xulosa", None)
		fura_holati_hisoblash.execute()
		self.assertEqual(self.holat(), "Omborda")
		self.assertEqual(self.summary("holat_xulosa"), "0 reja · 0 yo'lda · 1 omborda · 0 KZ'ga ortilgan")

	def test_pekin_list_change_refreshes_summary(self):  # review: Ichki Deklaratsiya → xulosa
		self._setup()
		total = lambda: flt(frappe.db.sql(  # noqa: E731
			"""select sum(i.total_boxes) from `tabInternal Logistics Item` i join `tabIchki Deklaratsiya` d on d.name = i.parent
			where d.order_detail = %s""",
			self.od.name,
		)[0][0])
		self.assertEqual(flt(self.summary("jami_joy")), total())
		decl = frappe.get_all("Ichki Deklaratsiya", filters={"order_detail": self.od.name}, pluck="name")[0]
		frappe.delete_doc("Ichki Deklaratsiya", decl, ignore_permissions=True)
		self.assertEqual(flt(self.summary("jami_joy")), total())


	def test_row_tonna(self):  # 3-bosqich: "Tonna" ustuni — fakt, bo'lmasa reja
		self._setup()
		row = lambda: frappe.db.get_value(  # noqa: E731
			"Order Detail Fura", {"parent": self.od.name, "xitoy_mashina_nomeri": tz.PLATE}, ["tonna", "taxminiy_tonna", "fakt_tonna"], as_dict=True
		)
		self.assertTrue(flt(row().fakt_tonna) > 0)
		self.assertEqual(flt(row().tonna), flt(row().fakt_tonna))
		for decl in frappe.get_all("Ichki Deklaratsiya", filters={"order_detail": self.od.name}, pluck="name"):
			frappe.delete_doc("Ichki Deklaratsiya", decl, ignore_permissions=True)
		self.assertEqual(flt(row().fakt_tonna), 0)
		self.assertEqual(flt(row().tonna), flt(row().taxminiy_tonna))
