# Copyright (c) 2026, sardorbek qamchibekov and contributors
# For license information, please see license.txt

# Desk boot: xarita fon manbai (public/js/xarita_sozlama.js frappe.utils.map_defaults'ni
# shu bilan almashtiradi — Order'dagi "Yetkazish nuqtasi" va boshqa xarita maydonlari).


def extend_bootinfo(bootinfo):
	from logistika.mini_app.xarita import map_tiles

	bootinfo.logistika_map = {**map_tiles(), "center": [41.31, 69.28], "zoom": 6}
	# Omborchi kirishi tasdiqlanmagan bo'lsa — desk /ombor-kirish'ga yo'naltiradi.
	from logistika.erp_for_logistics.ombor_kirish import boot

	boot(bootinfo)
	# Rol cheklovlari (2026-12-08): Order yopiq, Order Detail'da faqat "Umumiy", pekin list tugmasi.
	from logistika.erp_for_logistics.rol_cheklov import flags

	bootinfo.logistika_rol = flags()
	# JK Kassa (2026-12-14): shu roldagi xodimga Kassa formasidagi cheklov.
	from logistika.erp_for_logistics.jk_kassa import cheklov

	bootinfo.jk_kassa = cheklov()
