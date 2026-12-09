# Copyright (c) 2026, sardorbek qamchibekov and contributors
# For license information, please see license.txt

# Passkey (WebAuthn — iPhone'da Face ID, Android'da barmoq izi/yuz) — omborchi kirishi uchun
# (2026-11-29). Kutubxonasiz: ro'yxatda `attestation: "none"` va brauzerning
# `getPublicKey()` (SPKI DER) dan ochiq kalit olinadi — CBOR kerak emas; tasdiqlashda
# `cryptography` bilan imzo, challenge (bir martalik), origin, rpId xeshi, UP/UV bayroqlari va
# hisoblagich tekshiriladi.

import base64
import hashlib
import json
import os
import struct
from urllib.parse import urlparse

import frappe
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec, padding
from frappe import _
from frappe.utils import now_datetime

DOCTYPE = "Omborchi Passkey"
# Face ID'siz telefon (2026-12-09, ombor_kirish.device_login): shu doctype'da, WebAuthn kaliti emas —
# Face ID yo'li ularni ko'rmaydi.
KALIT = "Telefon kaliti"
CHALLENGE_TTL = 300
ALGS = (-7, -257)  # ES256, RS256
FLAG_UP, FLAG_UV = 0x01, 0x04


def b64e(data: bytes) -> str:
	return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def b64d(text: str) -> bytes:
	text = text or ""
	return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def rp():
	"""(rp_id, origin). So'rov bo'lsa — brauzer ko'rgan Host'dan (proksi orqasida X-Forwarded-Proto
	noto'g'ri bo'lsa ham hamma bloklanib qolmasin): origin doim https (localhost — http)."""
	host = ""
	if getattr(frappe.local, "request", None):
		host = (frappe.get_request_header("Host") or "").strip()
	if not host:
		host = urlparse(frappe.utils.get_url()).netloc
	hostname = host.split(":")[0].lower()
	if hostname in ("localhost", "127.0.0.1"):
		return hostname, f"http://{host}"
	return hostname, f"https://{host}"


def _fail(reason):
	frappe.throw(_("Face ID tasdiqlanmadi: {0}").format(reason), frappe.ValidationError)


def _challenge_key(user, purpose, scope):
	return frappe.cache().make_key(f"passkey:{user}:{scope or user}:{purpose}")


def _new_challenge(user, purpose, scope=None):
	challenge = b64e(os.urandom(32))
	frappe.cache().set(_challenge_key(user, purpose, scope), challenge, ex=CHALLENGE_TTL)
	return challenge


def _take_challenge(user, purpose, scope=None):
	"""Bir martalik: olish va o'chirish bitta tranzaksiyada (parallel so'rovlar ikkalasi o'tmasin)."""
	key = _challenge_key(user, purpose, scope)
	pipe = frappe.cache().pipeline()
	pipe.get(key)
	pipe.delete(key)
	value = pipe.execute()[0]
	return value.decode() if isinstance(value, bytes) else value


def _check_client_data(raw, kind, expected_challenge):
	try:
		data = json.loads(raw)
	except Exception:
		_fail("clientData")
	if data.get("type") != kind:
		_fail("type")
	if not expected_challenge or data.get("challenge") != expected_challenge:
		_fail(_("eskirgan so'rov — qaytadan urinib ko'ring"))
	if data.get("origin") != rp()[1]:
		_fail("origin")


def _parse_auth_data(auth_data):
	if len(auth_data) < 37:
		_fail("authenticatorData")
	rp_hash, flags, count = auth_data[:32], auth_data[32], struct.unpack(">I", auth_data[33:37])[0]
	if rp_hash != hashlib.sha256(rp()[0].encode()).digest():
		_fail("rpId")
	if not flags & FLAG_UP or not flags & FLAG_UV:
		_fail(_("Face ID / barmoq izi talab qilinadi"))
	return count


def _credentials(user):
	return frappe.get_all(DOCTYPE, filters={"user": user, "turi": ["!=", KALIT]}, fields=["name", "credential_id"])


# ---------------------------------------------------------------- ro'yxat (telefonni bog'lash) --


def registration_options(user, scope=None):
	return {
		"challenge": _new_challenge(user, "create", scope),
		"rp": {"name": "Litella", "id": rp()[0]},
		"user": {"id": b64e(hashlib.sha256(user.encode()).digest()[:16]), "name": user, "displayName": frappe.utils.get_fullname(user)},
		"pubKeyCredParams": [{"type": "public-key", "alg": alg} for alg in ALGS],
		"authenticatorSelection": {"authenticatorAttachment": "platform", "userVerification": "required", "residentKey": "preferred"},
		"excludeCredentials": [{"type": "public-key", "id": c.credential_id} for c in _credentials(user)],
		"attestation": "none",
		"timeout": 60000,
	}


def _parse_credential(credential):
	try:
		credential = frappe.parse_json(credential) if isinstance(credential, str) else credential
		if not isinstance(credential, dict) or not isinstance(credential.get("response"), dict):
			raise ValueError
		return credential, credential["response"]
	except Exception:
		_fail("credential")


def _b64(response, field):
	try:
		return b64d(response.get(field) or "")
	except Exception:
		_fail(field)


def verify_registration(user, credential, qurilma=None, scope=None, holat=None):
	credential, response = _parse_credential(credential)
	_check_client_data(_b64(response, "clientDataJSON"), "webauthn.create", _take_challenge(user, "create", scope))
	count = _parse_auth_data(_b64(response, "authenticatorData"))
	try:
		alg = int(response.get("publicKeyAlgorithm") or 0)
	except (TypeError, ValueError):
		alg = 0
	if alg not in ALGS:
		_fail("alg")
	public_key = response.get("publicKey")
	try:
		key = serialization.load_der_public_key(b64d(public_key))
	except Exception:
		_fail("publicKey")
	if (alg == -7) != isinstance(key, ec.EllipticCurvePublicKey):
		_fail("alg")
	cred_id = credential.get("id")
	if not isinstance(cred_id, str) or not cred_id or len(cred_id) > 500 or frappe.db.exists(DOCTYPE, {"credential_id": cred_id}):
		_fail("credential")
	return (
		frappe.get_doc(
			{
				"doctype": DOCTYPE,
				"user": user,
				"credential_id": cred_id,
				"public_key": public_key,
				"alg": alg,
				"sign_count": count,
				"qurilma": (qurilma or "")[:140],
				"holat": holat or "Tasdiqlangan",
			}
		)
		.insert(ignore_permissions=True)
		.name
	)


# ---------------------------------------------------------------- tasdiqlash ---------------------


def assertion_options(user, scope=None, only=None):
	creds = [c for c in _credentials(user) if only is None or c.name in only]
	return {
		"challenge": _new_challenge(user, "get", scope),
		"rpId": rp()[0],
		"allowCredentials": [{"type": "public-key", "id": c.credential_id} for c in creds],
		"userVerification": "required",
		"timeout": 60000,
	}


def verify_assertion(user, credential, scope=None):
	credential, response = _parse_credential(credential)
	challenge = _take_challenge(user, "get", scope)
	cred_id = credential.get("id")
	row = frappe.db.get_value(DOCTYPE, {"credential_id": cred_id, "user": user, "turi": ["!=", KALIT]}, ["name", "public_key", "alg", "sign_count"], as_dict=True) if isinstance(cred_id, str) else None
	if not row:
		_fail(_("bu telefon akkauntga bog'lanmagan"))
	client_raw = _b64(response, "clientDataJSON")
	_check_client_data(client_raw, "webauthn.get", challenge)
	auth_data = _b64(response, "authenticatorData")
	count = _parse_auth_data(auth_data)
	signed = auth_data + hashlib.sha256(client_raw).digest()
	signature = _b64(response, "signature")
	try:
		key = serialization.load_der_public_key(b64d(row.public_key))
		if isinstance(key, ec.EllipticCurvePublicKey):
			key.verify(signature, signed, ec.ECDSA(hashes.SHA256()))
		else:
			key.verify(signature, signed, padding.PKCS1v15(), hashes.SHA256())
	except (InvalidSignature, ValueError, TypeError):
		_fail("signature")
	# Hisoblagich: authenticator yuritsa — faqat o'sishi kerak (klonlangan kalit belgisi);
	# Apple kabi doim 0 beradiganlar — tekshirilmaydi.
	if (count or row.sign_count) and count <= int(row.sign_count or 0):
		_fail("counter")
	frappe.db.set_value(DOCTYPE, row.name, {"sign_count": count, "oxirgi_ishlatilgan": now_datetime()}, update_modified=False)
	return row.name
