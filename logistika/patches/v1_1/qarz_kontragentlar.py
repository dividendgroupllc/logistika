# 2026-12-04: xarajatlar kontragentga qarz bo'lib yoziladi (docs/superpowers/specs/2026-12-04-qarz-kontragentlar-design.md).
# 1) "Tannarx Harakati"ga kontragent maydoni qo'shildi (qator kaliti) — kontragentli manbalarning
#    (LD, tushirish, ortish) mavjud yozuvlariga hujjatdagi kontragent yoziladi; aks holda keyingi
#    saqlashda eski yozuvlar bekor qilinib, qaytadan yozilardi.
# 2) Fura sug'urtasi va konteyner — endi fura kelganda, KZ Transit xarajatlari — yetib borganda,
#    kontragentga qarz: mavjud yozuvlar shu tartibga qayta yoziladi (faqat farq).

import frappe

from logistika.erp_for_logistics import tannarx

SOURCES = ("Logistic Documentation", "Warehouse Intake", "KZ Truck Loading")


def execute():
	for doctype in SOURCES:
		frappe.db.sql(
			f"""update `tabTannarx Harakati` th
			inner join `tab{doctype}` src on src.name = th.manba_name
			inner join `tabAccount` a on a.name = th.kredit_hisob
			set th.kontragent = src.kontragent
			where th.manba_doctype = %s and ifnull(th.kontragent, '') = '' and ifnull(src.kontragent, '') != ''
				and a.account_type in ('Payable', 'Receivable')""",
			doctype,
		)
	tannarx.resync_order_details()
	tannarx.resync_kz_transits()
