import frappe
from frappe.utils import nowtime, today

from logistika.erp_for_logistics import traccar_client


def daily_gps_update_kz():
	"""Kuniga 1 marta — hali yetib bormagan (Fakt yetib borgan sana bo'sh) har bir
	KZ Transit hujjati uchun bugungi qatorni ta'minlaydi, GPS orqali manzilni
	yangilashga harakat qiladi, VA agar bugungi qator hali mijozga yuborilmagan
	bo'lsa (yuborilgan=0) va manzili bo'lsa — avtomatik ravishda bir marta yuboradi.

	Bir kunda ikki marta yuborilmasligi `row.yuborilgan` bayrog'i bilan
	kafolatlanadi: cron kuniga bir marta ishga tushadi va bugungi qator uchun
	yuborilgach shu bayroq darhol 1 bo'lib qoladi, keyingi (agar bo'lsa) chaqiruv
	buni ko'rib hech narsa qilmaydi."""
	if not all(traccar_client.get_credentials()):
		frappe.log_error(
			title="Kunlik KZ GPS yangilash: Traccar sozlanmagan",
			message="Traccar Settings'da manzil/login/parol kiritilmagan — kunlik yangilash o'tkazib yuborildi.",
		)
		return

	names = frappe.get_all(
		"KZ Transit",
		filters={"fakt_yetib_borgan": ["is", "not set"], "holati": "Yo'lda"},
		pluck="name",
	)
	for name in names:
		try:
			refresh_gps_for_kz_transit(name)
			_auto_send_today_if_needed(name)
		except Exception:
			frappe.log_error(title=f"Kunlik KZ GPS yangilash xato: {name}")


def _auto_send_today_if_needed(kz_transit_name):
	doc = frappe.get_doc("KZ Transit", kz_transit_name)
	row = _find_row_by_date(doc, today())
	if not row or row.yuborilgan or not row.joylashuv:
		return
	_send_row_to_client(doc, row)


@frappe.whitelist()
def refresh_gps_for_kz_transit(kz_transit_name):
	"""Kunlik avtomatik ish uchun — bugungi qatorni ta'minlaydi (yo'q bo'lsa yaratadi)
	va uni joriy GPS bilan yangilashga harakat qiladi."""
	frappe.get_doc("KZ Transit", kz_transit_name).check_permission("write")
	return refresh_today(kz_transit_name)


def refresh_today(kz_transit_name):
	"""Huquq tekshiruvisiz (chaqiruvchi tekshiradi): KZ Truck Loading'dan "Yo'lga chiqdi" — omborchi
	KZ Transit'ni tahrirlamaydi, lekin jo'nashda joylashuv darhol olinadi (2026-12-12)."""
	doc = frappe.get_doc("KZ Transit", kz_transit_name)
	today_str = today()
	row = _find_row_by_date(doc, today_str)
	if not row:
		row = doc.append("slijeniya", {"sana": today_str})
	doc.flags.ignore_permissions = True
	return _refresh_row_with_fresh_position(doc, row)


@frappe.whitelist()
def write_location(kz_transit_name, joylashuv, send=0):
	"""Mening ishim → Yo'ldagi KZ furalar → "✍ Joylashuv" (2026-12-12): haydovchidan bilingan joyni qo'lda
	yozish — bugungi slijeniya qatori (bo'lmasa qo'shiladi); send=1 bo'lsa mijozga ham yuboriladi."""
	from frappe.utils import cint

	doc = frappe.get_doc("KZ Transit", kz_transit_name)
	doc.check_permission("write")
	joylashuv = (joylashuv or "").strip()
	if not joylashuv:
		frappe.throw(frappe._("Joylashuvni yozing"))
	row = _find_row_by_date(doc, today()) or doc.append("slijeniya", {"sana": today()})
	row.vaqt = nowtime()
	row.joylashuv = joylashuv
	row.tasdiqlangan = 0
	row.latitude = row.longitude = 0
	doc.save()
	if cint(send):
		send_row(doc.name, row.name)
	return row.name


@frappe.whitelist()
def refresh_row(kz_transit_name, row_name):
	""""Obnovit" tugmasi (har bir qatorda) — o'sha qatorni joriy GPS bilan qayta yozadi.
	Muvaffaqiyatli bo'lsa qator "Saqlangan" deb belgilanadi va tugma qayta chiqmaydi."""
	doc = frappe.get_doc("KZ Transit", kz_transit_name)
	doc.check_permission("write")
	row = _find_row_by_name(doc, row_name)
	if not row:
		frappe.throw("Qator topilmadi")
	return _refresh_row_with_fresh_position(doc, row)


@frappe.whitelist()
def send_row(kz_transit_name, row_name):
	""""Send" tugmasi (har bir qatorda) — shu qatordagi sana/vaqt/manzilni hujjatga
	bog'langan Order'ning mijoziga Telegram orqali yuboradi. Manzil GPS orqali
	tasdiqlangan ("Obnovit" bosilgan) yoki xodim tomonidan qo'lda yozilgan bo'lishi
	mumkin — ikkalasi ham qabul qilinadi, faqat manzilning o'zi bo'lishi shart."""
	from logistika.erp_for_logistics import telegram_jobs

	doc = frappe.get_doc("KZ Transit", kz_transit_name)
	doc.check_permission("write")
	row = _find_row_by_name(doc, row_name)
	if not row:
		frappe.throw("Qator topilmadi")
	if not row.joylashuv:
		frappe.throw(
			"Bu qatorda manzil yo'q — avval \"Obnovit\" tugmasi bilan GPS orqali oling "
			"yoki manzilni qo'lda yozib kiriting"
		)
	telegram_jobs.enqueue(
		"logistika.erp_for_logistics.kz_gps_tracking.deliver_row",
		frappe._("KZ joylashuv"),
		"KZ Transit",
		doc.name,
		kz_transit_name=doc.name,
		row_name=row_name,
	)
	return {"queued": 1}


def deliver_row(kz_transit_name, row_name):
	doc = frappe.get_doc("KZ Transit", kz_transit_name)
	row = _find_row_by_name(doc, row_name)
	if not row or not row.joylashuv:
		return 0
	return _send_row_to_client(doc, row)


def _send_row_to_client(doc, row):
	"""`send_row` (qo'lda) va kunlik avtomatik yuborish IKKALASI ham shu funksiyani
	chaqiradi — Telegram'ga yuborish mantig'i bitta joyda."""
	from logistika.telegram.i18n import chat_language
	from logistika.telegram.messages import KZ_SHIPMENT_UPDATE, render, short_when
	from logistika.erp_for_logistics.ld_telegram import get_order_chat_ids
	from logistika.telegram.keyboards import open_button, route
	from logistika.telegram.sender import send_location, send_message

	if not doc.order:
		frappe.throw("Hujjatda Order ko'rsatilmagan")
	if not frappe.db.exists("Order", doc.order):
		frappe.throw(f'"{doc.order}" nomli Order topilmadi — havola eskirgan yoki o\'chirilgan bo\'lishi mumkin.')

	order = frappe.db.get_value("Order", doc.order, ["brand", "kliyent"], as_dict=True)
	if not order.kliyent:
		frappe.throw("Bu Order'da mijoz (Kliyent) ko'rsatilmagan")

	chat_ids = get_order_chat_ids(doc.order)

	sent = 0
	if chat_ids:
		values = dict(
			order=doc.order,
			sana_vaqt=short_when(row.sana, row.vaqt),
			address=row.joylashuv or "",
			kz_fura=doc.kz_truck or "-",
		)
		for chat_id in chat_ids:
			if send_message(
				chat_id,
				render(KZ_SHIPMENT_UPDATE, chat_language(chat_id), **values),
				reply_markup=open_button(chat_language(chat_id), route("buyurtma", doc.order)),
			):
				sent += 1
				if row.latitude and row.longitude:
					send_location(chat_id, row.latitude, row.longitude)

	if sent > 0:
		row.yuborilgan = 1
		doc.save(ignore_permissions=True)
		frappe.db.commit()

	return sent


def _refresh_row_with_fresh_position(doc, row) -> bool:
	traccar_url, traccar_api_user, traccar_api_password = traccar_client.get_credentials(required=True)

	# GPS qurilma shu Order + KZ fura Truck Dispatch'ida biriktiriladi (2026-11-24).
	device_id = frappe.db.get_value(
		"Truck Dispatch",
		{"order": doc.order, "mashina_raqami": doc.kz_truck, "gps_device_id": ["is", "set"]},
		"gps_device_id",
	)
	if not device_id:
		return _mark_offline(doc, row)

	auth = (traccar_api_user, traccar_api_password)
	position = traccar_client.find_device_position(traccar_url, auth, device_id.strip())
	if not position or not traccar_client.is_fresh(position):
		return _mark_offline(doc, row)

	address = traccar_client.reverse_geocode(traccar_url, auth, position["latitude"], position["longitude"])

	row.vaqt = nowtime()
	row.joylashuv = address
	row.latitude = position.get("latitude")
	row.longitude = position.get("longitude")
	row.tasdiqlangan = 1

	doc.gps_offline = 0
	doc.save(ignore_permissions=True)
	frappe.db.commit()
	return True


def _mark_offline(doc, row) -> bool:
	"""Urinish vaqtini yozib qo'yadi (haqiqatan urinilganini ko'rsatish uchun),
	lekin joylashuvni bo'sh qoldiradi — chunki GPS'dan hech narsa olinmadi."""
	row.vaqt = nowtime()
	doc.gps_offline = 1
	doc.save(ignore_permissions=True)
	frappe.db.commit()
	return False


def _find_row_by_date(doc, date_str):
	for existing_row in doc.slijeniya:
		if str(existing_row.sana) == date_str:
			return existing_row
	return None


def _find_row_by_name(doc, row_name):
	for existing_row in doc.slijeniya:
		if existing_row.name == row_name:
			return existing_row
	return None
