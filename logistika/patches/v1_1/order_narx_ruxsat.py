# 2026-12-06: Order narxi permlevel 1'ga o'tadi (docs/superpowers/specs/2026-12-06-kz-transit-pul-ajratish-design.md).
# Prod'da Order'ning Custom DocPerm'i bor va unda pl1 qatori yo'q. after_migrate'gacha kutilsa, migrate
# oralig'ida Zakaz oluvchi saqlagan Order'ning narxlari jimgina tiklanib (o'chib) ketadi — shuning uchun
# ruxsat qatorlari model sinxronidan OLDIN qo'shiladi (pre_model_sync). Mavjud qatorlarga tegilmaydi.

from logistika.erp_for_logistics import ruxsatlar


def execute():
	ruxsatlar.apply_levels()
