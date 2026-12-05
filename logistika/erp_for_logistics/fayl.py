# Copyright (c) 2026, sardorbek qamchibekov and contributors
# For license information, please see license.txt

import frappe


def attach_private(file_name, content, doctype, name, field=None):
	"""Private faylni hujjatga biriktiradi (File hujjati).

	frappe.utils.file_manager.save_file ishlatilmaydi: u bir xil tarkibli fayl bazada bo'lsa
	uning manzilini insert'dan OLDIN qo'yadi, yangi Frappe esa (validate_private_file_access)
	shu manzilga joriy foydalanuvchidan ruxsat so'raydi — Telegram webhook (Guest) yoki mijoz
	xodim yuklagan faylni qayta yuborsa PermissionError chiqardi (prod, 2026-12-04). File
	hujjati o'zi takroriy tarkibni insert ichida, tekshiruvdan keyin qayta ishlatadi."""
	return frappe.get_doc(
		{
			"doctype": "File",
			"file_name": file_name,
			"content": content,
			"attached_to_doctype": doctype,
			"attached_to_name": name,
			"attached_to_field": field,
			"is_private": 1,
		}
	).insert(ignore_permissions=True)
