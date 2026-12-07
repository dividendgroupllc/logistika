"""Web Telegram (web.telegram.org) Mini App'ni iframe ichida ochadi. Prod nginx barcha javoblarga
`X-Frame-Options: SAMEORIGIN` qo'yadi — shu sabab "Kabinet" brauzerdagi Telegram'da ochilmasdi
(2026-12-07). Mini App sahifasiga CSP `frame-ancestors` qo'shiladi: u bor bo'lsa brauzerlar
X-Frame-Options'ni e'tiborsiz qoldiradi (CSP Level 2). Faqat /tg — qolgan sahifalar o'zgarmaydi."""

MINI_APP_PATHS = ("/tg",)
FRAME_ANCESTORS = "frame-ancestors 'self' https://web.telegram.org"


def allow_telegram_web(response=None, request=None):
	path = (getattr(request, "path", "") or "").rstrip("/")
	if response is not None and path in MINI_APP_PATHS:
		response.headers["Content-Security-Policy"] = FRAME_ANCESTORS
