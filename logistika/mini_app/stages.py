# Copyright (c) 2026, sardorbek qamchibekov and contributors
# For license information, please see license.txt

# Mijoz ko'radigan bosqichlar: 12 ta ichki (ruscha) pipeline statusi → 7 ta tushunarli
# bosqich (spec 2026-11-18-telegram-mini-app-design.md §5).

import frappe

STAGE_KEYS = ["qabul", "chiqdi", "omborda", "ortildi", "hujjatlar", "yolda", "yetkazildi"]

# Kabinetdagi bosqichlar (har birida sana): 0 — Order qabul qilindi (Order sanasi), keyin
# zavoddan chiqish, omborga kelish, KZ furaga ortish, hujjatlar, KZ yo'li, yetib borish.
STAGE_LABELS = {
	"uz": [
		"Order qabul qilindi",
		"Zavoddan chiqdi",
		"Omborga keldi",
		"KZ furaga ortildi",
		"Hujjatlar rasmiylashtirilmoqda",
		"Yo'lda (KZ)",
		"Yetib bordi va qabul qilindi",
	],
	"ru": [
		"Заказ принят",
		"Выехал с завода",
		"Прибыл на склад",
		"Загружен в фуру KZ",
		"Оформление документов",
		"В пути (KZ)",
		"Доставлен и принят",
	],
	"en": [
		"Order accepted",
		"Left the factory",
		"Arrived at the warehouse",
		"Loaded onto the KZ truck",
		"Documents in progress",
		"On the way (KZ)",
		"Delivered and accepted",
	],
}

_STATUS_STAGE = {
	"Внутринний фура": 1,
	"Подготовка фура КЗ": 1,
	"Таможния склад": 2,
	"Товар погружен КЗ": 3,
	"Перегруз данный": 4,
	"Ожидания документа Клиент": 4,
	"Документация ED CO для клиента": 4,
	"Транзитний оформеления": 4,
	"Документы проверены": 4,
	"В пути к доставке": 5,
	"Таможенный процесс": 5,
	"Клиент получил": 6,
}


def customer_stage(status, departed):
	"""Mijoz bosqichi (0–6). Fura hali zavoddan chiqmagan "Внутринний фура" — 0 (Order qabul qilindi)."""
	if status == "Внутринний фура" and not departed:
		return 0
	return _STATUS_STAGE.get(status, 1)


def departed(order_detail_doc):
	"""Biror fura qatorida fakt chiqish sanasi bor."""
	return any(row.fakt_chiqish_sanasi for row in order_detail_doc.get("furalar") or [])


def awaiting_pekin_invoice(orders):
	"""Mijozdan pekin invoice kutilayotgan Logistic Documentation'lar: peregruz hujjati
	mijozga yuborilgan, invoice hali yuklanmagan."""
	if not orders:
		return []
	legacy = frappe.get_all(
		"Logistic Documentation",
		filters={"order": ["in", orders], "peregruz_sent": 1, "pekin_invoice": ["is", "not set"], "qatorli": 0},
		fields=["name", "order", "kz_truck"],
		order_by="creation desc",
	)
	# Qatorli LD (2026-12-03): har zavod qatori — peregruzi jo'natilgan, invoice'i yo'q.
	rows = frappe.db.sql(
		"""select ld.name, r.name as `row`, ld.`order`, ld.kz_truck, r.zavod, r.pekin_raqami, r.ichki_deklaratsiya, r.peregruz
		from `tabLD CO Zavod` r inner join `tabLogistic Documentation` ld on ld.name = r.parent and r.parenttype = 'Logistic Documentation'
		where ld.qatorli = 1 and ld.`order` in %(orders)s and r.peregruz_sent = 1 and ifnull(r.invoice, '') = ''
			and ld.status not in ('Tranzitniy oformleniya qilinyapti', 'Yakunlandi')
		order by ld.creation desc, r.idx asc""",
		{"orders": tuple(orders)},
		as_dict=True,
	)
	from logistika.erp_for_logistics.ld_qatorlar import row_label

	# Furaga ortilmagan (ro'yxatdan chiqqan) qator — so'ralmaydi (2026-12-04).
	from logistika.erp_for_logistics import ld_qatorlar

	active = {}
	for ld_name in {r.name for r in rows}:
		active[ld_name] = ld_qatorlar.active_names(frappe.get_doc("Logistic Documentation", ld_name))
	rows = [r for r in rows if r.ichki_deklaratsiya in active[r.name]]
	# Umumiy peregruz — bitta so'rov (invoice o'sha peregruzli hamma qatorga tushadi).
	grouped = {}
	for r in rows:
		label = row_label(r.zavod, r.pekin_raqami, r.ichki_deklaratsiya)
		key = (r.name, r.peregruz or r.row)
		if key in grouped:
			grouped[key]["label"] += f", {label}"
			continue
		r["label"] = label
		r.pop("peregruz", None)
		grouped[key] = r
	return [frappe._dict(r, row=None) for r in legacy] + list(grouped.values())
