"""Logistic Documentation — bitta mijoz, bitta KZ fura, bir nechta zavod (2026-12-02): pekin list
zavod bo'yicha guruhlab (faqat shu KZ furaga ortilgani), har zavodning Xitoy eksport hujjati
holati va har zavodga alohida CO ("CO tayyor" — hammasi yuklanganda)."""

from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import today

from logistika.erp_for_logistics.doctype.logistic_documentation import logistic_documentation as ld_module
from logistika.erp_for_logistics.doctype.order_detail.test_order_detail import make_order_detail
from logistika.erp_for_logistics.ombor_ledger import pull_for_kz_loading
from logistika.erp_for_logistics.tests import test_tannarx as base
from logistika.erp_for_logistics.tests import test_zavodlar as tz

LD = "Logistic Documentation"
XEH = "Xitoy Eksport Hujjati"


class TestLdZavodlar(FrappeTestCase):
	setUp, tearDown = base.TestTannarx.setUp, base.TestTannarx.tearDown
	_row, _arrive, _zavod, _two, _decl = (tz.TestZavodlar._row, tz.TestZavodlar._arrive, tz.TestZavodlar._zavod, tz.TestZavodlar._two, tz.TestZavodlar._decl)

	def _load(self):
		patch("logistika.erp_for_logistics.bosqich_xabar._queue").start()
		self.addCleanup(patch.stopall)
		od = self._two()
		self.d1, self.d2 = self._decl(od, 5, self.z1), self._decl(od, 7, self.z2)
		# Shu Order'ning boshqa Xitoy furasidagi pekin listi — bu KZ furaga ortilmagan.
		other = make_order_detail(self.order2.name, xitoy_mashina_nomeri="_T ZV9", zavodlar=[{"zavod": self.z1}])
		frappe.get_doc(
			{"doctype": "Ichki Deklaratsiya", "order_detail": other.name, "xitoy_mashina_nomeri": "_T ZV9", "xitoy_postavshik": self.z1, "pekin_list": base.pekin(3)}
		).insert(ignore_permissions=True)
		self._arrive()
		frappe.get_doc(
			{"doctype": "Truck Dispatch", "hujjat_sanasi": today(), "order": self.order2.name, "mashina_raqami": base.KZ_A, "tonna": 25, "kub": 90}
		).insert(ignore_permissions=True)
		loading = frappe.get_doc({"doctype": "KZ Truck Loading", "sana": today(), "kz_truck": base.KZ_A, "yuklar": pull_for_kz_loading(kz_truck=base.KZ_A)})
		for row in loading.yuklar:
			row.fakt_ortilgan = row.ombor_fakt
		loading.insert(ignore_permissions=True)
		loading.submit()
		return frappe.get_doc(LD, {"order": self.order2.name, "kz_truck": base.KZ_A})

	@staticmethod
	def _legacy(ld):
		"""2026-12-03: avtomatik LD qatorli — bu testlar eski (CO zavodga bitta) rejim uchun."""
		frappe.db.set_value(LD, ld.name, "qatorli", 0)
		frappe.db.sql("delete from `tabLD CO Zavod` where parent = %s", ld.name)
		doc = frappe.get_doc(LD, ld.name)
		doc.flags.status_transition = True
		doc.save(ignore_permissions=True)
		return frappe.get_doc(LD, ld.name)

	def test_pekin_grouped_by_factory_for_this_truck(self):
		ld = self._load()
		groups = ld_module.form_info(ld.name)["zavodlar"]
		self.assertEqual([g["zavod"] for g in groups], [self.z1, self.z2])
		self.assertEqual([(g["jami_tonna"], g["jami_kub"], len(g["rows"])) for g in groups], [(5, 15, 1), (7, 21, 1)])
		xeh = {d.ichki_deklaratsiya: d.name for d in frappe.get_all(XEH, filters={"order": self.order2.name}, fields=["name", "ichki_deklaratsiya"])}
		self.assertEqual([x["name"] for x in groups[0]["xeh"]], [xeh[self.d1.name]])
		self.assertEqual(groups[1]["xeh"][0]["status"], frappe.db.get_value(XEH, xeh[self.d2.name], "status"))
		# Har zavod ichida — har pekin list alohida (o'z qatorlari va eksport hujjati bilan).
		self.assertEqual([(p["name"], p["jami_tonna"], len(p["rows"]), [x["name"] for x in p["xeh"]]) for p in groups[0]["pekin_listlar"]], [(self.d1.name, 5, 1, [xeh[self.d1.name]])])

	def test_factory_with_two_lists_has_one_co_and_two_export_docs(self):
		patch("logistika.erp_for_logistics.bosqich_xabar._queue").start()
		self.addCleanup(patch.stopall)
		od = self._two()
		d1 = self._decl(od, 5, self.z1)
		d1b = frappe.get_doc(
			{"doctype": "Ichki Deklaratsiya", "order_detail": od.name, "xitoy_mashina_nomeri": tz.PLATE, "xitoy_postavshik": self.z1, "pekin_raqami": "INV-2", "pekin_list": base.pekin(2)}
		)
		d1b.pekin_list[0].part_name = "P-ikkinchi"
		d1b.insert(ignore_permissions=True)
		self._arrive()
		frappe.get_doc(
			{"doctype": "Truck Dispatch", "hujjat_sanasi": today(), "order": self.order2.name, "mashina_raqami": base.KZ_A, "tonna": 25, "kub": 90}
		).insert(ignore_permissions=True)
		loading = frappe.get_doc({"doctype": "KZ Truck Loading", "sana": today(), "kz_truck": base.KZ_A, "yuklar": pull_for_kz_loading(kz_truck=base.KZ_A)})
		for row in loading.yuklar:
			row.fakt_ortilgan = row.ombor_fakt
		loading.insert(ignore_permissions=True)
		loading.submit()
		ld = frappe.get_doc(LD, {"order": self.order2.name, "kz_truck": base.KZ_A})
		self.assertEqual([r.zavod for r in ld.co_zavodlar], [self.z1, self.z1])  # qatorli: har pekin list
		ld = self._legacy(ld)
		self.assertEqual([r.zavod for r in ld.co_zavodlar], [self.z1])  # eski LD: CO — zavodga bitta
		group = ld_module.form_info(ld.name)["zavodlar"][0]
		self.assertEqual([(p["name"], p["pekin_raqami"]) for p in group["pekin_listlar"]], [(d1.name, None), (d1b.name, "INV-2")])
		self.assertAlmostEqual(group["jami_tonna"], 7)
		self.assertTrue(all(len(p["xeh"]) == 1 for p in group["pekin_listlar"]))  # eksport hujjati — har pekin listga
		self.assertEqual(frappe.db.get_value(XEH, group["pekin_listlar"][1]["xeh"][0]["name"], "pekin_raqami"), "INV-2")

	def test_co_per_factory_before_ready(self):
		ld = self._legacy(self._load())
		self.assertEqual([r.zavod for r in ld.co_zavodlar], [self.z1, self.z2])
		frappe.db.set_value(LD, ld.name, "status", ld_module.TAYYORLASH)
		with self.assertRaises(frappe.ValidationError):
			ld_module.mark_co_ready(ld.name)
		ld.reload()
		ld.co_zavodlar[0].co = "/private/files/co-1.pdf"
		ld.save(ignore_permissions=True)
		with self.assertRaises(frappe.ValidationError):
			ld_module.mark_co_ready(ld.name)  # 2-zavod CO'si yo'q
		ld.reload()
		ld.co_zavodlar[1].co = "/private/files/co-2.pdf"
		ld.save(ignore_permissions=True)
		ld_module.mark_co_ready(ld.name)
		self.assertEqual(frappe.db.get_value(LD, ld.name, "co_tayyor"), 1)

	def test_co_rows_locked_outside_co_step(self):
		ld = self._legacy(self._load())  # Qoralama — CO hali yuklanmaydi
		ld.co_zavodlar[0].co = "/private/files/co-1.pdf"
		with self.assertRaises(frappe.ValidationError):
			ld.save(ignore_permissions=True)
		ld.reload()
		ld.append("co_zavodlar", {"zavod": self._zavod("_T Begona CO")})
		with self.assertRaises(frappe.ValidationError):
			ld.save(ignore_permissions=True)  # zavodlar ro'yxati qo'lda o'zgarmaydi
