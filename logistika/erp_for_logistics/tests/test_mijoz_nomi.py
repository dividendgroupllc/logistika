"""Mijoz nomi o'zgarsa (2026-12-06): mijoz kartasi ID, Order / Order Detail / Ichki Deklaratsiya nomlari,
kontakt, sarlavhalar va raqam seriyalari yangi nomga o'tadi."""

from unittest.mock import patch

import frappe
from logistika.testing import LogistikaTestCase as FrappeTestCase

from logistika.erp_for_logistics import mijoz_nomi
from logistika.erp_for_logistics.doctype.order_detail.test_order_detail import make_declaration, make_order_detail, pekin_rows
from logistika.erp_for_logistics.tests.utils import ensure_customer, make_order, setup_logistika_settings

OLD, NEW = "_T MN Eski", "_T MN Yangi"


def contact_for(customer, name=None):
	return frappe.get_doc(
		{
			"doctype": "Contact",
			"first_name": name or customer,
			"links": [{"link_doctype": "Customer", "link_name": customer}],
			"is_primary_contact": 1,
		}
	).insert(ignore_permissions=True)


class TestMijozNomi(FrappeTestCase):
	def setUp(self):
		frappe.db.savepoint("mijoz_nomi")
		# rename_doc foydalanuvchi sozlamalarini Redis'da yangilaydi — lokal test muhitida Redis yo'q.
		patch("frappe.model.rename_doc.update_user_settings").start()
		patch("frappe.enqueue").start()  # qidiruv indeksi (rebuild_search) — fon navbati, Redis yo'q
		self.addCleanup(patch.stopall)
		setup_logistika_settings()
		ensure_customer(OLD)
		self.order = make_order(kliyent=OLD)
		self.od = make_order_detail(self.order.name, xitoy_mashina_nomeri="_TMN1")
		self.decl = make_declaration(self.od, pekin_rows((1000, 5)))

	def tearDown(self):
		frappe.db.rollback(save_point="mijoz_nomi")

	def test_rename_cascades_to_documents(self):
		self.assertEqual((self.order.name, self.od.name), (f"{OLD}-1", f"{OLD}-1-1"))
		mijoz_nomi.rename_customer(OLD, NEW)
		self.assertTrue(frappe.db.exists("Customer", NEW))
		self.assertFalse(frappe.db.exists("Customer", OLD))
		self.assertEqual(frappe.db.get_value("Order", f"{NEW}-1", "kliyent"), NEW)
		self.assertEqual(frappe.db.get_value("Order Detail", f"{NEW}-1-1", "order"), f"{NEW}-1")
		new_decl = self.decl.name.replace(f"ID-{OLD}-1-1-", f"ID-{NEW}-1-1-")
		self.assertEqual(frappe.db.get_value("Ichki Deklaratsiya", new_decl, "order_detail"), f"{NEW}-1-1")
		self.assertEqual(frappe.db.get_value("Order Detail Fura", {"parent": f"{NEW}-1-1"}, "xitoy_mashina_nomeri"), "_TMN1")
		self.assertIn(NEW, frappe.db.get_value("Order Detail", f"{NEW}-1-1", "title"))
		self.assertNotIn(OLD, frappe.db.get_value("Order Detail", f"{NEW}-1-1", "title"))

	def test_series_continue_after_rename(self):
		mijoz_nomi.rename_customer(OLD, NEW)
		self.assertEqual(make_order(kliyent=NEW).name, f"{NEW}-2")
		self.assertEqual(make_order_detail(f"{NEW}-1", xitoy_mashina_nomeri="_TMN2").name, f"{NEW}-1-2")

	def test_mismatched_order_takes_next_free_number(self):  # Bagdan-1 / Ulugbek Jihozvent holati
		ensure_customer(NEW)
		own = make_order(kliyent=NEW)  # NEW-1
		frappe.db.set_value("Order", self.order.name, "kliyent", NEW)  # eski qayta nomlash: ID qolgan
		frappe.db.set_value("Order Detail", self.od.name, "kliyent", NEW)
		mijoz_nomi.fix_customer_orders(NEW)
		self.assertEqual(own.name, f"{NEW}-1")
		self.assertTrue(frappe.db.exists("Order", f"{NEW}-2"))
		self.assertFalse(frappe.db.exists("Order", self.order.name))
		self.assertEqual(frappe.db.get_value("Order Detail", f"{NEW}-2-1", "order"), f"{NEW}-2")
		self.assertEqual(make_order(kliyent=NEW).name, f"{NEW}-3")

	def test_contact_follows_customer(self):
		contact = contact_for(OLD)
		mijoz_nomi.rename_customer(OLD, NEW)
		linked = frappe.get_all("Dynamic Link", filters={"parenttype": "Contact", "link_doctype": "Customer", "link_name": NEW}, pluck="parent")
		self.assertTrue(linked)  # ERPNext telefon bilan o'zi ham kontakt ochadi
		self.assertEqual({frappe.db.get_value("Contact", c, "first_name") for c in linked}, {NEW})
		self.assertNotIn(contact.name, linked)
		self.assertTrue(all(OLD not in c for c in linked))

	def test_customer_name_change_starts_rename(self):
		with patch("frappe.enqueue") as enqueue:
			customer = frappe.get_doc("Customer", OLD)
			customer.customer_name = NEW
			customer.save(ignore_permissions=True)
		kwargs = enqueue.call_args.kwargs
		self.assertEqual(enqueue.call_args.args[0], "logistika.erp_for_logistics.mijoz_nomi.rename_customer")
		self.assertEqual((kwargs["customer"], kwargs["new_name"]), (OLD, NEW))

	def test_contact_name_change_renames_customer(self):
		contact = contact_for(OLD)
		frappe.db.set_value("Customer", OLD, "customer_primary_contact", contact.name)
		with patch("frappe.enqueue") as enqueue:
			contact.reload()
			contact.first_name = NEW
			contact.save(ignore_permissions=True)
		self.assertEqual(frappe.db.get_value("Customer", OLD, "customer_name"), NEW)
		self.assertEqual(enqueue.call_args.kwargs["new_name"], NEW)

	def test_existing_name_rejected(self):
		ensure_customer(NEW)
		customer = frappe.get_doc("Customer", OLD)
		customer.customer_name = NEW
		with self.assertRaises(frappe.ValidationError):
			customer.save(ignore_permissions=True)

	def test_order_list_text_updated(self):
		mijoz_nomi._replace_order_in_text(self.order.name, f"{NEW}-1")  # bo'sh — xato bermaydi
		frappe.get_doc({"doctype": "KZ Truck Loading", "name": "_T MN KZL", "kz_truck": "_TMNKZ", "orderlar": f"{self.order.name}, {OLD}-10"}).db_insert()
		mijoz_nomi._replace_order_in_text(self.order.name, f"{NEW}-1")
		self.assertEqual(frappe.db.get_value("KZ Truck Loading", "_T MN KZL", "orderlar"), f"{NEW}-1, {OLD}-10")

	def test_patch_fixes_existing_mismatch(self):
		from logistika.patches.v1_1 import mijoz_nomlari_moslash

		frappe.db.set_value("Customer", OLD, "customer_name", NEW)  # nom o'zgargan, ID qolgan (Hojiakbar holati)
		mijoz_nomlari_moslash.execute()
		self.assertTrue(frappe.db.exists("Order", f"{NEW}-1"))
		self.assertEqual(frappe.db.get_value("Order", f"{NEW}-1", "kliyent"), NEW)

	def test_unrelated_contact_untouched(self):
		person = contact_for(OLD, name="_T Ali Menejer")
		mijoz_nomi.sync_contacts(OLD)
		self.assertEqual(frappe.db.get_value("Contact", person.name, "first_name"), "_T Ali Menejer")

	def test_patch_merged_customer_order_gets_next_number(self):  # Simon-1 → Akfalight-4 holati
		from logistika.patches.v1_1 import mijoz_nomlari_moslash

		ensure_customer(NEW)
		own_contact = contact_for(NEW)
		person = contact_for(NEW, name="_T Ali Menejer")
		old_contact = contact_for(OLD)
		frappe.db.delete("Dynamic Link", {"parent": old_contact.name, "parenttype": "Contact"})
		frappe.get_doc("Contact", old_contact.name).append("links", {"link_doctype": "Customer", "link_name": NEW}).db_insert()
		for _i in range(3):
			make_order(kliyent=NEW)  # NEW-1..3 (NEW-3 — bo'sh Order)
		frappe.db.set_value("Order", self.order.name, "kliyent", NEW)  # mijoz qo'shib yuborilgan, Order nomi eski
		frappe.db.set_value("Order Detail", self.od.name, "kliyent", NEW)
		mijoz_nomlari_moslash.execute()
		self.assertEqual(frappe.db.get_value("Order Detail", f"{NEW}-4-1", "order"), f"{NEW}-4")
		self.assertTrue(frappe.db.exists("Order", f"{NEW}-3"))
		self.assertTrue(frappe.db.exists("Ichki Deklaratsiya", self.decl.name.replace(f"ID-{OLD}-1-1-", f"ID-{NEW}-4-1-")))
		for c in (own_contact, person, old_contact):  # mijozning o'z kontakti bor — boshqalariga tegilmaydi
			self.assertTrue(frappe.db.exists("Contact", c.name))
		self.assertEqual(frappe.db.get_value("Contact", person.name, "first_name"), "_T Ali Menejer")

	def test_amended_order_not_renamed(self):  # prod: '"AURUM GLOBAL GROUP" FE LLC-1-1' — amend qilingan Order
		mijoz_nomi._rename("Order", self.order.name, f"{OLD}-1-1", force=True, ignore_permissions=True, show_alert=False)
		self.assertEqual(mijoz_nomi.fix_customer_orders(OLD), [])
		self.assertTrue(frappe.db.exists("Order", f"{OLD}-1-1"))

	def test_quoted_customer_name_gets_next_number(self):  # prod: deploy shu yerda yiqildi (seriya validatsiyasi)
		quoted = '"_T MN Q" LLC'
		ensure_customer(quoted)
		make_order(kliyent=quoted)  # quoted-1 band
		frappe.db.set_value("Order", self.order.name, "kliyent", quoted)
		frappe.db.set_value("Order Detail", self.od.name, "kliyent", quoted)
		self.assertEqual(mijoz_nomi.fix_customer_orders(quoted), [(self.order.name, f"{quoted}-2")])
		self.assertTrue(frappe.db.exists("Order Detail", f"{quoted}-2-1"))

	def test_merge_renames_orders_of_merged_customer(self):  # prod: "Khan/Speed way" → "ROUTESTAR ..." (merge)
		ensure_customer(NEW)
		make_order(kliyent=NEW)  # NEW-1
		person = contact_for(NEW, name="_T Ali Menejer")
		mijoz_nomi._rename("Customer", OLD, NEW, merge=True, force=True, ignore_permissions=True, show_alert=False)
		self.assertFalse(frappe.db.exists("Order", self.order.name))
		self.assertEqual(frappe.db.get_value("Order", f"{NEW}-2", "kliyent"), NEW)
		self.assertEqual(frappe.db.get_value("Order Detail", f"{NEW}-2-1", "order"), f"{NEW}-2")
		self.assertEqual(frappe.db.get_value("Contact", person.name, "first_name"), "_T Ali Menejer")
