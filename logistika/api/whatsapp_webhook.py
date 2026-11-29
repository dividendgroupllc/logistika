# Copyright (c) 2026, sardorbek qamchibekov and contributors
# For license information, please see license.txt

# WhatsApp bot webhook (Meta): mijoz botga yozadi ("start") — yuboruvchi raqami ERP Contact
# telefonlari bilan solishtiriladi (Telegram'dagi qoida), topilsa web kabinetga kirish
# ochiladi ("Kabinet Foydalanuvchi", whatsapp_ulangan).

import hashlib
import hmac
import json
import re

import frappe
from frappe.utils import now_datetime
from frappe.utils.password import get_decrypted_password

from logistika.api.telegram_webhook import _find_contact_by_phone, _normalize_phone
from logistika.whatsapp import client as wa


def _secret(field):
	return get_decrypted_password("WhatsApp Settings", "WhatsApp Settings", field, raise_exception=False) or ""


def verify_subscription(mode, token, challenge):
	if mode == "subscribe" and token and hmac.compare_digest(token, _secret("verify_token")):
		return challenge
	raise frappe.PermissionError("verify token noto'g'ri")


def signature_ok(body: bytes, header: str) -> bool:
	secret = _secret("app_secret")
	if not secret or not header or not header.startswith("sha256="):
		return False
	expected = hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
	return hmac.compare_digest(expected, header[7:])


# Ma'lumotni o'chirish so'rovi (/privacy#delete, 2026-11-29) — uch tilda; apostrof va
# tinish belgilari e'tiborsiz.
DELETE_PHRASES = ("delete my data", "удалить мои данные", "malumotimni ochiring")


def _plain(text):
	text = re.sub(r"['’ʻ`]", "", (text or "").lower())
	return re.sub(r"[^\w ]+", " ", text).strip()


def is_deletion_request(text):
	plain = _plain(text)
	return any(phrase in plain for phrase in DELETE_PHRASES)


def _notify_deletion(phone, contact):
	"""Adminlarga (System Manager) ToDo — 30 kun ichida bajariladi."""
	admins = [
		u for u in frappe.get_all("Has Role", filters={"role": "System Manager", "parenttype": "User"}, pluck="parent", distinct=True)
		if u not in ("Administrator", "Guest") and frappe.db.get_value("User", u, "enabled")
	] or ["Administrator"]
	for user in admins:
		frappe.get_doc(
			{
				"doctype": "ToDo",
				"allocated_to": user,
				"priority": "High",
				"date": frappe.utils.add_days(frappe.utils.today(), 30),
				"description": f"WhatsApp: +{phone} ma'lumotlarini o'chirishni so'radi (/privacy#delete). Contact: {contact or '—'}",
				"reference_type": "Contact" if contact else None,
				"reference_name": contact,
			}
		).insert(ignore_permissions=True)


def handle_deletion_request(sender):
	phone = _normalize_phone(sender)
	_notify_deletion(phone or sender, _find_contact_by_phone(phone) if phone else None)
	wa.send_text(
		sender,
		"Your data deletion request has been received. We will delete your data within 30 days and confirm.\n"
		"Запрос на удаление данных получен. Мы удалим данные в течение 30 дней и подтвердим.\n"
		"Ma'lumotlaringizni o'chirish so'rovi qabul qilindi. 30 kun ichida o'chirib, tasdiqlaymiz.",
	)


def handle_payload(payload):
	for entry in payload.get("entry") or []:
		for change in entry.get("changes") or []:
			for message in (change.get("value") or {}).get("messages") or []:
				if not message.get("from"):
					continue
				if is_deletion_request((message.get("text") or {}).get("body")):
					handle_deletion_request(message["from"])
				else:
					handle_incoming(message["from"])


def handle_incoming(sender):
	phone = _normalize_phone(sender)
	contact = _find_contact_by_phone(phone) if phone else None
	s = wa.settings()
	if not contact:
		wa.send_text(sender, "Your number was not found among Litella customers. Please contact your manager.\n"
			"Ваш номер не найден среди клиентов Litella. Обратитесь к менеджеру.\n"
			"Raqamingiz Litella mijozlari ro'yxatida topilmadi. Menejeringizga murojaat qiling.")
		return None
	name = frappe.db.get_value("Kabinet Foydalanuvchi", {"telefon": phone})
	doc = frappe.get_doc("Kabinet Foydalanuvchi", name) if name else frappe.new_doc("Kabinet Foydalanuvchi")
	# Har kiruvchi xabar — 24 soatlik "xizmat oynasi" ochiladi (kod shu oynada oddiy matn bilan boradi).
	doc.update({"telefon": phone, "contact": contact, "whatsapp_ulangan": 1, "oxirgi_xabar": now_datetime()})
	if not doc.ulangan_vaqt:
		doc.ulangan_vaqt = now_datetime()
	doc.save(ignore_permissions=True)
	wa.send_text(sender, f"Your number is confirmed. Customer cabinet: {s.url}\n"
		f"Номер подтверждён. Вход в кабинет: {s.url}\n"
		f"Raqamingiz tasdiqlandi. Kabinetga kirish: {s.url}")
	return doc.name


@frappe.whitelist(allow_guest=True, methods=["GET", "POST"])
def webhook():
	request = frappe.request
	if request.method == "GET":
		args = frappe.form_dict
		from werkzeug.wrappers import Response

		challenge = verify_subscription(args.get("hub.mode"), args.get("hub.verify_token"), args.get("hub.challenge"))
		return Response(challenge, mimetype="text/plain")
	body = request.get_data() or b""
	if not signature_ok(body, request.headers.get("X-Hub-Signature-256")):
		raise frappe.PermissionError("imzo noto'g'ri")
	try:
		handle_payload(json.loads(body or b"{}"))
	except Exception:
		frappe.log_error(title="WhatsApp webhook xatosi")
	return "ok"
