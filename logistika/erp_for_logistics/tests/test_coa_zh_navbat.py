# Yangi hisoblar tarjimasi (2026-12-13, Frappe v16): kompaniya ochilganda yuzlab hisob yaratiladi —
# har biriga alohida fon vazifasi navbatni to'ldirib yuborardi (v16: 500 dan oshsa QueueOverloaded).
# Endi kompaniyaga bitta (takrorlanmaydigan) vazifa, u tarjimasi yo'q hisoblarni bitta so'rovda oladi.

import json
from unittest.mock import patch

import frappe
from logistika.testing import LogistikaTestCase as FrappeTestCase

from logistika.erp_for_logistics import coa_translation as coa


class TestCoaZhNavbat(FrappeTestCase):
	def test_new_accounts_queue_one_deduplicated_job_per_company(self):
		docs = [frappe._dict(name=f"A{i} - X", company="_T Co") for i in range(3)]
		with patch.object(frappe, "enqueue") as enqueue:
			for d in docs:
				coa.queue_translation_for_new_account(d)
		# Bitta tranzaksiyada bitta marta: v16 deduplicate after_commit bilan ishlamaydi (tekshiruv
		# commit'dan oldin — vazifa hali yo'q, keyin hammasi bir xil id bilan navbatga tushadi).
		self.assertEqual(enqueue.call_count, 1)
		self.assertEqual(enqueue.call_args.kwargs["job_id"], "coa_zh::_T Co")
		self.assertTrue(enqueue.call_args.kwargs["deduplicate"] and enqueue.call_args.kwargs["enqueue_after_commit"])
		self.assertEqual(enqueue.call_args.kwargs["company"], "_T Co")
		frappe.db.rollback()  # tranzaksiya tugadi — keyingisida yana navbatga qo'yiladi
		with patch.object(frappe, "enqueue") as enqueue:
			coa.queue_translation_for_new_account(docs[0])
		self.assertEqual(enqueue.call_count, 1)

	def test_missing_accounts_translated_in_one_request(self):
		company = frappe.get_all("Company", pluck="name", limit=1)[0]
		accounts = frappe.get_all("Account", filters={"company": company, "is_group": 0}, fields=["name", "account_name"], limit=2, order_by="creation asc")
		frappe.db.set_value("Account", accounts[0].name, "account_name_zh", None, update_modified=False)
		frappe.db.set_value("Account", accounts[1].name, "account_name_zh", "已有", update_modified=False)
		reply = json.dumps({"translations": {accounts[0].account_name: "新科目"}}, ensure_ascii=False)
		with patch.object(coa, "kimi_chat", return_value=reply) as chat, patch.object(frappe.db, "commit"):
			coa.translate_missing_accounts(company)
		self.assertEqual(chat.call_count, 1)
		self.assertIn(f"- {accounts[0].account_name}", chat.call_args.args[0][1]["content"].splitlines())
		self.assertEqual(frappe.db.get_value("Account", accounts[0].name, "account_name_zh"), "新科目")
		self.assertEqual(frappe.db.get_value("Account", accounts[1].name, "account_name_zh"), "已有")  # tegilmaydi

	def test_rename_hook_skips_newly_inserted_account(self):
		doc = frappe.get_doc({"doctype": "Account", "account_name": "_T Yangi", "company": "_T Co"})
		with patch.object(frappe, "enqueue") as enqueue:
			coa.queue_translation_for_renamed_account(doc)  # yangi hujjat: oldingi holati yo'q
		enqueue.assert_not_called()
