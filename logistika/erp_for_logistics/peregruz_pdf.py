# Copyright (c) 2026, sardorbek qamchibekov and contributors
# For license information, please see license.txt

# "Перегруз данный" PDF (2026-11-28): Logistic Documentation'ning Order + KZ furasiga ortilgan
# yuklardan (KZ Truck Loading / Peregruz) jadval. Xodim qatorlarni oynada tahrirlab PDF'ni
# qayta yasaydi — tahrirlangan qatorlar LD'da (peregruz_malumot) saqlanadi.

import frappe
from frappe import _
from frappe.utils import escape_html, flt, formatdate, today

from logistika.erp_for_logistics import joy as joy_birlik
from logistika.erp_for_logistics.ombor_ledger import _prorate_kub_tonna

# 2026-12-05: joy (qadoq) — ortilgan miqdor; soni — dona (hujjat uchun, pekin listda bo'lmasa bo'sh).
FIELDS = ("order_detail", "china_truck", "part_name", "joy", "soni", "vazn_kg", "kub")
NUMBERS = ("joy", "soni", "vazn_kg", "kub")
SOURCES = (("KZ Truck Loading", "KZ Load Item", "fakt_ortilgan"), ("Peregruz", "Peregruz Item", "fakt_transload"))


def loaded_rows(orders, kz_truck, decl=None):
	"""Shu Order(lar) + KZ furaga haqiqatda ortilgan qatorlar (submit qilingan hujjatlardan). `orders` —
	Order yoki ro'yxat (bitta mijoz + bitta KZ fura = bitta LD, 2026-12-12); qator Order Detail'i orqali —
	bir nechta Orderli ortishda sarlavhada Order bo'sh. `decl`
	(2026-12-03, qatorli LD) — faqat shu pekin list qatorlari: izli qator — iz bo'yicha, izsiz eski
	qator — (Order Detail, Xitoy fura)ning birinchi pekin listiga."""
	rows = []
	first_decl = {}
	from logistika.erp_for_logistics.ld_order import as_list

	orders = as_list(orders)
	if not orders or not kz_truck:
		return rows
	for parent, child, qty_field in SOURCES:
		for r in frappe.db.sql(
			f"""select i.`order` as order_detail, i.china_truck, i.part_name, i.quantity, i.net_weight, i.volume_cbm,
				i.{qty_field} as qty, i.ichki_deklaratsiya
			from `tab{parent}` p inner join `tab{child}` i on i.parent = p.name and i.parenttype = %(dt)s
			inner join `tabOrder Detail` od on od.name = i.`order`
			where od.`order` in %(orders)s and p.kz_truck = %(kz)s and p.docstatus = 1 and i.{qty_field} > 0
			order by p.sana, p.name, i.idx""",
			{"dt": parent, "orders": tuple(orders), "kz": kz_truck},
			as_dict=True,
		):
			if decl and (r.ichki_deklaratsiya or joy_birlik.first_decl(r.order_detail, r.china_truck, first_decl)) != decl:
				continue
			kub, tonna = _prorate_kub_tonna(r.qty, r.quantity, r.volume_cbm, r.net_weight)
			rows.append(
				{
					"order_detail": r.order_detail,
					"china_truck": r.china_truck,
					"part_name": r.part_name,
					"joy": flt(r.qty, 3),
					"soni": joy_birlik.dona(r.qty, r.ichki_deklaratsiya, r.part_name, r.order_detail, r.china_truck),
					"vazn_kg": flt(tonna * 1000, 2),
					"kub": flt(kub, 3),
				}
			)
	return rows


def clean_rows(rows):
	if isinstance(rows, str):
		rows = frappe.parse_json(rows)
	result = []
	for r in rows or []:
		row = {f: r.get(f) for f in FIELDS}
		for f in NUMBERS:
			row[f] = flt(row[f], 3)
		for f in ("order_detail", "china_truck", "part_name"):
			row[f] = (row[f] or "").strip()
		if row["part_name"] or any(row[f] for f in NUMBERS):
			result.append(row)
	if not result:
		frappe.throw(_("Peregruz jadvalida kamida bitta qator bo'lishi kerak"))
	return result


def render_html(doc, rows, izoh=None, zavod=None):
	client = frappe.db.get_value("Order", doc.order, "kliyent") if doc.order else ""
	esc = lambda v: escape_html(str(v if v is not None else ""))  # noqa: E731
	num = lambda v, p=2: f"{flt(v, p):,.{p}f}".replace(",", " ")  # noqa: E731
	# Joy/dona: butun bo'lsa kasrsiz; 0 yoki noma'lum (pekin listda dona yo'q) — bo'sh katak.
	qty = lambda v: "" if not flt(v) else num(v, 0 if flt(v, 3).is_integer() else 3)  # noqa: E731
	body = "".join(
		f"<tr><td>{i}</td><td>{esc(r['order_detail'])}</td><td>{esc(r['china_truck'])}</td><td>{esc(r['part_name'])}</td>"
		f"<td class='n'>{qty(r['joy'])}</td><td class='n'>{qty(r['soni'])}</td><td class='n'>{num(r['vazn_kg'])}</td><td class='n'>{num(r['kub'], 3)}</td></tr>"
		for i, r in enumerate(rows, 1)
	)
	total = {f: sum(flt(r[f]) for r in rows) for f in NUMBERS}
	note = f"<p class='note'>{esc(izoh)}</p>" if izoh else ""
	return f"""<!doctype html><html><head><meta charset="utf-8"><style>
		@page {{ size: A4 landscape; margin: 14mm; }}
		body {{ font-family: "DejaVu Sans", "Noto Sans", "PingFang SC", "Microsoft YaHei", Arial, sans-serif; font-size: 10.5pt; color: #111; }}
		h1 {{ font-size: 16pt; margin: 0 0 4mm; }}
		.meta td {{ padding: 1mm 6mm 1mm 0; }}
		table.t {{ width: 100%; border-collapse: collapse; margin-top: 5mm; }}
		table.t th, table.t td {{ border: 1px solid #444; padding: 1.6mm 2mm; }}
		table.t th {{ background: #eee; text-align: left; }}
		.n {{ text-align: right; white-space: nowrap; }}
		tr.total td {{ font-weight: bold; background: #f5f5f5; }}
		.note {{ margin-top: 5mm; }}
	</style></head><body>
		<h1>Перегруз данный / Transload data</h1>
		<table class="meta">
			<tr><td>Заказ / Order:</td><td><b>{esc(doc.order)}</b></td><td>Клиент / Client:</td><td><b>{esc(client)}</b></td></tr>
			<tr><td>Фура KZ / KZ truck:</td><td><b>{esc(doc.kz_truck)}</b></td><td>Дата / Date:</td><td><b>{formatdate(today(), "dd.MM.yyyy")}</b></td></tr>
			<tr><td>Документ / Document:</td><td>{esc(doc.name)}</td><td>{"Поставщик / Supplier:" if zavod else ""}</td><td><b>{esc(zavod or "")}</b></td></tr>
		</table>
		<table class="t">
			<tr><th>№</th><th>Груз / Cargo</th><th>Фура CN / CN truck</th><th>Товар / Product</th><th class="n">Мест / Pkgs</th><th class="n">Кол-во, шт / Qty, pcs</th><th class="n">Вес, кг / Weight, kg</th><th class="n">Объём, м³ / CBM</th></tr>
			{body}
			<tr class="total"><td colspan="4">Итого / Total</td><td class="n">{qty(total['joy'])}</td><td class="n">{qty(total['soni'])}</td><td class="n">{num(total['vazn_kg'])}</td><td class="n">{num(total['kub'], 3)}</td></tr>
		</table>
		{note}
	</body></html>"""


def to_pdf(html):
	"""wkhtmltopdf (Frappe'ning odatiy chop etishi) bo'lmasa — WeasyPrint (Frappe bilan keladi)."""
	try:
		from frappe.utils.pdf import get_pdf

		content = get_pdf(html, options={"orientation": "Landscape", "page-size": "A4"})
		if content and content.startswith(b"%PDF"):
			return content
	except Exception:
		frappe.clear_last_message()
	from weasyprint import HTML

	return HTML(string=html).write_pdf()
