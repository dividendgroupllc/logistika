# Copyright (c) 2026, sardorbek qamchibekov and contributors
# For license information, please see license.txt

# Tannarx — har bir Order Detail (mijozning bir furadagi yuki) bo'yicha xarajatlar xizmat
# sotilgunicha AKTIVDA ("yo'ldagi buyurtmalar" hisoblari) yig'iladi; yuk mijozga yetib
# borgach KZ Transit'da "Yaratish → Sotuv" bosilib summa kiritilganda (2026-12-04) mijozga
# Sales Invoice (submit) yaratiladi va yetkazilgan ulush shu paytda turlari bo'yicha
# xarajatga (COGS) o'tadi.
#
# Har bir buxgalteriya yozuvi "Tannarx Harakati" jurnaliga ham yoziladi:
#   Kirim   — xarajat aktivga yozildi
#   Chiqim  — yetkazishda aktivdan xarajatga o'tdi (tonna bilan)
#   Xarajat — Order Detail to'liq yetkazilgandan keyin kelgan xarajat (to'g'ridan xarajatga)
# Qoldiqlar shu jurnaldan hisoblanadi. JE qatorlari "Order Detail" accounting dimension
# bilan belgilanadi (GL/P&L filtri uchun).
#
# Manba hujjatlar (Order Detail, Warehouse Intake, Peregruz, KZ Truck Loading, KZ Transit)
# o'z xarajat qatorlarini tuzib sync_source_costs()ni chaqiradi: qatorlar o'zgarmagan
# bo'lsa hech narsa qilinmaydi, o'zgargan bo'lsa eski JE cancel qilinib, yangisi yoziladi.

import frappe
from frappe import _
from erpnext.accounts.party import get_party_account_currency
from frappe.utils import flt, today

from logistika.erp_for_logistics import furalar, umumiy_fura
from logistika.erp_for_logistics import xarajat_guruhlari as xg
from logistika.erp_for_logistics.doctype.kassa.kassa import get_account_currency_amount, get_exchange_rate
from logistika.erp_for_logistics.doctype.logistika_settings.logistika_settings import get_required_setting
from logistika.erp_for_logistics.ombor_ledger import _prorate_kub_tonna
from logistika.erp_for_logistics.pipeline_status import resolve_order_details_for_kz_truck

LEDGER = "Tannarx Harakati"
EPSILON = 1e-6


# ---------------------------------------------------------------- umumiy ---------------


def get_company():
	"""Kompaniya: eski "Xarajatlar to'lanadigan hisob"ning kompaniyasi (2026-12-08 dan bu maydon yashirin,
	bo'sh bo'lishi mumkin) — bo'lmasa Global Defaults'dagi standart kompaniya."""
	payment = frappe.db.get_single_value("Logistika Settings", "sugurta_tolov_hisobi")
	company = (payment and frappe.db.get_value("Account", payment, "company")) or frappe.db.get_single_value("Global Defaults", "default_company")
	if not company:
		frappe.throw(_("Kompaniya aniqlanmadi: Global Defaults'da standart kompaniyani tanlang"))
	return company


def company_currency():
	return frappe.get_cached_value("Company", get_company(), "default_currency")


def to_company_amount(amount, currency, posting_date):
	target = company_currency()
	if not currency or currency == target:
		return flt(amount, 2)
	rate = get_exchange_rate(currency, target, posting_date)
	if not rate or flt(rate) <= 0:
		frappe.throw(_("Не найден курс {0} к валюте компании {1}").format(currency, target))
	return flt(flt(amount) * flt(rate), 2)


def allocation_weights(measures_by_od):
	"""{od: (tonna, kub)} -> {od: og'irlik}. Xarajat Order'dagi "Xizmat o'lchovi" bo'yicha
	bo'linadi: hamma Order Detail'lar Order'i "Kub" bo'lsa kub ulushi, aks holda tonna
	(bitta yig'indida tonna va kubni aralashtirib bo'lmaydi)."""
	if not measures_by_od:
		return {}
	orders = frappe.get_all("Order Detail", filters={"name": ["in", list(measures_by_od)]}, pluck="order")
	units = set(frappe.get_all("Order", filters={"name": ["in", orders]}, pluck="xizmat_olchovi")) if orders else set()
	index = 1 if units == {"Kub"} else 0
	if index == 1 and not any(flt(m[1]) > 0 for m in measures_by_od.values()):
		index = 0  # pekin list'da hajm yo'q — xarajat yo'qolmasin, tonna bo'yicha
	return {od: flt(m[index]) for od, m in measures_by_od.items()}


def allocate_by_tonnage(total, tonnage_by_key):
	"""Summani kalitlar o'rtasida og'irlik (tonna yoki kub) ulushiga bo'ladi; yaxlitlash
	qoldig'i oxirgisiga."""
	weights = {k: flt(v) for k, v in tonnage_by_key.items() if flt(v) > 0}
	if not weights or not flt(total):
		return {}
	whole = sum(weights.values())
	keys = list(weights)
	result = {k: flt(flt(total) * weights[k] / whole, 2) for k in keys}
	result[keys[-1]] = flt(flt(total) - sum(result[k] for k in keys[:-1]), 2)
	return result


def _je_row(account, amount, side, posting_date, order_detail):
	currency = frappe.get_cached_value("Account", account, "account_currency") or company_currency()
	in_account_currency, rate = get_account_currency_amount(amount, currency, company_currency(), posting_date)
	row = {
		"account": account,
		"account_currency": currency,
		"exchange_rate": rate,
		side: amount,
		f"{side}_in_account_currency": in_account_currency,
	}
	if order_detail:
		row["order_detail"] = order_detail
	if frappe.get_cached_value("Account", account, "report_type") == "Profit and Loss":
		row["cost_center"] = frappe.get_cached_value("Company", get_company(), "cost_center")
	return row


def _make_je(rows, posting_date, remark):
	je = frappe.new_doc("Journal Entry")
	je.voucher_type = "Journal Entry"
	je.company = get_company()
	je.posting_date = posting_date
	je.multi_currency = int(any(r["account_currency"] != company_currency() for r in rows))
	je.user_remark = remark
	for row in rows:
		je.append("accounts", row)
	je.flags.ignore_permissions = True
	je.insert()
	je.submit()
	return je.name


def _cancel_voucher(voucher_type, voucher_no):
	if voucher_no and frappe.db.get_value(voucher_type, voucher_no, "docstatus") == 1:
		doc = frappe.get_doc(voucher_type, voucher_no)
		doc.flags.ignore_permissions = True
		doc.cancel()


# ---------------------------------------------------------------- tonna ----------------


def received_tonnage(order_detail):
	"""Omborga (yoki Peregruz orqali KZ furaga) haqiqatda qabul qilingan tonna."""
	via_wi = frappe.db.sql(
		"""select coalesce(sum(tonna), 0) from `tabOmbor Harakati`
		where `order` = %s and harakat_turi = 'Kirim' and reference_doctype = 'Warehouse Intake'""",
		order_detail,
	)[0][0]
	return flt(via_wi) + peregruz_tonnage(order_detail)


def peregruz_tonnage(order_detail, kz_truck=None):
	conditions = "pi.`order` = %(od)s and p.docstatus = 1"
	if kz_truck:
		conditions += " and p.kz_truck = %(kz)s"
	rows = frappe.db.sql(
		f"""select pi.fakt_transload, pi.quantity, pi.volume_cbm, pi.net_weight
		from `tabPeregruz Item` pi inner join `tabPeregruz` p on p.name = pi.parent
		where {conditions}""",
		{"od": order_detail, "kz": kz_truck},
		as_dict=True,
	)
	return sum(_prorate_kub_tonna(r.fakt_transload, r.quantity, r.volume_cbm, r.net_weight)[1] for r in rows)


def kz_truck_measures(order_detail, kz_truck):
	"""Shu KZ furaga shu Order Detail'dan ortilgan (tonna, kub). Order Detail bitta Order'niki — sarlavha
	Order'iga qaralmaydi (bir nechta Orderli ortishda u bo'sh, 2026-12-12)."""
	row = frappe.db.sql(
		"""select coalesce(sum(oh.tonna), 0), coalesce(sum(oh.kub), 0)
		from `tabOmbor Harakati` oh
		inner join `tabKZ Truck Loading` kzl on kzl.name = oh.reference_name
		where oh.reference_doctype = 'KZ Truck Loading' and oh.harakat_turi = 'Chiqim'
			and oh.`order` = %(od)s and kzl.kz_truck = %(kz)s and kzl.docstatus = 1""",
		{"od": order_detail, "kz": kz_truck},
	)[0]
	tonna, kub = flt(row[0]), flt(row[1])
	prg = frappe.db.sql(
		"""select pi.fakt_transload, pi.quantity, pi.volume_cbm, pi.net_weight
		from `tabPeregruz Item` pi inner join `tabPeregruz` p on p.name = pi.parent
		where pi.`order` = %(od)s and p.kz_truck = %(kz)s and p.docstatus = 1""",
		{"od": order_detail, "kz": kz_truck},
		as_dict=True,
	)
	for r in prg:
		k, t = _prorate_kub_tonna(r.fakt_transload, r.quantity, r.volume_cbm, r.net_weight)
		tonna += t
		kub += k
	return tonna, kub


def delivered_tonnage(order_detail, exclude_kz_transit=None):
	"""Avvalgi yetkazishlarda yetkazilgan tonna (har bir yetkazish bir marta hisoblanadi)."""
	conditions = "order_detail = %(od)s and turi = 'Chiqim' and manba_doctype = 'KZ Transit'"
	if exclude_kz_transit:
		conditions += " and manba_name != %(ex)s"
	rows = frappe.db.sql(
		f"select manba_name, max(tonna) from `tab{LEDGER}` where {conditions} group by manba_name",
		{"od": order_detail, "ex": exclude_kz_transit},
	)
	return sum(flt(r[1]) for r in rows)


def expected_tonnage(order_detail):
	"""Order Detail'ning kutilayotgan jami tonnasi: kelgan furalar — haqiqatda qabul
	qilingani, hali yo'ldagi furalar — pekin (bo'lmasa taxminiy) tonnasi."""
	on_road = frappe.get_all(
		furalar.CHILD,
		filters={"parent": order_detail, "parenttype": "Order Detail", "fakt_kelish_sanasi": ["is", "not set"]},
		fields=["fakt_tonna", "taxminiy_tonna", "fakt_kub", "taxminiy_kub"],
	)
	return received_tonnage(order_detail) + sum(furalar.row_load(r)[0] for r in on_road)


def is_fully_delivered(order_detail):
	expected = expected_tonnage(order_detail)
	return expected > EPSILON and delivered_tonnage(order_detail) >= expected - EPSILON


# ---------------------------------------------------------------- xarajat yozish -------


def _source_rows(doctype, name, voucher_type="Journal Entry"):
	return frappe.get_all(
		LEDGER,
		filters={"manba_doctype": doctype, "manba_name": name, "voucher_type": voucher_type, "turi": ["in", ["Kirim", "Xarajat"]]},
		fields=["name", "order_detail", "kategoriya", "wip_hisob", "xarajat_hisob", "summa", "summa_valyutada", "valyuta", "kz_fura", "kredit_hisob", "kontragent", "voucher_no", "turi"],
	)


def _line_key(row):
	return (
		row["order_detail"],
		row["kategoriya"],
		row["wip_hisob"] or "",
		row["xarajat_hisob"],
		row["valyuta"],
		row["kz_fura"] or "",
		row["kredit_hisob"],
		row.get("kontragent") or "",
	)


def _wip_balance_for(key):
	order_detail, kategoriya, wip, expense, _currency, kz_fura, _credit, _kontragent = key
	return flt(
		frappe.db.sql(
			f"""select coalesce(sum(case when turi = 'Kirim' then summa when turi = 'Chiqim' then -summa else 0 end), 0)
			from `tab{LEDGER}` where order_detail = %s and kategoriya = %s and wip_hisob = %s
				and xarajat_hisob = %s and coalesce(kz_fura, '') = %s""",
			(order_detail, kategoriya, wip, expense, kz_fura),
		)[0][0],
		2,
	)


def cancel_source_costs(doctype, name, source_deleted=False, party=None):
	"""Manba bekor qilindi/o'chirildi — yozilgan xarajatlar teskari yozuv bilan nolga
	tushiriladi (tarix saqlanadi). source_deleted — manba (masalan jadvaldan olib
	tashlangan fura qatori) bazada yo'q, teskari yozuvning "Manba" havolasi tekshirilmaydi."""
	rows = _source_rows(doctype, name)
	if not rows:
		return None
	doc = frappe._dict(doctype=doctype, name=name)
	return _post_deltas(doc, {}, {_line_key(r): r for r in rows}, rows, today(), ignore_links=source_deleted, party=party)


def sync_source_costs(doc, lines, currency, credit_account=None, posting_date=None, party=None):
	"""lines: [{order_detail, kategoriya, wip_account, expense_account, amount, kz_fura?}],
	amount — `currency`da. Har bir xarajat turi bo'yicha allaqachon yozilgan summa bilan
	solishtiradi va faqat FARQni yozadi (o'zgarmagan bo'lsa hech narsa qilinmaydi). Shunday
	qilib yetkazilgan (COGS'ga o'tgan) qism hech qachon qaytadan buzilmaydi. Oxirgi JE
	nomini (yoki mavjudini) qaytaradi."""
	posting_date = posting_date or today()
	# Zaxira kredit — kontragentsiz qator uchun (2026-12-08: maydon yashirin, bo'sh bo'lishi mumkin).
	credit_account = credit_account or frappe.db.get_single_value("Logistika Settings", "sugurta_tolov_hisobi")
	wanted = {}
	for line in lines:
		if flt(line["amount"]) <= EPSILON:
			continue
		if not line.get("expense_account"):
			frappe.throw(_('"{0}" xarajati uchun xarajat hisobi (Harajat turi) tanlanmagan').format(line["kategoriya"]))
		credit, supplier = _line_credit(line, credit_account, party)
		if not credit:
			frappe.throw(_('"{0}" xarajati kimga qarz ekanligi noma\'lum: kontragent tanlanmagan (Logistika Settings → Kontragentlar yoki hujjatning o\'zida)').format(line["kategoriya"]))
		row = {
			"order_detail": line["order_detail"],
			"kategoriya": line["kategoriya"],
			"wip_hisob": line["wip_account"],
			"xarajat_hisob": line["expense_account"],
			# Qatorda o'z valyutasi/kredit hisobi bo'lishi mumkin.
			"valyuta": line.get("currency") or currency,
			"kz_fura": line.get("kz_fura"),
			"kredit_hisob": credit,
			"kontragent": supplier,
		}
		key = _line_key(row)
		wanted.setdefault(key, {**row, "summa_valyutada": 0})
		wanted[key]["summa_valyutada"] = flt(wanted[key]["summa_valyutada"] + flt(line["amount"]), 2)

	existing = _source_rows(doc.doctype, doc.name)
	je = _post_deltas(doc, wanted, {_line_key(r): r for r in existing}, existing, posting_date, party=party)
	return je or (existing[-1].voucher_no if existing else None)


def _line_credit(line, credit_account, party=None):
	"""Qator krediti: qatorda kontragent (line["supplier"]) bo'lsa — uning kreditor hisobi (qarz,
	2026-12-04); aks holda hujjat krediti (LD — hujjat kontragenti). (hisob, kontragent)."""
	supplier = line.get("supplier")
	if supplier:
		return supplier_account(supplier), supplier
	credit = line.get("credit_account") or credit_account
	if party and party[0] == "Supplier" and _is_party_account(credit):
		return credit, party[1]
	return credit, None


def _is_party_account(account):
	return frappe.get_cached_value("Account", account, "account_type") in ("Payable", "Receivable")


def _post_deltas(doc, wanted, existing_keys, existing_rows, posting_date, ignore_links=False, party=None):
	"""party: (party_type, party) — kredit hisobi kreditor/debitor bo'lsa JE qatoriga yoziladi
	(LD tashqi hujjati — kontragentga qarz, 2026-11-28)."""
	posted, posted_company = {}, {}
	for r in existing_rows:
		key = _line_key(r)
		posted[key] = flt(posted.get(key, 0) + flt(r.summa_valyutada), 2)
		posted_company[key] = flt(posted_company.get(key, 0) + flt(r.summa), 2)

	deltas = {}
	for key in set(wanted) | set(posted):
		delta = flt(flt(wanted.get(key, {}).get("summa_valyutada", 0), 2) - posted.get(key, 0), 2)
		if abs(delta) >= 0.005:
			deltas[key] = delta

	je_rows, ledger = [], []
	_swap_counterparties(deltas, posted, posted_company, je_rows, ledger, posting_date)
	for key, delta in deltas.items():
		if abs(delta) < 0.005:
			continue
		base = wanted.get(key) or dict(existing_keys[key])
		order_detail, kategoriya, wip, expense, currency, kz_fura, credit, kontragent = key
		row_party = ("Supplier", kontragent) if kontragent else party
		amount = to_company_amount(abs(delta), currency, posting_date)
		if delta > 0:
			# Yuk yetkazilgan (Order Detail to'liq, yoki shu KZ fura) — kech kelgan xarajat
			# aktivda osilib qolmasin, to'g'ridan xarajatga.
			to_expense = is_fully_delivered(order_detail) or _kz_truck_delivered(order_detail, kz_fura)
			parts = [(expense if to_expense else wip, amount, "Xarajat" if to_expense else "Kirim")]
		else:
			# Kamaytirish: avval aktivdagi qoldiqdan, yetmasa (allaqachon COGS'ga o'tgan) xarajatdan.
			from_wip = min(amount, max(_wip_balance_for(key), 0))
			parts = [(wip, from_wip, "Kirim"), (expense, flt(amount - from_wip, 2), "Xarajat")]
		sign = 1 if delta > 0 else -1
		for account, part_amount, turi in parts:
			if part_amount < 0.005:
				continue
			je_rows.append(_je_row(account, part_amount, "debit" if sign > 0 else "credit", posting_date, order_detail))
			credit_row = _je_row(credit, part_amount, "credit" if sign > 0 else "debit", posting_date, None)
			if row_party and _is_party_account(credit):
				credit_row.update({"party_type": row_party[0], "party": row_party[1]})
			je_rows.append(credit_row)
			ledger.append(
				{
					"order_detail": order_detail,
					"kategoriya": kategoriya,
					"wip_hisob": wip or None,
					"xarajat_hisob": expense,
					"valyuta": currency,
					"kz_fura": kz_fura or None,
					"kredit_hisob": credit,
					"kontragent": kontragent or None,
					"summa": sign * part_amount,
					"summa_valyutada": flt(sign * abs(delta) * part_amount / amount, 2) if amount else 0,
					"turi": turi,
				}
			)
	if not je_rows:
		return None
	je = _make_je(je_rows, posting_date, _("Tannarx: {0} {1}").format(_(doc.doctype), doc.name))
	for row in ledger:
		_insert_ledger(row, doc.doctype, doc.name, "Journal Entry", je, posting_date, ignore_links=ignore_links)
	return je


def _swap_counterparties(deltas, posted, posted_company, je_rows, ledger, posting_date):
	"""Xarajat o'zgarmadi, faqat kimga qarzligi (kredit hisobi / kontragent) almashdi — summa
	aktiv/xarajatga tegmaydi: eski kontragentdan yangisiga o'tkaziladi (Dt eski, Kt yangi).
	Aks holda allaqachon sotilgan (COGS'dagi) xarajat aktivga qaytib qolardi. Juftlangan
	summa deltas'dan ayiriladi; qolgani odatdagidek yoziladi."""
	for old in [k for k, d in deltas.items() if d < 0]:
		for new in [k for k, d in deltas.items() if d > 0 and k[:6] == old[:6] and k[6:] != old[6:]]:
			moved = flt(min(-deltas[old], deltas[new]), 2)
			if moved < 0.005:
				continue
			# Eski kontragentdagi qarz aynan yozilgan kurs bilan yopiladi.
			rate = posted_company[old] / posted[old] if posted.get(old) else 0
			amount = flt(moved * rate, 2) if rate else to_company_amount(moved, old[4], posting_date)
			for key, side, sign in ((old, "debit", -1), (new, "credit", 1)):
				credit, kontragent = key[6], key[7]
				row = _je_row(credit, amount, side, posting_date, None)
				if kontragent and _is_party_account(credit):
					row.update({"party_type": "Supplier", "party": kontragent})
				je_rows.append(row)
				order_detail, kategoriya, wip, expense, currency, kz_fura = key[:6]
				ledger.append(
					{
						"order_detail": order_detail,
						"kategoriya": kategoriya,
						"wip_hisob": wip or None,
						"xarajat_hisob": expense,
						"valyuta": currency,
						"kz_fura": kz_fura or None,
						"kredit_hisob": credit,
						"kontragent": kontragent or None,
						"summa": sign * amount,
						"summa_valyutada": sign * moved,
						"turi": "Kirim",
					}
				)
			deltas[old] = flt(deltas[old] + moved, 2)
			deltas[new] = flt(deltas[new] - moved, 2)


def _kz_truck_delivered(order_detail, kz_fura):
	"""Shu Order Detail Order'ining shu KZ furasi mijozga yetkazilganmi (KZ Transit yetkazish
	yozuvi bor)."""
	if not kz_fura:
		return False
	order = frappe.db.get_value("Order Detail", order_detail, "order")
	return bool(
		frappe.db.sql(
			"""select name from `tabKZ Transit` where `order` = %s and kz_truck = %s
			and (ifnull(sales_invoice, '') != '' or ifnull(yetkazish_je, '') != '') limit 1""",
			(order, kz_fura),
		)
	)


def _insert_ledger(row, manba_doctype, manba_name, voucher_type, voucher_no, posting_date, ignore_links=False):
	frappe.get_doc(
		{
			"doctype": LEDGER,
			"sana": posting_date,
			"manba_doctype": manba_doctype,
			"manba_name": manba_name,
			"voucher_type": voucher_type,
			"voucher_no": voucher_no,
			**row,
		}
	).insert(ignore_permissions=True, ignore_links=ignore_links)


# ---------------------------------------------------------------- manbalar -------------


def order_detail_lines(od):
	settings = frappe.get_single("Logistika Settings")
	return [
		{
			"order_detail": od.name,
			"kategoriya": xg.kategoriya("ichki"),
			"wip_account": xg.wip_for("ichki", settings.fura_xarajat_hisobi, required=False),
			"expense_account": settings.fura_xarajat_hisobi,
			# 2026-12-02: konteyner endi fura qatorida (fura_row_lines); sarlavhada eski yozuv bo'lsa —
			# summasi 0, ya'ni teskari yoziladi.
			"amount": 0,
		},
	]


def fura_row_lines(od, row):
	"""Fura qatori: sug'urta — sug'urta kompaniyasiga, konteyner — qatordagi Supplier'ga qarz;
	ikkalasi ham fura omborga (yoki Peregruz bilan KZ furaga) kelganda yoziladi (2026-12-04).
	Kontragent tanlanmagan bo'lsa — "Xarajatlar to'lanadigan hisob"ga."""
	settings = frappe.get_single("Logistika Settings")
	arrived = bool(row.get("fakt_kelish_sanasi"))
	return [
		{
			"order_detail": od.name,
			"kategoriya": xg.kategoriya("ichki"),
			"wip_account": xg.wip_for("ichki", settings.sugurta_xarajat_hisobi, required=False),
			"expense_account": settings.sugurta_xarajat_hisobi,
			# Umumiy furada — butun fura sug'urtasining shu mijozga tushgan ulushi.
			"amount": umumiy_fura.row_amount(row, "sugurta") if arrived else 0,
			"supplier": settings.get("sugurta_kontragenti"),
		},
		{
			"order_detail": od.name,
			"kategoriya": xg.kategoriya("ichki"),
			"wip_account": xg.wip_for("ichki", settings.fura_xarajat_hisobi, required=False),
			"expense_account": settings.fura_xarajat_hisobi,
			# Konteyner (2026-12-02) — fura qatorida; umumiy furada sug'urta kabi ulush bo'yicha.
			"amount": umumiy_fura.row_amount(row, "konteyner_summasi") if arrived and row.get("container") else 0,
			"supplier": row.get("konteyner_kontragenti"),
		},
	]


def _first_posting_date(doctype, name, event_date):
	"""Birinchi yozuv — voqea sanasi (kelgan / yetib borgan); keyingi tuzatishlar — bugun
	(o'tgan, yopilgan davrga yozilmasin)."""
	if event_date and not frappe.db.exists(LEDGER, {"manba_doctype": doctype, "manba_name": name}):
		return event_date
	return today()


def _row_source(row):
	return frappe._dict(doctype=furalar.CHILD, name=row.name)


def _posted_row_sources(order_detail):
	return set(
		frappe.get_all(
			LEDGER, filters={"manba_doctype": furalar.CHILD, "order_detail": order_detail}, pluck="manba_name", distinct=True
		)
	)


def sync_order_detail(od):
	"""Order Detail'ning o'z xarajati (Konteyner) va har bir fura qatorining Sug'urtasi
	(qator — alohida manba, alohida JE). Jadvaldan o'chirilgan qatorning xarajati teskari
	yoziladi."""
	currency = od.valyuta or "CNY"
	if any(flt(line["amount"]) for line in order_detail_lines(od)) or _source_rows(od.doctype, od.name):
		_require_wip_settings()
		je = sync_source_costs(od, order_detail_lines(od), currency)
		if je != od.tannarx_je:
			od.db_set("tannarx_je", je, update_modified=False)

	current = {row.name for row in od.furalar}
	for row in od.furalar:
		lines = fura_row_lines(od, row)
		if not any(flt(line["amount"]) for line in lines) and not _source_rows(furalar.CHILD, row.name):
			continue
		_require_wip_settings()
		je = sync_source_costs(_row_source(row), lines, currency, posting_date=_first_posting_date(furalar.CHILD, row.name, row.get("fakt_kelish_sanasi")))
		if je != row.tannarx_je:
			frappe.db.set_value(furalar.CHILD, row.name, "tannarx_je", je, update_modified=False)
			row.tannarx_je = je
	for name in _posted_row_sources(od.name) - current:
		cancel_source_costs(furalar.CHILD, name, source_deleted=True)


def _dimension_doctypes():
	""""Order Detail" accounting dimension maydoni (order_detail) bor doctype'lar."""
	doctypes = frappe.get_all(
		"Custom Field", filters={"fieldname": "order_detail", "fieldtype": "Link", "options": "Order Detail"}, pluck="dt"
	)
	return [
		dt
		for dt in doctypes
		if not frappe.get_meta(dt).issingle and not frappe.get_meta(dt).is_virtual and frappe.db.table_exists(dt)
	]


def _source_is_active(doctype, name):
	if doctype in ("Order Detail", furalar.CHILD):
		return False
	if not frappe.db.exists(doctype, name):
		return False
	return not frappe.get_meta(doctype).is_submittable or frappe.db.get_value(doctype, name, "docstatus") == 1


def resync_order_details(names=None):
	"""Order Detail'larning o'z xarajatlarini joriy sozlamalar bo'yicha qayta yozadi (faqat
	farq). Xato bergani Error Log'ga yoziladi, qolganlari davom etadi."""
	if not frappe.db.get_single_value("Logistika Settings", xg.get("ichki").wip_field):
		return
	for name in names or frappe.get_all("Order Detail", pluck="name"):
		frappe.db.savepoint("od_resync")
		try:
			sync_order_detail(frappe.get_doc("Order Detail", name))
		except Exception:
			frappe.db.rollback(save_point="od_resync")
			frappe.log_error(title=f"Tannarx qayta yozilmadi: {name}")


def delete_order_detail_costs(od):
	"""Order Detail o'chirilmoqda — unga bog'langan buxgalteriya izlarini bo'shatadi.

	- O'z xarajatlari (Konteyner, furalar Sug'urtasi): JE'lar bekor qilinadi.
	- Bekor qilingan manba hujjatlar (masalan bekor qilingan Warehouse Intake) — ularning
	  yozuvlari shu Order Detail bo'yicha nolga teng; hujjatlari shu Order Detail'dan uziladi.
	- Faol (submit qilingan) manba hujjat bo'lsa yoki nolga teng bo'lmasa — o'chirilmaydi.
	Keyin barcha bekor qilingan hujjatlardagi "Order Detail" dimension belgisi tozalanadi;
	hali faol buxgalteriya hujjati qolsa — qaysi ekanini aytib to'xtatiladi."""
	rows = frappe.get_all(
		LEDGER,
		filters={"order_detail": od.name},
		fields=["name", "manba_doctype", "manba_name", "voucher_type", "voucher_no", "summa", "turi"],
	)
	own = {od.doctype, furalar.CHILD}
	by_source = {}
	for r in rows:
		by_source.setdefault((r.manba_doctype, r.manba_name), []).append(r)
	blocked, detach = [], set()
	for (dt, name), source_rows in by_source.items():
		if dt in own:
			continue
		balance = sum(flt(r.summa) * (-1 if r.turi == "Chiqim" else 1) for r in source_rows)
		if _source_is_active(dt, name) or abs(balance) > 0.01:
			blocked.append(f"{_(dt)} {name}")
		else:
			detach.update(r.voucher_no for r in source_rows if r.voucher_no)
	if blocked:
		frappe.throw(
			_("Order Detail'ni o'chirib bo'lmaydi — avval quyidagi hujjatlarni bekor qiling: {0}").format(", ".join(sorted(blocked)))
		)

	for r in rows:
		if r.manba_doctype in own and r.voucher_no:
			_cancel_voucher(r.voucher_type, r.voucher_no)
	_release_dimension(od.name, detach)
	for r in rows:
		frappe.delete_doc(LEDGER, r.name, ignore_permissions=True, force=True)
	_assert_no_active_accounting(od.name)


def release_source_ledger(doc):
	"""Bekor qilingan (yoki o'chirilayotgan, xarajatlari teskari yozilgan) manba hujjat
	o'chirilmoqda: uning "Tannarx Harakati" yozuvlari (har bir Order Detail bo'yicha nolga
	teng) o'chiriladi va JE'laridagi "Order Detail" belgisi tozalanadi — aks holda bu
	yozuvlar hujjatni ham, Order Detail'ni ham o'chirishga to'sqinlik qiladi."""
	rows = frappe.get_all(
		LEDGER,
		filters={"manba_doctype": doc.doctype, "manba_name": doc.name},
		fields=["name", "order_detail", "voucher_no", "summa", "turi"],
	)
	if not rows:
		return
	balance = {}
	for r in rows:
		balance[r.order_detail] = balance.get(r.order_detail, 0) + flt(r.summa) * (-1 if r.turi == "Chiqim" else 1)
	open_ods = [od for od, value in balance.items() if abs(value) > 0.01]
	if open_ods:
		frappe.throw(
			_("{0} {1} xarajatlari hali ochiq ({2}) — avval hujjatni bekor qiling.").format(
				_(doc.doctype), doc.name, ", ".join(open_ods)
			)
		)
	vouchers = {r.voucher_no for r in rows if r.voucher_no}
	for order_detail in balance:
		_release_dimension(order_detail, vouchers, cancelled=False)
	for r in rows:
		frappe.delete_doc(LEDGER, r.name, ignore_permissions=True, force=True)


def _release_dimension(order_detail, detach_vouchers, cancelled=True):
	"""Bekor qilingan hujjatlardagi (va `detach_vouchers` — nolga teng bekor qilingan
	manbalarning yozuvlaridagi) "Order Detail" belgisini tozalaydi: ular hisobotlarga
	ta'sir qilmaydi, lekin Frappe havolani (bekor qilingan bo'lsa ham) o'chirishga to'siq
	deb hisoblaydi."""
	vouchers = tuple(detach_vouchers) or ("",)
	for dt in _dimension_doctypes():
		meta = frappe.get_meta(dt)
		table = f"`tab{dt}`"
		values = {"od": order_detail, "vouchers": vouchers}
		if dt == "GL Entry":
			field, cancelled_condition = "voucher_no", "is_cancelled = 1"
		elif dt == "Payment Ledger Entry":
			field, cancelled_condition = "voucher_no", "delinked = 1"
		elif meta.istable:
			field, cancelled_condition = "parent", "docstatus = 2"
		elif meta.is_submittable:
			field, cancelled_condition = "name", "docstatus = 2"
		else:
			continue
		condition = f"({cancelled_condition} or {field} in %(vouchers)s)" if cancelled else f"{field} in %(vouchers)s"
		frappe.db.sql(f"update {table} set order_detail = null where order_detail = %(od)s and {condition}", values)


def _assert_no_active_accounting(order_detail):
	active = []
	for dt in _dimension_doctypes():
		meta = frappe.get_meta(dt)
		if dt in ("GL Entry", "Payment Ledger Entry"):
			found = frappe.db.sql(
				f"select distinct voucher_type, voucher_no from `tab{dt}` where order_detail = %s", order_detail
			)
		elif meta.istable:
			found = frappe.db.sql(
				f"select distinct parenttype, parent from `tab{dt}` where order_detail = %s and docstatus < 2", order_detail
			)
		elif meta.is_submittable:
			found = [(dt, n) for n in frappe.db.sql_list(
				f"select name from `tab{dt}` where order_detail = %s and docstatus < 2", order_detail
			)]
		else:
			continue
		active.extend(found)
	if active:
		frappe.throw(
			_("Order Detail'ni o'chirib bo'lmaydi — avval quyidagi hujjatlarni bekor qiling: {0}").format(
				", ".join(sorted({f"{_(dt)} {name}" for dt, name in active}))
			)
		)


def _require_wip_settings(*keys):
	for key in keys or ("ichki",):
		get_required_setting(xg.get(key).wip_field)


def _loading_cost_lines(doc, measures_by_od, key, kz_fura=None, table="yuklash_xarajatlari"):
	"""Hujjatdagi har bir xarajat qatorini (Harajat turi — guruh papkasidan) Order Detail'larga
	Xizmat o'lchovi (tonna yoki kub) bo'yicha bo'ladi; aktiv — xarajat hisobining "(aktiv)" jufti
	(bo'lmasa `key` guruhining yo'ldagi hisobi)."""
	weights = allocation_weights(measures_by_od)
	lines = []
	for cost in doc.get(table) or []:
		if cost.harajat_turi:
			xg.assert_in_group(cost.harajat_turi, key)
		for od, amount in allocate_by_tonnage(cost.summa, weights).items():
			lines.append(
				{
					"order_detail": od,
					"kategoriya": xg.kategoriya(key),
					"wip_account": xg.wip_for(key, cost.harajat_turi),
					"expense_account": cost.harajat_turi,
					"amount": amount,
					"kz_fura": kz_fura,
					# Har xizmat qatorida o'z kontragenti bo'lishi mumkin (2026-12-07) — bo'sh bo'lsa hujjatniki.
					"supplier": cost.get("kontragent"),
				}
			)
	return lines


def _ledger_measures(reference_doctype, reference_name, harakat_turi):
	"""{od: (tonna, kub)} — hujjatning Ombor Harakati yozuvlaridan."""
	rows = frappe.db.sql(
		"""select `order`, sum(tonna), sum(kub) from `tabOmbor Harakati`
		where reference_doctype = %s and reference_name = %s and harakat_turi = %s and `order` is not null
		group by `order`""",
		(reference_doctype, reference_name, harakat_turi),
	)
	return {r[0]: (flt(r[1]), flt(r[2])) for r in rows}


def on_warehouse_intake_submit(doc):
	"""Fura kelgani — fura PI; tushirish xarajatlari (2026-11-24 qaytdi) — "Yuk tushirib olish"
	aktiviga, qabul qilingan yuk bo'yicha bo'linib."""
	measures = _ledger_measures("Warehouse Intake", doc.name, "Kirim")
	create_fura_purchase_invoices(doc, list(measures), doc.fura)
	create_zavod_purchase_invoices(doc, list(measures))
	if doc.get("tushirish_xarajatlari"):
		sync_ombor_costs(doc)


def peregruz_measures(doc):
	"""{Order Detail: (tonna, kub)} — Peregruz'da haqiqatda o'tkazilgan yuk."""
	measures = {}
	for row in doc.yuklar:
		if row.order and flt(row.fakt_transload) > 0:
			kub, tonna = _prorate_kub_tonna(row.fakt_transload, row.quantity, row.volume_cbm, row.net_weight)
			old_tonna, old_kub = measures.get(row.order, (0, 0))
			measures[row.order] = (old_tonna + tonna, old_kub + kub)
	return measures


def on_peregruz_submit(doc):
	resync_ld_costs(doc.order, doc.kz_truck)
	measures = peregruz_measures(doc)
	for plate, order_details in peregruz_trucks(doc).items():
		create_fura_purchase_invoices(doc, order_details, plate)
	if doc.yuklash_xarajatlari:
		lines = _loading_cost_lines(doc, measures, "ortish", kz_fura=doc.kz_truck)
		je = sync_source_costs(doc, lines, doc.valyuta, doc.tolov_hisobi, doc.sana)
		doc.db_set("tannarx_je", je, update_modified=False)


def peregruz_trucks(doc):
	"""Peregruz'dagi Xitoy furalari (qator furasi, bo'lmasa sarlavhadagi manba fura) ->
	ularning Order Detail'lari."""
	trucks = {}
	for row in doc.yuklar:
		plate = row.china_truck or doc.manba_china_truck
		if row.order and plate and flt(row.fakt_transload) > 0 and row.order not in trucks.setdefault(plate, []):
			trucks[plate].append(row.order)
	return trucks


def on_kz_truck_loading_submit(doc):
	from logistika.erp_for_logistics import kz_fura

	for order in kz_fura.orders_of_rows(doc):  # bitta KZ furada bir nechta mijoz (2026-12-01)
		resync_ld_costs(order, doc.kz_truck)
	if doc.yuklash_xarajatlari:
		sync_ombor_costs(doc)


OMBOR_COSTS = {
	"Warehouse Intake": ("tushirish", "tushirish_xarajatlari", "Kirim"),
	"KZ Truck Loading": ("ortish", "yuklash_xarajatlari", "Chiqim"),
}


def sync_ombor_costs(doc):
	"""Tushirish / ortish xarajati (2026-11-30) — kontragentga (Supplier) qarz, Order Detail'larga
	tonna/kub bo'yicha. Submitda ham, submitdan keyin Xitoy ichki logistikasi xarajatni
	kiritganda/o'zgartirganda ham chaqiriladi — faqat farq yoziladi. Kontragent almashsa — eski
	kontragentdagi qarz teskari, keyin yangisiga."""
	key, table, harakat = OMBOR_COSTS[doc.doctype]
	currency = doc.valyuta or company_currency()
	before = doc.get_doc_before_save()
	if (
		before
		and before.docstatus == 1
		and before.get("kontragent") != doc.get("kontragent")
		and _source_rows(doc.doctype, doc.name)
	):
		credit, party = ld_credit(before)
		sync_source_costs(doc, [], before.valyuta or currency, credit, party=party)
	measures = _ledger_measures(doc.doctype, doc.name, harakat)
	lines = _loading_cost_lines(doc, measures, key, kz_fura=doc.get("kz_truck"), table=table)
	credit, party = ld_credit(doc)
	je = sync_source_costs(doc, lines, currency, credit, doc.sana, party=party)
	if je != doc.get("tannarx_je"):
		doc.db_set("tannarx_je", je, update_modified=False)


def on_source_cancel(doc):
	# Kontragentga qarz bo'lib yozilgan bo'lsa (ombor xizmatlari, 2026-11-30) — teskari yozuv ham unga.
	cancel_source_costs(doc.doctype, doc.name, party=ld_credit(doc)[1] if doc.get("kontragent") else None)
	cancel_fura_purchase_invoices(doc)
	if doc.meta.has_field("tannarx_je"):
		doc.db_set("tannarx_je", None, update_modified=False)


# ---------------------------------------------------------------- fura PI --------------


def create_fura_purchase_invoices(source_doc, order_details, plate):
	"""Fura omborga (yoki Peregruz orqali KZ furaga) kelganda — shu raqamdagi har bir
	Order Detail fura qatorining "fura olib kelish summasi" uchun haydovchidan Purchase
	Invoice (debet: aktiv). Umumiy furada (umumiy_fura) — butun fura summasining shu Order
	Detail'ga pekin list ulushi bo'yicha tushgani."""
	if not plate:
		return
	settings = frappe.get_single("Logistika Settings")
	for name in order_details:
		row = furalar.find_row(name, plate)
		share = umumiy_fura.row_amount(row, "xitoy_fura_summasi") if row else 0
		if share <= 0:
			continue
		if row.fura_pi and frappe.db.get_value("Purchase Invoice", row.fura_pi, "docstatus") == 1:
			continue
		if not row.xitoy_haydovchi:
			frappe.throw(
				_('"{0}" Order Detail\'dagi "{1}" furasida fura olib kelish summasi bor, lekin "Xitoy haydovchi" tanlanmagan — Purchase Invoice kimga yozilishini bilib bo\'lmaydi.').format(name, plate)
			)
		_require_wip_settings()
		posting_date = source_doc.get("sana") or today()
		source_currency = frappe.db.get_value("Order Detail", name, "valyuta") or "CNY"
		remarks = _("Fura olib kelish: {0} ({1}) — {2} {3}").format(name, plate, share, source_currency)
		if share != flt(row.xitoy_fura_summasi):
			remarks += " " + _("(umumiy fura {0} dan ulush)").format(flt(row.xitoy_fura_summasi))
		pi = _supplier_purchase_invoice(row.xitoy_haydovchi, share, source_currency, posting_date, name, name, remarks)
		frappe.db.set_value(furalar.CHILD, row.name, "fura_pi", pi.name, update_modified=False)
		direct = is_fully_delivered(name)
		_insert_ledger(
			{
				"order_detail": name,
				"kategoriya": xg.kategoriya("ichki"),
				"wip_hisob": xg.wip_for("ichki", settings.fura_xarajat_hisobi),
				"xarajat_hisob": settings.fura_xarajat_hisobi,
				"summa": flt(pi.base_grand_total, 2),
				"summa_valyutada": flt(share, 2),
				"valyuta": source_currency,
				"turi": "Xarajat" if direct else "Kirim",
			},
			source_doc.doctype,
			source_doc.name,
			"Purchase Invoice",
			pi.name,
			posting_date,
		)


def _supplier_purchase_invoice(supplier, amount, source_currency, posting_date, bill_no, order_detail, remarks):
	"""Supplier'ga qarz (Purchase Invoice, debet: "Yo'ldagi: Ichki logistika" aktivi). Invoice valyutasi —
	Supplier kreditor hisobi valyutasi (ERPNext boshqasini qabul qilmaydi); summa kurs bo'yicha aylantiriladi."""
	settings = frappe.get_single("Logistika Settings")
	currency = get_party_account_currency("Supplier", supplier, get_company())
	company_amount = to_company_amount(amount, source_currency, posting_date)
	rate_to_company = to_company_amount(1, currency, posting_date) if currency != company_currency() else 1
	rate = flt(company_amount / rate_to_company, 2) if currency != source_currency else amount
	pi = frappe.new_doc("Purchase Invoice")
	pi.supplier = supplier
	pi.company = get_company()
	pi.posting_date = posting_date
	pi.set_posting_time = 1
	pi.bill_no = bill_no
	pi.currency = currency
	pi.conversion_rate = rate_to_company
	pi.remarks = remarks
	pi.append(
		"items",
		{
			"item_code": get_required_setting("fura_xizmat_item"),
			"qty": 1,
			"rate": rate,
			"expense_account": xg.wip_for("ichki", settings.fura_xarajat_hisobi),
			"order_detail": order_detail,
			"description": remarks,
		},
	)
	pi.flags.ignore_permissions = True
	pi.insert()
	pi.submit()
	return pi


# ------------------------------------------------- zavod o'zi olib keladi (2026-12-11) ---
# Order'da "Zavod omborgacha o'zi yetkazadi" + "Zavod necha pulga olib keladi": yuk omborga birinchi kelganda
# (qabul tasdiqlanganda) shu summa furaga emas, zavodning o'ziga qarz — zavod (Customer) nomidagi Supplier'ga.

ZAVOD_SUPPLIER_GROUP = "Xitoy zavodlari"


def zavod_supplier(zavod):
	"""Zavod (Customer) nomidagi Supplier — bo'lmasa ochiladi ("Xitoy zavodlari" guruhida)."""
	if frappe.db.exists("Supplier", zavod):
		return zavod
	if not frappe.db.exists("Supplier Group", ZAVOD_SUPPLIER_GROUP):
		frappe.get_doc(
			{"doctype": "Supplier Group", "supplier_group_name": ZAVOD_SUPPLIER_GROUP, "parent_supplier_group": "All Supplier Groups"}
		).insert(ignore_permissions=True)
	customer = frappe.db.get_value("Customer", zavod, ["customer_name", "mobile_no"], as_dict=True) or frappe._dict()
	doc = frappe.get_doc(
		{
			"doctype": "Supplier",
			"supplier_name": customer.customer_name or zavod,
			"supplier_group": ZAVOD_SUPPLIER_GROUP,
			"supplier_type": "Company",
			"country": "China",
			"mobile_no": customer.mobile_no,
		}
	)
	doc.flags.ignore_permissions = True
	doc.insert()
	return doc.name


def zavod_debt(order):
	"""Order uchun zavodga yozilgan (bekor qilinmagan) qarz — Purchase Invoice nomi (bill_no = Order, qatori shu
	Order'ning Order Detail'ida; fura PI'larida bill_no — Order Detail nomi)."""
	rows = frappe.db.sql(
		"""select pi.name from `tabPurchase Invoice` pi
		inner join `tabPurchase Invoice Item` it on it.parent = pi.name
		inner join `tabOrder Detail` od on od.name = it.order_detail
		where pi.bill_no = %s and pi.docstatus = 1 and od.`order` = %s limit 1""",
		(order, order),
	)
	return rows[0][0] if rows else None


def create_zavod_purchase_invoices(source_doc, order_details):
	posting_date = source_doc.get("sana") or today()
	orders = {}
	for od in order_details:
		orders.setdefault(frappe.db.get_value("Order Detail", od, "order"), od)
	for order, od in orders.items():
		o = frappe.db.get_value(
			"Order", order, ["zavod_yetkazadi", "zavod_yetkazish_summasi", "zavod_yetkazish_valyuta", "xitoy_postavshik"], as_dict=True
		)
		if not (o and o.zavod_yetkazadi and flt(o.zavod_yetkazish_summasi) > 0) or zavod_debt(order):
			continue
		if not o.xitoy_postavshik:
			frappe.throw(_('"{0}" Order\'ida zavod (Xitoy postavshik) tanlanmagan — qarz kimga yozilishini bilib bo\'lmaydi').format(order))
		_require_wip_settings()
		amount, currency = flt(o.zavod_yetkazish_summasi), o.zavod_yetkazish_valyuta or "CNY"
		remarks = _("Zavod o'zi olib keldi: {0} ({1}) — {2} {3}").format(order, o.xitoy_postavshik, amount, currency)
		pi = _supplier_purchase_invoice(zavod_supplier(o.xitoy_postavshik), amount, currency, posting_date, order, od, remarks)
		settings = frappe.get_single("Logistika Settings")
		_insert_ledger(
			{
				"order_detail": od,
				"kategoriya": xg.kategoriya("ichki"),
				"wip_hisob": xg.wip_for("ichki", settings.fura_xarajat_hisobi),
				"xarajat_hisob": settings.fura_xarajat_hisobi,
				"summa": flt(pi.base_grand_total, 2),
				"summa_valyutada": amount,
				"valyuta": currency,
				"turi": "Xarajat" if is_fully_delivered(od) else "Kirim",
			},
			source_doc.doctype,
			source_doc.name,
			"Purchase Invoice",
			pi.name,
			posting_date,
		)


def cancel_fura_purchase_invoices(source_doc):
	rows = _source_rows(source_doc.doctype, source_doc.name, voucher_type="Purchase Invoice")
	for r in rows:
		_cancel_voucher("Purchase Invoice", r.voucher_no)
		frappe.db.sql(
			f"update `tab{furalar.CHILD}` set fura_pi = null where fura_pi = %s", r.voucher_no
		)
		frappe.delete_doc(LEDGER, r.name, ignore_permissions=True, force=True)


# ---------------------------------------------------------------- KZ Transit -----------


def kz_transit_order_details(doc):
	"""KZ Transit / LD: shu KZ furaga ortilgan Order Detail'lar -> (tonna, kub). LD'da bir mijozning
	hamma Order'lari (2026-12-12) — xarajat ular o'rtasida ulushga bo'linadi."""
	from logistika.erp_for_logistics.ld_order import orders_of

	return {od: kz_truck_measures(od, doc.kz_truck) for od in resolve_order_details_for_kz_truck(orders_of(doc), doc.kz_truck)}


def kz_driver(doc):
	"""KZ fura haydovchisi (Supplier) — faqat shu Order + KZ fura Truck Dispatch'idan (boshqa
	Order'dagi haydovchiga qarz yozilmasin)."""
	filters = {"order": doc.order, "mashina_raqami": doc.kz_truck, "haydovchi_ismi": ["is", "set"]}
	return frappe.db.get_value("Truck Dispatch", filters, "haydovchi_ismi", order_by="creation desc")


def sync_kz_transit_costs(doc):
	"""KZ reys xarajatlari (manba — KZ Reys Xarajati, 2026-12-06) YOZILIB SAQLANISHI BILAN qarz bo'lib
	aktivga yoziladi (2026-12-10; avval — yuk yetib borganda): haydovchi bilan kelishilgan summa — KZ
	haydovchiga, sug'urta — sug'urta kompaniyasiga (o'z valyutasida), ovqat puli — KZ kontragentiga.
	"Yetib bordi" pulga tegmaydi; aktivdan tannarxga — faqat "Sotuv"da (create_sale). Kontragent
	topilmasa — to'lov hisobiga."""
	settings = frappe.get_single("Logistika Settings")
	currency = doc.valyuta or company_currency()
	parts = [
		(flt(doc.haydovchi_summasi), currency, kz_driver(doc), _("KZ haydovchi (Truck Dispatch)")),
		(flt(doc.sugurta_summa), doc.sugurta_valyutasi or currency, settings.get("sugurta_kontragenti"), _("Sug'urta kompaniyasi")),
		(flt(doc.eski_ovqat_puli), currency, settings.get("kz_kontragenti"), _("KZ kontragenti")),
	]
	parts = [p for p in parts if p[0] > EPSILON]
	if not parts and not _source_rows(doc.doctype, doc.name):
		return
	measures = kz_transit_order_details(doc)
	weights = allocation_weights(measures)
	if parts and not any(flt(w) > 0 for w in weights.values()):
		frappe.msgprint(
			_("KZ reys xarajatlari hali tannarxga yozilmadi: shu KZ furaga submit qilingan yuklash topilmadi."),
			indicator="orange",
			alert=True,
		)
		return
	missing = [label for _amount, _currency, supplier, label in parts if not supplier]
	if missing:
		frappe.msgprint(
			_("Kontragent topilmadi: {0} — xarajat to'lov hisobiga yozildi (Logistika Settings / Truck Dispatch'ni to'ldirib, KZ Reys Xarajati'ni qayta saqlang).").format(", ".join(missing)),
			indicator="orange",
			alert=True,
		)
	expense = get_required_setting("kz_xarajat_hisobi")
	wip = xg.wip_for("tashqi", expense)
	lines = [
		{
			"order_detail": od,
			"kategoriya": xg.kategoriya("tashqi"),
			"wip_account": wip,
			"expense_account": expense,
			"amount": amount,
			"currency": line_currency,
			"kz_fura": doc.kz_truck,
			"supplier": supplier,
		}
		for total, line_currency, supplier, _label in parts
		for od, amount in allocate_by_tonnage(total, weights).items()
	]
	je = sync_source_costs(doc, lines, currency, doc.tolov_hisobi, posting_date=today())
	if je != doc.tannarx_je:
		doc.db_set("tannarx_je", je, update_modified=False)


def resync_kz_transits(names=None, fill_insurance=False):
	"""KZ reys xarajatlari qayta yoziladi (kontragent almashdi). fill_insurance — Settings'da KZ
	sug'urta summasi berildi: hali yetib bormagan, sug'urtasi 0 reyslar shu summani oladi."""
	from logistika.erp_for_logistics.doctype.kz_reys_xarajati.kz_reys_xarajati import DOCTYPE

	for name in names or frappe.get_all(DOCTYPE, pluck="name"):
		frappe.db.savepoint("kzt_resync")
		try:
			doc = frappe.get_doc(DOCTYPE, name)
			if not fill_insurance:
				sync_kz_transit_costs(doc)
			elif not flt(doc.sugurta_summa) and not doc.fakt_yetib_borgan:
				doc.flags.fill_insurance = True
				doc.save(ignore_permissions=True)
			# fill_insurance'da qolganlariga tegilmaydi: migratsiya qilingan eski reyslarda (yetib bormagan,
			# lekin xarajati yozilgan) sinxron yozilgan xarajatni teskari qilib yuborardi.
		except Exception:
			frappe.db.rollback(save_point="kzt_resync")
			frappe.log_error(title=f"KZ reys xarajati qayta yozilmadi: {name}")


QARZ_SETTINGS = ("sugurta_kontragenti", "kz_kontragenti")


def on_settings_update(settings):
	"""Sug'urta / KZ kontragenti tanlandi yoki almashdi — yozilgan xarajatlar yangi kontragentga."""
	before = settings.get_doc_before_save()
	if not before:
		return
	frappe.clear_document_cache("Logistika Settings", "Logistika Settings")
	if any(before.get(f) != settings.get(f) for f in QARZ_SETTINGS):
		resync_order_details()
		resync_kz_transits()
	# 2026-12-09: Settings'dagi KZ sug'urta summasi ishlatilmaydi — reyslarga yozilmaydi.


# ---------------------------------------------------------------- Kassa (Kutilmagan) ----


def order_measures(order):
	"""{Order Detail: (tonna, kub)} — Order'ning kutilayotgan yuki (fura qatorlari: pekin list
	bo'lsa fakt, bo'lmasa taxminiy)."""
	result = {}
	for od in frappe.get_all("Order Detail", filters={"order": order}, pluck="name"):
		rows = frappe.get_all(
			furalar.CHILD,
			filters={"parent": od, "parenttype": "Order Detail"},
			fields=["fakt_tonna", "taxminiy_tonna", "fakt_kub", "taxminiy_kub"],
		)
		loads = [furalar.row_load(r) for r in rows]
		result[od] = (sum(t for t, _k in loads), sum(k for _t, k in loads))
	return result


def sync_kassa_costs(doc):
	"""Kassa "Расход" + "Расходы" + Order: summa Order'ning Order Detail'lariga tonna/kub
	bo'yicha "Kutilmagan" aktiviga (to'liq yetkazilganiga — to'g'ridan xarajatga)."""
	xg.assert_in_group(doc.expense_account, "kutilmagan")
	weights = allocation_weights(order_measures(doc.order))
	if not any(flt(w) > 0 for w in weights.values()):
		frappe.throw(_("{0}: Order'da tonna/kub kiritilgan yuk yo'q — xarajatni bo'lib bo'lmaydi").format(doc.order))
	wip = xg.wip_for("kutilmagan", doc.expense_account)
	lines = [
		{
			"order_detail": od,
			"kategoriya": xg.kategoriya("kutilmagan"),
			"wip_account": wip,
			"expense_account": doc.expense_account,
			"amount": amount,
		}
		for od, amount in allocate_by_tonnage(doc.amount, weights).items()
	]
	return sync_source_costs(doc, lines, doc.cash_account_currency, doc.cash_account, doc.date)


# ---------------------------------------------------------------- LD (Dokument) ---------


def sync_ld_costs(doc):
	"""Logistic Documentation xarajatlari — "Dokument" aktiviga, shu Order + KZ furaga ortilgan
	yuklar bo'yicha (KZ Transit kabi). Yuk hali ortilmagan bo'lsa — ogohlantirish; KZ Truck
	Loading / Peregruz submit qilinganda resync_ld_costs() qayta yozadi."""
	rows = [r for r in doc.get("xarajatlar") or [] if flt(r.summa) > 0]
	posted = _source_rows(doc.doctype, doc.name)
	if not rows and not posted:
		return
	measures = kz_transit_order_details(doc)
	if rows and not any(flt(w) > 0 for w in allocation_weights(measures).values()):
		frappe.msgprint(
			_("Dokument xarajatlari hali tannarxga yozilmadi: shu KZ furaga yuk ortilmagan. Yuk ortilganda avtomatik yoziladi."),
			indicator="orange",
			alert=True,
		)
		if not posted:
			return
		lines = []  # yuklash bekor qilingan — avval yozilgani teskari
	else:
		lines = _loading_cost_lines(doc, measures, "dokument", kz_fura=doc.kz_truck, table="xarajatlar")
	currency = doc.valyuta or company_currency()
	# Kontragent almashsa — qarz eski kontragentdan yangisiga o'tadi (_swap_counterparties),
	# xarajat aktiv/COGS'da qanday bo'lsa shunday qoladi.
	credit, party = ld_credit(doc)
	je = sync_source_costs(doc, lines, currency, credit, party=party)
	if je != doc.tannarx_je:
		doc.db_set("tannarx_je", je, update_modified=False)


def ld_credit(doc):
	"""LD xarajatining kredit tomoni: kontragent (Supplier) — uning kreditor hisobi, qarz
	sifatida; bo'lmasa (eski hujjatlar) — to'lov hisobi."""
	if doc.get("kontragent"):
		return supplier_account(doc.kontragent), ("Supplier", doc.kontragent)
	return doc.tolov_hisobi, None


def supplier_account(supplier):
	"""Supplier'ning kreditor hisobi — ERPNext tartibida (valyutasi Supplier valyutasiga mos)."""
	from erpnext.accounts.party import get_party_account

	company = get_company()
	try:
		return get_party_account("Supplier", supplier, company)
	except frappe.PermissionError:
		# Xarajatni Account ruxsati yo'q foydalanuvchi kiritdi (masalan Xitoy ichki logistikasi
		# ombor xizmatini, 2026-11-30) — qarz hisobi tizim tomonidan aniqlanadi.
		return _supplier_payable(supplier, company)


def _supplier_payable(supplier, company):
	account = frappe.db.get_value("Party Account", {"parenttype": "Supplier", "parent": supplier, "company": company}, "account")
	if not account:
		group = frappe.db.get_value("Supplier", supplier, "supplier_group")
		account = frappe.db.get_value("Party Account", {"parenttype": "Supplier Group", "parent": group, "company": company}, "account")
	return account or frappe.get_cached_value("Company", company, "default_payable_account")


def resync_ld_costs(order, kz_truck):
	if not order or not kz_truck:
		return
	# Ombor hujjati LD xatosi (kurs, hisob) tufayli to'xtamasin — xato yoziladi va ogohlantiriladi.
	from logistika.erp_for_logistics import ld_order

	for name in ld_order.names(order, kz_truck):  # LD `orderlar`ida bo'lsa ham (2026-12-12)
		frappe.db.savepoint("ld_resync")
		try:
			sync_ld_costs(frappe.get_doc("Logistic Documentation", name))
		except Exception:
			frappe.db.rollback(save_point="ld_resync")
			frappe.clear_last_message()
			frappe.log_error(title=f"LD xarajatlari qayta yozilmadi: {name}")
			frappe.msgprint(
				_("{0} dokument xarajatlari tannarxga yozilmadi — LD'ni ochib saqlang (Error Log'da tafsilot).").format(name),
				indicator="orange",
				alert=True,
			)


def _balances(order_detail, kz_fura):
	"""(kategoriya, wip, xarajat) bo'yicha aktivdagi qoldiq. kz_fura=None — Xitoy tomoni."""
	condition = "(kz_fura is null or kz_fura = '')" if not kz_fura else "kz_fura = %(kz)s"
	return frappe.db.sql(
		f"""select kategoriya, wip_hisob, xarajat_hisob,
			sum(case when turi = 'Kirim' then summa when turi = 'Chiqim' then -summa else 0 end) as qoldiq
		from `tab{LEDGER}`
		where order_detail = %(od)s and {condition} and wip_hisob is not null
		group by kategoriya, wip_hisob, xarajat_hisob
		having abs(qoldiq) > 0.005""",
		{"od": order_detail, "kz": kz_fura},
		as_dict=True,
	)


def _delivery_entries(doc, posting_date):
	"""Shu KZ furadagi yetkazilgan ulush: aktivdan xarajatga o'tadigan JE qatorlari, Tannarx
	Harakati "Chiqim" yozuvlari va sotuv qatorlari [(od, tonna, kub)]."""
	je_rows, ledger, si_rows = [], [], []
	for od, (tonna, kub) in kz_transit_order_details(doc).items():
		if tonna <= EPSILON:
			continue
		# Ulush — haqiqatda qabul qilingan (kelgan) yukdan: yo'ldagi fura xarajati hali yozilmagan,
		# u kelganda o'z sotuviga tushadi.
		remaining = received_tonnage(od) - delivered_tonnage(od, exclude_kz_transit=doc.name)
		share = 1 if remaining <= tonna + EPSILON else tonna / remaining
		parts = [(b, share, None) for b in _balances(od, None)] + [
			(b, 1, doc.kz_truck) for b in _balances(od, doc.kz_truck)
		]
		for balance, part, kz_fura in parts:
			amount = flt(balance.qoldiq * part, 2)
			if abs(amount) < 0.005:
				continue
			je_rows.append(_je_row(balance.xarajat_hisob, amount, "debit", posting_date, od))
			je_rows.append(_je_row(balance.wip_hisob, amount, "credit", posting_date, od))
			ledger.append(
				{
					"order_detail": od,
					"kategoriya": balance.kategoriya,
					"wip_hisob": balance.wip_hisob,
					"xarajat_hisob": balance.xarajat_hisob,
					"summa": amount,
					"tonna": tonna,
					"turi": "Chiqim",
					"kz_fura": kz_fura,
				}
			)
		si_rows.append((od, tonna, kub))
	return je_rows, ledger, si_rows


def _sale_currency(customer):
	"""Sotuv mijozning debitor hisobi valyutasida (ERPNext boshqasiga ruxsat bermaydi)."""
	return get_party_account_currency("Customer", customer, get_company()) or company_currency()


def sale_preview(doc):
	""""Sotuv" oynasi uchun: shu KZ furadagi Order Detail'lar, sotuvda aktivdan xarajatga
	o'tadigan tannarx (kompaniya valyutasida) va sotuv valyutasi."""
	_je_rows, ledger, si_rows = _delivery_entries(doc, today())
	order = frappe.db.get_value("Order", doc.order, ["kliyent", "xizmat_olchovi"], as_dict=True)
	valyuta, kompaniya = _sale_currency(order.kliyent), company_currency()
	return {
		"rows": [{"order_detail": od, "tonna": flt(t, 3), "kub": flt(k, 3)} for od, t, k in si_rows],
		"tannarx": flt(sum(r["summa"] for r in ledger), 2),
		"xarajatlar": _cost_breakdown(doc, ledger),
		"eksport_hujjati": _customer_export_docs([od for od, _t, _k in si_rows], valyuta),
		# Kompaniya valyutasidagi tannarxni sotuv valyutasiga o'tkazish (foyda uchun); kurs yo'q — None.
		"kurs": 1 if valyuta == kompaniya else (flt(get_exchange_rate(kompaniya, valyuta, today())) or None),
		"kompaniya_valyutasi": kompaniya,
		"valyuta": valyuta,
		"olchov": order.xizmat_olchovi,
		"mijoz": order.kliyent,
	}


def _cost_breakdown(doc, ledger):
	"""Sotuvda xarajatga o'tadigan tannarx guruhlar bo'yicha (2026-12-06): Ichki logistika, Yuk
	tushirib olish, Yuk ortish, Haydovchi (kelishilgan), Tashqi logistika (sug'urta, ovqat, boshqa),
	Dokument, Kutilmagan. Kompaniya valyutasida; bo'sh guruh chiqmaydi."""
	by_group = {}
	for row in ledger:
		by_group[row["kategoriya"]] = by_group.get(row["kategoriya"], 0) + flt(row["summa"])
	tashqi = by_group.get(xg.kategoriya("tashqi"), 0)
	driver = kz_driver(doc)
	krx = frappe.db.get_value("KZ Reys Xarajati", {"kz_transit": doc.name})
	haydovchi = 0
	if driver and tashqi and krx:
		posted = frappe.db.sql(
			f"""select sum(summa) from `tab{LEDGER}` where manba_doctype = 'KZ Reys Xarajati' and manba_name = %s
			and kontragent = %s and turi = 'Kirim' and kz_fura = %s""",
			(krx, driver, doc.kz_truck),
		)[0][0]
		haydovchi = min(flt(posted), tashqi)
	result = []
	for group in xg.GROUPS:
		amount = by_group.get(group.kategoriya, 0)
		if group.key == "tashqi":
			if haydovchi:
				result.append({"key": "haydovchi", "label": _("Haydovchi (kelishilgan)"), "summa": flt(haydovchi, 2)})
			amount -= haydovchi
		if abs(amount) >= 0.005:
			result.append({"key": group.key, "label": _(group.kategoriya), "summa": flt(amount, 2)})
	return result


def _customer_export_docs(order_details, valyuta):
	"""Shu sotuvdagi pekin listlarning mijoz to'laydigan Xitoy eksport hujjatlari (alohida "Broker
	xizmati" Sales Invoice bilan) — sotuv oynasida qo'shimcha daromad sifatida ko'rsatiladi."""
	declarations = frappe.get_all("Ichki Deklaratsiya", filters={"order_detail": ["in", order_details or [""]]}, pluck="name")
	docs = frappe.get_all(
		"Xitoy Eksport Hujjati",
		# 2026-12-09: zavod va mijoz birga to'lashi mumkin — mijoz ulushi (mijoz_summa)
		filters={"ichki_deklaratsiya": ["in", declarations or [""]], "kim_tolaydi": ["in", ["Mijoz", "Ikkalasi"]], "status": "Yakunlandi"},
		fields=["name", "summa", "mijoz_summa", "kim_tolaydi", "valyuta"],
		order_by="creation asc",
	)
	result = []
	for x in docs:
		x.summa = flt(x.mijoz_summa) if (x.kim_tolaydi == "Ikkalasi" or x.mijoz_summa) else flt(x.summa)
		rate = 1 if (x.valyuta or valyuta) == valyuta else flt(get_exchange_rate(x.valyuta, valyuta, today()))
		result.append({"name": x.name, "summa": flt(x.summa), "valyuta": x.valyuta, "summa_sotuv": flt(flt(x.summa) * rate, 2) if rate else None})
	return result


def create_sale(doc, summa, posting_date=None):
	"""Yuk mijozga yetib borgach — sotuv (2026-12-04): kiritilgan summaga Sales Invoice
	(submit) va shu paytning o'zida yetkazilgan ulush tannarxi aktivdan xarajatga (bitta JE).
	Sales Invoice bekor qilinsa — on_sales_invoice_cancel hammasini qaytaradi."""
	if not doc.fakt_yetib_borgan:
		frappe.throw(_("Avval \"Fakt yetib borgan\" sanani kiriting va saqlang"))
	if flt(summa) <= 0:
		frappe.throw(_("Sotuv summasini kiriting"))
	if doc.sales_invoice and frappe.db.get_value("Sales Invoice", doc.sales_invoice, "docstatus") == 1:
		frappe.throw(_("Sotuv allaqachon yaratilgan: {0}").format(doc.sales_invoice))
	if doc.sales_invoice or doc.yetkazish_je:
		undo_delivery(doc)  # eski tartibdagi draft (narxsiz) Sales Invoice
	posting_date = posting_date or today()
	je_rows, ledger, si_rows = _delivery_entries(doc, posting_date)
	if not si_rows:
		frappe.throw(_("Bu KZ furada shu Order'ning yuki topilmadi — sotuv qilib bo'lmaydi"))
	je = None
	if je_rows:
		je = _make_je(je_rows, posting_date, _("Tannarx (sotildi): {0} {1}").format(doc.name, doc.kz_truck))
	for row in ledger:
		_insert_ledger(row, doc.doctype, doc.name, "Journal Entry", je, posting_date)
	if not ledger:
		# Xarajatsiz yetkazish ham hisobga olinsin (keyingi ulushlar to'g'ri bo'lishi uchun).
		for od, tonna, _kub in si_rows:
			_insert_ledger(
				{"order_detail": od, "kategoriya": xg.kategoriya("tashqi"), "xarajat_hisob": get_required_setting("kz_xarajat_hisobi"), "summa": 0, "tonna": tonna, "turi": "Chiqim"},
				doc.doctype,
				doc.name,
				None,
				None,
				posting_date,
			)
	si = _make_sales_invoice(doc, si_rows, posting_date, summa)
	doc.db_set({"yetkazish_je": je, "sales_invoice": si})  # modified yangilanadi — eski forma saqlanmaydi
	_mirror_sale(doc, si)
	return si


SERVICE_UOMS = ("Tonna", "Kub")


def ensure_service_uoms(item_code):
	"""Xizmat miqdori kasr (19.935 t) — "Tonna"/"Kub" birliklari kasrga ruxsat bilan; xizmat
	mahsulotining asosiy birligi butun son ("Nos") bo'lsa — "Tonna" (2026-12-04)."""
	for uom in SERVICE_UOMS:
		if not frappe.db.exists("UOM", uom):
			frappe.get_doc({"doctype": "UOM", "uom_name": uom, "must_be_whole_number": 0}).insert(ignore_permissions=True)
		elif frappe.db.get_value("UOM", uom, "must_be_whole_number"):
			frappe.db.set_value("UOM", uom, "must_be_whole_number", 0)
	stock_uom = frappe.db.get_value("Item", item_code, "stock_uom")
	if stock_uom not in SERVICE_UOMS and frappe.db.get_value("UOM", stock_uom, "must_be_whole_number"):
		frappe.db.set_value("Item", item_code, "stock_uom", "Tonna")
		frappe.db.sql("delete from `tabUOM Conversion Detail` where parenttype = 'Item' and parent = %s and uom = %s", (item_code, stock_uom))
	have = set(frappe.get_all("UOM Conversion Detail", filters={"parenttype": "Item", "parent": item_code}, pluck="uom"))
	for uom in SERVICE_UOMS:
		if uom not in have:
			frappe.get_doc(
				{"doctype": "UOM Conversion Detail", "parent": item_code, "parenttype": "Item", "parentfield": "uoms", "uom": uom, "conversion_factor": 1, "idx": len(have) + 1}
			).db_insert()
			have.add(uom)


def _ensure_uom(item_code, uom):
	if uom == frappe.db.get_value("Item", item_code, "stock_uom"):
		return
	if not frappe.db.exists("UOM Conversion Detail", {"parenttype": "Item", "parent": item_code, "uom": uom}):
		idx = frappe.db.count("UOM Conversion Detail", {"parenttype": "Item", "parent": item_code}) + 1
		frappe.get_doc(
			{"doctype": "UOM Conversion Detail", "parent": item_code, "parenttype": "Item", "parentfield": "uoms", "uom": uom, "conversion_factor": 1, "idx": idx}
		).db_insert()


def _sale_amounts(summa, si_rows, kub):
	"""Sotuv summasi Order Detail'larga: "Kub" xizmatida kub ulushi, lekin biror qatorda hajm
	yo'q bo'lsa — hammasi tonna bo'yicha (hajmsiz qator sotuvdan tushib qolmasin)."""
	index = 2 if kub and all(flt(k) > 0 for _od, t, k in si_rows if flt(t) > 0) else 1
	amounts = allocate_by_tonnage(summa, {row[0]: flt(row[index]) for row in si_rows})
	return amounts or {si_rows[-1][0]: flt(summa, 2)}


def _make_sales_invoice(doc, si_rows, posting_date, summa):
	"""Har Order Detail — bitta qator (daromad shu Order Detail o'lchovi bilan), summa yuk
	ulushi (tonna yoki kub) bo'yicha bo'linadi. Miqdor 1, tonna tavsifda: kiritilgan summa
	tiyinigacha aynan chiqishi uchun (tonna × narx yaxlitlanib farq berardi)."""
	order = frappe.get_doc("Order", doc.order)
	item_code = get_required_setting("logistika_xizmat_item")
	_ensure_uom(item_code, "Nos")
	kub = order.xizmat_olchovi == "Kub"
	amounts = _sale_amounts(summa, si_rows, kub)
	si = frappe.new_doc("Sales Invoice")
	si.customer = order.kliyent
	si.company = get_company()
	si.posting_date = posting_date
	si.set_posting_time = 1
	si.currency = _sale_currency(order.kliyent)
	si.remarks = _("Logistika xizmati: {0}, KZ fura {1} ({2})").format(doc.order, doc.kz_truck, doc.name)
	si.taxes_and_charges = None
	for od, tonna, k in si_rows:
		if not amounts.get(od):
			continue
		si.append(
			"items",
			{
				"item_code": item_code,
				"qty": 1,
				"uom": "Nos",
				"conversion_factor": 1,
				"rate": amounts[od],
				"income_account": get_required_setting("daromad_hisobi"),
				"order_detail": od,
				"description": _("{0}: {1} {2}, KZ fura {3}").format(
					od, flt(k if kub else tonna, 3), "m³" if kub else _("t"), doc.kz_truck
				),
			},
		)
	si.set("taxes", [])
	si.flags.ignore_permissions = True
	si.flags.kz_sotuv = True
	si.insert()
	si.submit()
	return si.name


def undo_delivery(doc):
	"""Sotuv bekor: draft Sales Invoice o'chiriladi (submit qilingani — avval bekor qilinsin),
	tannarx JE bekor, Chiqim yozuvlari o'chiriladi — xarajat yana aktivda."""
	si = doc.sales_invoice
	if si and frappe.db.exists("Sales Invoice", si):
		if frappe.db.get_value("Sales Invoice", si, "docstatus") == 1:
			frappe.throw(_("Sotuv yaratilgan ({0}) — avval Sales Invoice'ni bekor qiling.").format(si))
		doc.db_set("sales_invoice", None, update_modified=False)
		if frappe.db.get_value("Sales Invoice", si, "docstatus") == 0:
			frappe.delete_doc("Sales Invoice", si, ignore_permissions=True)
	_cancel_voucher("Journal Entry", doc.yetkazish_je)
	for name in frappe.get_all(LEDGER, filters={"manba_doctype": doc.doctype, "manba_name": doc.name, "turi": "Chiqim"}, pluck="name"):
		frappe.delete_doc(LEDGER, name, ignore_permissions=True, force=True)
	doc.db_set({"yetkazish_je": None, "sales_invoice": None})
	_mirror_sale(doc, None)


def _mirror_sale(doc, sales_invoice):
	"""Sotuv KZ Reys Xarajati formasida ham ko'rinsin (ko'zgu)."""
	if doc.doctype == "KZ Transit":
		from logistika.erp_for_logistics.doctype.kz_reys_xarajati import kz_reys_xarajati

		kz_reys_xarajati.set_sales_invoice(doc.name, sales_invoice)


def on_sales_invoice_before_submit(doc, method=None):
	"""Order Detail'ga bog'langan logistika xizmati sotuvi faqat KZ Transit'dagi "Sotuv" orqali
	(create_sale) — u tannarxni ham xarajatga o'tkazadi. Bekor qilingan sotuvni "Amend" qilish
	yoki qo'lda yaratish tannarxsiz daromad berardi."""
	if doc.flags.kz_sotuv:
		return
	item = frappe.db.get_single_value("Logistika Settings", "logistika_xizmat_item")
	if item and any(row.item_code == item and row.get("order_detail") for row in doc.items):
		frappe.throw(_("Logistika xizmati sotuvi faqat KZ Transit'dagi \"Sotuv\" tugmasi orqali yaratiladi."))


def on_sales_invoice_cancel(doc, method=None):
	"""KZ Transit sotuvi bekor qilindi — tannarx aktivga qaytadi, "Sotuv" yana qilinadi."""
	for name in frappe.get_all("KZ Transit", filters={"sales_invoice": doc.name}, pluck="name"):
		undo_delivery(frappe.get_doc("KZ Transit", name))


def on_kz_transit_update(doc):
	"""KZ reys xarajati yozilishi bilan qarz bo'lib aktivga; tannarx "Sotuv" tugmasida (create_sale)
	xarajatga o'tadi; yetib borish pulga tegmaydi (2026-12-10). Sana o'chirilsa — sotuv bo'lsa ruxsat yo'q."""
	from logistika.erp_for_logistics.doctype.kz_reys_xarajati import kz_reys_xarajati

	if not doc.fakt_yetib_borgan and (doc.yetkazish_je or doc.sales_invoice):
		undo_delivery(doc)
	kz_reys_xarajati.on_transit_update(doc)
