// "Logistika bosh sahifa" — 11 ta workspace bosh sahifasi (2026-12-14: bazadagi HTML blokdan
// ilova kodiga ko'chirildi, telefonga moslandi; spec docs/superpowers/specs/2026-12-14-bosh-sahifa-koddan-design.md).
// Workspace ochilganda joriy sahifaga shadow root ichida chiziladi — blok muhitining aynan o'zi:
// desk CSS + LX_STYLE + `root` ga logistika.bosh.run. Ma'lumot brauzerdan, har kim o'z ruxsati doirasida.
frappe.provide("logistika.bosh");

logistika.bosh.html = () => '<div class="lx-root"><div class="lx-empty">' + __("Yuklanmoqda…") + "</div></div>";

logistika.bosh.STYLE = `:host { display: block; }
.lx-root {
	--accent: #0f766e; --accent-soft: #ccfbf1; --dark: #111827;
	display: grid; grid-template-columns: 272px minmax(0, 1fr);
	min-height: calc(100vh - var(--navbar-height, 48px));
	color: var(--text-color); font-size: 14px; line-height: 1.4;
}
a { color: inherit; text-decoration: none; cursor: pointer; }
small { display: block; color: var(--text-muted); font-size: 12px; }
.lx-empty { color: var(--text-muted); padding: 32px; text-align: center; grid-column: 1 / -1; }

.lx-nav { position: sticky; top: var(--navbar-height, 48px); align-self: start; height: calc(100vh - var(--navbar-height, 48px)); overflow-y: auto;
	padding: 18px 12px 32px; border-right: 1px solid var(--border-color); background: var(--card-bg); box-sizing: border-box; }
.lx-brand { display: flex; align-items: center; gap: 10px; padding: 0 8px 16px; font-weight: 700; font-size: 15px; }
.lx-brand b { width: 30px; height: 30px; border-radius: 8px; display: grid; place-items: center; background: var(--dark); color: #fff; font-size: 16px; }
.lx-me { display: flex; align-items: center; gap: 10px; padding: 12px 8px 16px; margin-bottom: 6px; border-bottom: 1px solid var(--border-color); }
.lx-me b { display: block; }
.lx-avatar { width: 38px; height: 38px; flex: none; border-radius: 50%; overflow: hidden; display: grid; place-items: center; background: var(--accent-soft); color: var(--accent); font-weight: 700; font-size: 13px; }
.lx-avatar img { width: 100%; height: 100%; object-fit: cover; }
.lx-nav-group { padding: 4px 0; }
.lx-nav-cap { padding: 12px 10px 6px; font-size: 11px; font-weight: 700; letter-spacing: .06em; text-transform: uppercase; color: var(--text-muted); }
.lx-nav-item { display: flex; align-items: center; gap: 10px; padding: 8px 10px; border-radius: 10px; }
.lx-nav-item span { flex: 1; min-width: 0; line-height: 1.3; }
.lx-nav-item i { font-style: normal; width: 22px; text-align: center; flex: none; }
.lx-nav-item:hover:not(.on) { background: var(--subtle-fg); }
.lx-nav-item.on { background: var(--accent-soft); color: var(--accent); font-weight: 600; }
.lx-badge { font-style: normal; min-width: 22px; height: 22px; padding: 0 6px; box-sizing: border-box; border-radius: 11px; display: grid; place-items: center; font-size: 12px; font-weight: 700; background: var(--subtle-fg); color: var(--text-muted); }
.lx-badge.red { background: var(--bg-red); color: var(--red-600); }
.lx-badge.amber { background: var(--bg-orange); color: var(--orange-600); }
.lx-badge.blue { background: var(--bg-blue); color: var(--blue-600); }

.lx-main { padding: 28px 32px 48px; min-width: 0; display: flex; flex-direction: column; gap: 18px; }
.lx-head { display: flex; justify-content: space-between; align-items: flex-start; gap: 12px; flex-wrap: wrap; }
.lx-head h1 { margin: 0 0 4px; font-size: 26px; font-weight: 700; color: var(--text-color); }
.lx-head span { color: var(--text-muted); }
h4 { margin: 8px 0 -6px; font-size: 15px; font-weight: 700; color: var(--text-color); }

.lx-btn { display: inline-flex; align-items: center; justify-content: center; gap: 6px; padding: 9px 16px; border-radius: 10px; font-weight: 600; border: 1px solid transparent; white-space: nowrap; box-sizing: border-box; }
.lx-btn.accent { background: var(--accent); color: #fff; }
.lx-btn.dark { background: var(--dark); color: #fff; }
.lx-btn.accent:hover, .lx-btn.dark:hover { filter: brightness(1.2); }
.lx-btn.outline { background: var(--card-bg); border-color: var(--border-color); }
.lx-btn.outline:hover { border-color: var(--gray-500); }

.lx-alert { display: flex; align-items: center; gap: 16px; padding: 18px 20px; border-radius: 14px; border: 1px solid var(--red-200); background: var(--bg-red); }
.lx-alert.amber { border-color: var(--orange-200); background: var(--bg-orange); }
.lx-dot { width: 40px; height: 40px; flex: none; border-radius: 50%; display: grid; place-items: center; background: var(--red-500); color: #fff; font-weight: 800; font-size: 18px; }
.lx-alert.amber .lx-dot { background: var(--orange-500); }
.lx-alert-text { flex: 1; min-width: 0; }
.lx-alert-text b { display: block; font-size: 15px; }
.lx-alert .lx-chips { margin-top: 8px; }

.lx-grid { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 16px; }
.lx-card { background: var(--card-bg); border: 1px solid var(--border-color); border-radius: 14px; padding: 18px; box-sizing: border-box; }
.lx-doc { display: flex; flex-direction: column; gap: 14px; }
.lx-doc-head, .lx-report { display: flex; align-items: center; gap: 14px; }
.lx-doc-head b, .lx-report b { display: block; font-size: 16px; }
.lx-report:hover { border-color: var(--gray-500); }
.lx-icon { width: 44px; height: 44px; flex: none; border-radius: 12px; display: grid; place-items: center; font-size: 20px; background: var(--accent-soft); }
.lx-chips { display: flex; flex-wrap: wrap; gap: 8px; }
.lx-chip { display: inline-block; white-space: nowrap; padding: 4px 10px; border-radius: 999px; font-size: 13px; font-weight: 600; background: var(--subtle-fg); color: var(--text-color); }
.lx-chip.green { background: var(--bg-green); color: var(--green-700); }
.lx-chip.red { background: var(--bg-red); color: var(--red-600); box-shadow: inset 0 0 0 1px var(--red-200); }
.lx-chip.amber { background: var(--bg-orange); color: var(--orange-700); }
.lx-chip.blue { background: var(--bg-blue); color: var(--blue-700); }
.lx-btns { display: grid; grid-template-columns: 1fr 1fr; gap: 10px; margin-top: auto; }
.lx-btns.one { grid-template-columns: 1fr; }

@media (max-width: 1100px) { .lx-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); } }
@media (max-width: 760px) {
	.lx-root { grid-template-columns: 1fr; }
	.lx-nav { position: static; height: auto; border-right: 0; border-bottom: 1px solid var(--border-color); }
	.lx-main { padding: 20px 14px 40px; }
	.lx-grid { grid-template-columns: 1fr; }
	.lx-alert { flex-wrap: wrap; }
}
.lx-chip.lx-link{cursor:pointer;text-decoration:none;transition:filter .15s,box-shadow .15s}
.lx-chip.lx-link:hover{filter:brightness(.95);box-shadow:0 0 0 1px currentColor;text-decoration:none}

/* ---- Telefon (2026-12-14): chap menyu ☰ ostida, kartalar bitta ustun, katta tugmalar ---- */
.lx-mbar, .lx-ws-strip, .lx-scrim { display: none; }
@media (max-width: 767px) {
	.lx-root { display: block; min-height: 0; font-size: 15px; }
	.lx-mbar { display: flex; align-items: center; gap: 10px;
		padding: 8px 12px; background: var(--card-bg); border-bottom: 1px solid var(--border-color); }
	.lx-mbar b { flex: 1; min-width: 0; font-size: 16px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
	.lx-nav-toggle, .lx-refresh { width: 44px; height: 44px; flex: none; border: 1px solid var(--border-color); border-radius: 10px;
		background: var(--card-bg); color: var(--text-color); font-size: 20px; line-height: 1; cursor: pointer; }
	.lx-ws-strip { display: flex; gap: 8px; overflow-x: auto; padding: 10px 12px 4px; -webkit-overflow-scrolling: touch; scrollbar-width: none; }
	.lx-ws-strip::-webkit-scrollbar { display: none; }
	.lx-ws-strip .lx-nav-item { flex: none; padding: 8px 12px; border: 1px solid var(--border-color); border-radius: 999px; white-space: nowrap; background: var(--card-bg); }
	.lx-ws-strip .lx-nav-item span { flex: none; }
	.lx-nav { display: none; position: fixed; top: var(--navbar-height, 48px); left: 0; bottom: 0; z-index: 21; width: min(86vw, 320px); height: auto;
		border-right: 1px solid var(--border-color); border-bottom: 0; box-shadow: 0 8px 30px rgba(0, 0, 0, .18); }
	.lx-root.nav-open .lx-nav { display: block; }
	.lx-root.nav-open .lx-scrim { display: block; position: fixed; inset: var(--navbar-height, 48px) 0 0 0; z-index: 20; background: rgba(0, 0, 0, .35); }
	.lx-nav-item { padding: 12px 10px; }
	.lx-main { padding: 14px 12px 40px; }
	.lx-head { flex-direction: column; align-items: stretch; gap: 10px; }
	.lx-head h1 { font-size: 20px; }
	.lx-head .lx-btn { width: 100%; }
	.lx-grid { grid-template-columns: 1fr; gap: 12px; }
	.lx-alert { flex-wrap: wrap; }
	.lx-alert .lx-btn { width: 100%; }
	.lx-btn { min-height: 44px; display: inline-flex; align-items: center; justify-content: center; box-sizing: border-box; }
	.lx-chip { font-size: 13px; padding: 6px 10px; }
}
`;

/* Frappe v16 (2026-12-14): workspace 900px'ga cheklanadi — blokli oynalarda to'liq kenglik */
(function(){ if(document.getElementById("lgx-v16-wide")) return; const st=document.createElement("style"); st.id="lgx-v16-wide";
 st.textContent='[data-page-route="Workspaces"] .layout-main:has(.lx-host){max-width:none!important;margin-left:0!important;margin-right:0!important;padding:0 16px}';
 document.head.appendChild(st); })();
// "Logistika bosh sahifa" — avval bazadagi blok edi (2026-11-25, Akfa "Aripov bosh sahifa" uslubi).
// Bitta blok 9 ta workspace'da turadi: qaysi workspace ochilganini route'dan aniqlaydi va
// WS[...] dagi kartalarni chizadi. Ma'lumot brauzerdan frappe.db orqali olinadi — har bir
// xodim faqat o'z ruxsati doirasidagini ko'radi. `root_element` — blokning shadow root'i.
logistika.bosh.run = function (root) {
	const T = frappe.datetime.get_today();
	const T1 = frappe.datetime.add_days(T, 1);
	const NOT_DELIVERED = ["!=", "Клиент получил"];
	const LD_WORK = ["in", ["ED va CMR qilinyapti", "Hujjat yetishmaydi"]];
	const XEH = "Xitoy Eksport Hujjati";
	const XEP = "Xitoy Eksport Paketi";
	const LD = "Logistic Documentation";

	// ---------------------------------------------------------------- chip turlari ---
	// {n: "count", dt, filters, label: "Matn: {n}", tone, zero: "Nol bo'lsa matn", zero_tone}
	const draft = (dt) => ({ dt, filters: { docstatus: 0 }, label: __("Draft: {n} ta"), tone: "amber", zero: __("Draft yo'q") });
	const today = (dt) => ({ dt, filters: { creation: [">=", T] }, label: __("bugun {n} ta"), tone: "gray", zero_tone: "gray" });
	const cnt = (dt, filters, label, tone, zero, zero_tone, extra) => ({ dt, filters, label, tone, zero, zero_tone, extra: extra || {} });

	// ---------------------------------------------------------------- workspace'lar ---
	const WS = {
		"Order sozdat qilish": {
			title: __("Buyurtmalar"), role: __("Zakaz oluvchi"), icon: "📋",
			primary: [__("+ Yangi buyurtma"), ["Form", "Order", "new"]],
			alerts: [
				cnt("Order", { docstatus: 1, javob_kutilmoqda: 1 }, __("{n} ta mijoz javob kutmoqda"), "red", null, null, { text: __("Order chatlarida javobsiz xabar bor"), btn: __("Javob berish") }),
				cnt("Order", { docstatus: 1, yetkazish_sanasi: ["<", T] }, __("{n} ta buyurtmada yetkazish sanasi o'tgan"), "amber", null, null, { text: __("Mijozga holatni xabar qiling") })],
			cards: [
				{ dt: "Order", title: __("Buyurtmalar"), sub: __("Order · mijoz zayavkasi"), icon: "📋", chips: [draft("Order"), today("Order"), cnt("Order", { docstatus: 1 }, __("Faol: {n}"), "blue")] },
				{ dt: "Order", title: __("Mijoz chatlari"), sub: __("Telegram orqali yozishmalar"), icon: "💬", filters: { docstatus: 1, javob_kutilmoqda: 1 },
					chips: [cnt("Order", { docstatus: 1, javob_kutilmoqda: 1 }, __("Javobsiz: {n}"), "red", __("Hammasiga javob berilgan"))], badge: 0, second: [__("Ochish"), ["List", "Order", { docstatus: 1, javob_kutilmoqda: 1 }]] },
				{ dt: "Order Detail", title: __("Yuklar holati"), sub: __("Order Detail · bosqichlar"), icon: "🚛", new: false,
					chips: [cnt("Order Detail", { status: NOT_DELIVERED }, __("Yo'lda: {n} yuk"), "blue"), cnt("Order Detail", { status: "Клиент получил" }, __("Yetkazilgan: {n}"), "green")] },
				{ dt: "Customer", title: __("Mijozlar"), sub: "Customer", icon: "👤", chips: [cnt("Customer", { disabled: 0 }, __("{n} ta mijoz"), "gray")], second: [__("+ Qo'shish"), ["Form", "Customer", "new"]] }],
			reports: [["yuklar-kuzatuvi", __("Yuklar kuzatuvi"), __("Mijoz yuklari qayerda"), "📍"]],
		},

		"Ichki logistika": {
			title: __("Xitoy ichki logistikasi"), role: __("Xitoy Ichki Logistikasi"), icon: "🚛",
			primary: [__("+ Yangi Order Detail"), ["Form", "Order Detail", "new"]],
			ichki: true,
			cards: [
				{ dt: "Order Detail", filters: { status: "Внутринний фура" }, title: __("Furalar"), sub: __("Order Detail · Xitoy furalari"), icon: "🚛", chips: ["on_road", "untracked"], badge: "untracked" },
				{ dt: "Order", title: __("Buyurtmalar"), sub: __("Order · mijoz zayavkasi"), icon: "📋", chips: ["no_od", cnt("Order", { docstatus: 1 }, __("Faol: {n}"), "blue"), today("Order")], badge: "no_od" }],
			reports: [["ish-stoli", __("Mening ishim"), __("Menga tegishli ishlar"), "✅"]],
		},

		"Omborchi": {
			title: __("Ombor"), role: __("Omborchi"), icon: "🏬",
			primary: [__("+ Omborga qabul"), ["Form", "Warehouse Intake", "new"]],
			alert_users: ["omborchi5@gmail.com", "Administrator"],
			trucks: "ombor",
			alerts: [cnt("Warehouse Intake", { docstatus: 0 }, __("{n} ta qabul hujjati tugallanmagan"), "amber", null, null, { text: __("Warehouse Intake draft holatida — submit qiling") })],
			cards: [
				{ dt: "Warehouse Intake", title: __("Omborga qabul"), sub: __("Warehouse Intake · Xitoy furasi"), icon: "📥", chips: ["arriving", draft("Warehouse Intake")], badge: "arriving" },
				{ dt: "KZ Truck Loading", title: __("KZ furaga yuklash"), sub: "KZ Truck Loading", icon: "📤", chips: [draft("KZ Truck Loading"), today("KZ Truck Loading")] },
				{ dt: "Ombor Harakati", title: __("Ombor harakati"), sub: __("Kirim / chiqim jurnali"), icon: "🔄", new: false, chips: [today("Ombor Harakati")] },
				{ dt: "Egasiz Yuk", title: __("Egasiz yuk"), sub: __("Egasi noma'lum yuk · mijozni keyin belgilaydi"), icon: "❓", chips: [cnt("Egasiz Yuk", { holat: "Egasi aniqlanmagan" }, __("Egasi aniqlanmagan: {n}"), "amber", __("Hammasining egasi bor")), today("Egasiz Yuk")] }],
			reports: [["#Ombor Balance", __("Ombor balansi"), __("Order bo'yicha qoldiq"), "⚖️"], ["#Ombor Holati", __("Ombor holati"), __("Hisobot"), "📑"]],
		},

		"Quralay oyna": {
			title: __("KZ furalar va tranzit"), role: __("Tashqi logistika"), icon: "🌍",
			primary: [__("+ KZ fura puli"), ["Form", "KZ Reys Xarajati", "new"]],
			kzpul: true,
			alerts: [],
			cards: [
				{ dt: LD, title: __("Broker tasdiqlagan LD"), sub: __("Logistic Documentation · yakunlangan"), icon: "✅", filters: { status: "Yakunlandi" }, new: false,
					chips: [cnt(LD, { status: "Yakunlandi" }, __("Tasdiqlangan: {n}"), "green", __("Hali yo'q")), cnt(LD, { status: "Tranzitniy oformleniya qilinyapti" }, __("Tranzitda: {n}"), "blue", null, "gray")] },
				{ dt: "KZ Reys Xarajati", title: __("KZ fura puli"), sub: __("KZ Reys Xarajati · haydovchi va yo'l xarajati"), icon: "💵",
					chips: [today("KZ Reys Xarajati"), cnt("KZ Reys Xarajati", {}, __("Jami: {n}"), "gray")], badge: "kzpul" }],
			reports: [],
		},

		"Tashqi operator": {
			title: __("Tashqi operator"), role: __("KZ furalar · CMR / ED · kuzatuv"), icon: "🚚",
			primary: [__("+ KZ fura biriktirish"), ["Form", "Truck Dispatch", "new"]],
			kzop: true,
			ldcmr: true,
			alerts: [
				cnt(LD, { status: "Hujjat yetishmaydi" }, __("Broker {n} ta hujjatni qaytardi"), "red", null, null, { text: __("Hujjat yetishmaydi — to'ldirib qayta yuboring"), btn: __("Ochish") }),
				],
			cards: [
				{ dt: "Truck Dispatch", title: __("KZ fura biriktirish"), sub: __("Truck Dispatch · Qozog'iston furalari"), icon: "🚚",
					chips: ["kz_need", cnt("Truck Dispatch", {}, __("Jami: {n}"), "gray")], badge: "kz_need" },
				{ dt: LD, title: __("CMR va ED"), sub: __("Logistic Documentation · mening qadamim"), icon: "🗂️", filters: { status: ["in", ["Mijozdan invoice va pekin list kutilyapti", "ED va CMR qilinyapti", "Tranzitniy oformleniya qilinyapti"]] },
					chips: [cnt(LD, { status: "Mijozdan invoice va pekin list kutilyapti" }, __("Invoice kutilyapti: {n}"), "amber", null, "gray"), cnt(LD, { status: "ED va CMR qilinyapti" }, __("CMR qilinyapti: {n}"), "red", null, "gray"), cnt(LD, { status: "Tranzitniy oformleniya qilinyapti" }, __("Tranzitda: {n}"), "blue", null, "gray"), cnt(LD, { status: "Hujjat yetishmaydi" }, __("Qaytarildi: {n}"), "red", __("Qaytarilgan yo'q"))], badge: "ldcmr" },
				{ dt: "KZ Transit", title: __("KZ tranzit va kuzatuv"), sub: __("Yo'ldagi KZ furalar · kunlik slijeniya"), icon: "🛣️", filters: { holati: "Yo'lda" }, new: false,
					chips: [cnt("KZ Transit", { holati: "Yo'lda" }, __("Yo'lda: {n}"), "blue", __("Yo'lda yo'q")), "kz_untracked"], badge: "kz_untracked" }],
			reports: [["#Ombor Holati", __("Ombor holati"), __("Omborda qaysi tovar qancha"), "📦"], ["ish-stoli", __("Mening ishim"), __("Menga tegishli ishlar"), "✅"]],
			reports_title: "",
		},


		"Buxgalteriya": {
			title: __("Buxgalteriya"), role: __("Moliya"), icon: "💼",
			primary: [__("+ Kassa operatsiyasi"), ["Form", "Kassa", "new"]],
			alerts: [],
			cards: [
				{ dt: "Kassa", title: __("Kassa"), sub: __("Kassa operatsiyasi"), icon: "💵", chips: [draft("Kassa"), today("Kassa")] }],
			reports: [["#DDS", "DDS", __("Pul oqimi"), "📈"], ["#Akt Sverka", __("Akt sverka"), __("Kontragent bilan solishtirish"), "📄"], ["#Kontragent Otchet", __("Kontragent otchet"), __("Kontragentlar bo'yicha"), "📊"]],
		},

		"Ichki logistika bo'limi": {
			title: __("Xitoy eksport hujjati"), role: __("Ichki logistika bo'limi"), icon: "📑",
			primary: [__("Eksport paketlari"), ["List", XEP, {}]],
			xep: true,
			xep_todo: true,
			kzplan: true,
			ld_todo: true,
			pekin: true,
			sug: true,
			alerts: [cnt(XEH, { status: "Qo'shimcha hujjat kerak" }, __("Broker {n} ta hujjatni qaytardi"), "red", null, null, { text: __("Qo'shimcha hujjat kerak — tuzatib qayta yuboring"), btn: __("Ochish") })],
			cards: [
				{ dt: "Ichki Deklaratsiya", title: __("Pekin list yuklash"), sub: __("Ichki Deklaratsiya"), icon: "📦", chips: ["no_pekin", today("Ichki Deklaratsiya"), cnt("Ichki Deklaratsiya", {}, __("Jami: {n}"), "gray")], badge: "no_pekin" },
				{ dt: "Warehouse Intake", title: __("Omborga qabul"), sub: __("Warehouse Intake · omborga tushgan yuklar"), icon: "📥", new: false, chips: [draft("Warehouse Intake"), today("Warehouse Intake"), cnt("Warehouse Intake", { docstatus: 1 }, __("Jami: {n}"), "gray")] },
				{ dt: "KZ Ortish Rejasi", title: __("KZ ortish rejasi"), sub: __("Truck Dispatch'dan keyin, yuklashdan oldin"), icon: "🗒️", chips: ["kz_noplan", cnt("KZ Ortish Rejasi", { docstatus: 0 }, __("Qoralama: {n}"), "amber", __("Qoralama yo'q"))], badge: "kz_noplan" },
				{ dt: "KZ Truck Loading", title: __("KZ furaga yuklash"), sub: __("KZ Truck Loading · ortilgan yuklar"), icon: "📤", new: false, chips: [draft("KZ Truck Loading"), today("KZ Truck Loading"), cnt("KZ Truck Loading", { docstatus: 1 }, __("Jami: {n}"), "gray")] },
				{ dt: XEP, title: __("Xitoy eksport paketi"), sub: __("Qilinishi kerak · yuborilmagan, qaytarilgan, to'lovchi"), icon: "📑", names: "todo", new: false,
					chips: ["xep_draft", "xep_ret", "xep_pay"], badge: "xep_todo" },
				{ dt: LD, title: __("Peregruz danniy"), sub: __("Logistic Documentation · peregruz"), icon: "📨", filters: { status: "Peregruz qilinyapti" }, new: false,
					chips: [cnt(LD, { status: "Peregruz qilinyapti" }, __("Peregruz qilinyapti: {n}"), "red", __("Hammasi tayyor")), cnt(LD, { status: "ED va CMR qilinyapti" }, __("ED/CMR: {n}"), "amber", null, "gray")], badge: 0 },
				{ dt: "KZ Transit", title: __("KZ sug'urta hujjati"), sub: __("Ortilgan KZ furalar · faqat hujjat"), icon: "🛡️", filters: { holati: ["in", ["Jo'nashga tayyor", "Yo'lda"]], sugurta_hujjat: ["is", "not set"] }, new: false,
					chips: [cnt("KZ Transit", { holati: ["in", ["Jo'nashga tayyor", "Yo'lda"]], sugurta_hujjat: ["is", "not set"] }, __("Yuklanmagan: {n}"), "amber", __("Hammasi yuklangan"))], badge: 0 }],
			reports: [["ish-stoli", __("Mening ishim"), __("Menga tegishli ishlar"), "✅"]],
			reports_title: "",
		},

		"Broker": {
			title: __("Broker"), role: __("Xitoy eksport hujjatlari"), icon: "🛃",
			xep: true,
			xep_broker: true,
			alerts: [],
			cards: [
				{ dt: XEP, title: __("Ko'rib chiqish"), sub: __("Xitoy Eksport Paketi · Brokerda"), icon: "🛃", names: "brk", new: false, chips: ["xep_brk", "xep_retp"], badge: "xep_brk" },
				{ dt: "Xitoy Eksport Yopiq Fayl", title: __("Yopiq fayl"), sub: "Xitoy Eksport Yopiq Fayl", icon: "🗄️", chips: [today("Xitoy Eksport Yopiq Fayl"), cnt("Xitoy Eksport Yopiq Fayl", {}, __("Jami: {n}"), "gray")] },
				{ dt: XEP, title: __("Bajarilgan"), sub: __("To'lov / tasdiq / yakunlangan"), icon: "✅", names: "done", new: false, chips: ["xep_done"] }],
			reports: [],
		},

		"Tashqi broker": {
			title: __("Tashqi broker"), role: __("Tranzit rasmiylashtiruvi"), icon: "🛂",
			ldtb: true,
			alerts: [cnt(LD, { status: "Hujjat yetishmaydi" }, __("{n} ta LD'da hujjat yetishmaydi"), "amber", null, null, { text: __("Qaytarilgan — to'ldirilishini kuting"), btn: __("Ochish") })],
			cards: [
				{ dt: LD, title: __("Tranzit rasmiylashtiruvi"), sub: __("Logistic Documentation · mening navbatim"), icon: "🛂", filters: { status: "Tranzitniy oformleniya qilinyapti" }, new: false,
					chips: [cnt(LD, { status: "Tranzitniy oformleniya qilinyapti" }, __("Navbatda: {n}"), "red", __("Navbat bo'sh")), cnt(LD, { status: "Hujjat yetishmaydi" }, __("Qaytarilgan: {n}"), "amber", null, "gray")], badge: 0 },
				{ dt: LD, title: __("Yakunlangan LD"), sub: __("Tranzit hujjati yuklangan"), icon: "✅", filters: { status: "Yakunlandi" }, new: false,
					chips: [cnt(LD, { status: "Yakunlandi" }, __("Yakunlangan: {n}"), "green", __("Hali yo'q"))] },
				{ dt: "LD Yopiq Fayl", title: __("Yopiq fayl"), sub: "LD Yopiq Fayl", icon: "🗄️", chips: [today("LD Yopiq Fayl"), cnt("LD Yopiq Fayl", {}, __("Jami: {n}"), "gray")] }],
			reports: [["ish-stoli", __("Mening ishim"), __("Menga tegishli ishlar"), "✅"]],
			reports_title: "",
		},

		"Buxgalter yordamchisi": {
			title: __("Buxgalter yordamchisi"), role: __("Xarajatlar, kassa va kontragentlar"), icon: "🧾",
			primary: [__("+ Kassa operatsiyasi"), ["Form", "Kassa", "new"]],
			oxr: true,
			alerts: [],
			cards: [
				{ dt: "Warehouse Intake", title: __("Tushirish xarajati"), sub: __("Omborga qabul · yuk tushirish"), icon: "📥", filters: { docstatus: 1 }, new: false, chips: ["oxr_tush"], badge: "oxr_tush" },
				{ dt: "KZ Truck Loading", title: __("Ortish xarajati"), sub: __("KZ furaga ortish"), icon: "📤", filters: { docstatus: 1 }, new: false, chips: ["oxr_ort"], badge: "oxr_ort" },
				{ dt: "KZ Reys Xarajati", title: __("KZ reys xarajati"), sub: __("Haydovchi bilan kelishilgan summa"), icon: "🚛", filters: { haydovchi_summasi: 0, holati: ["in", ["Yo'lda", "Yakunlangan"]] }, new: false,
					chips: [cnt("KZ Reys Xarajati", { haydovchi_summasi: 0, holati: ["in", ["Yo'lda", "Yakunlangan"]] }, __("Kiritilmagan: {n}"), "amber", __("Hammasi kiritilgan"))], badge: 0 },
				{ dt: "Kassa", title: __("Kassa"), sub: __("Kassa operatsiyasi"), icon: "💵", chips: [draft("Kassa"), today("Kassa")] },
			],
			reports: [["#Order Tannarxi", __("Order tannarxi"), __("Order bo'yicha xarajat"), "💰"], ["#Kontragent Otchet", __("Kontragent otchet"), __("Kontragentlar bo'yicha qoldiq"), "📊"], ["#Akt Sverka", __("Akt sverka"), __("Kontragent bilan solishtirma"), "🤝"]],
		},
		"Ombor xarajatlari": {
			title: __("Ombor xarajatlari"), role: __("Tushirish va ortish xarajatlari"), icon: "💵",
			oxr: true,
			oxr_no_tush: true,
			alerts: [],
			cards: [
				{ dt: "KZ Truck Loading", title: __("Ortish xarajati"), sub: __("KZ furaga ortish"), icon: "📤", filters: { docstatus: 1 }, new: false, chips: ["oxr_ort", today("KZ Truck Loading")], badge: "oxr_ort" },
				{ dt: "Ombor Harakati", title: __("Ombor harakati"), sub: __("Kirim / chiqim jurnali"), icon: "🔄", new: false, chips: [today("Ombor Harakati")] },
			],
			reports: [["yuklar-kuzatuvi", __("Yuklar kuzatuvi"), __("Mijoz yuklari qayerda"), "📍"], ["ish-stoli", __("Mening ishim"), __("Menga tegishli ishlar"), "✅"]],
		},
	};

	// ---------------------------------------------------------------- yordamchilar ---
	const esc = (v) => frappe.utils.escape_html(v === null || v === undefined ? "" : String(v));
	const norm = (s) => String(s || "").toLowerCase().replace(/['ʻʼ`]/g, "").replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "");
	const route_attr = (route) => `data-route='${esc(JSON.stringify(route))}'`;
	const can = (dt, ptype) => (ptype === "create" ? frappe.model.can_create(dt) : frappe.model.can_read(dt));
	const WEEK = ["Yakshanba", "Dushanba", "Seshanba", "Chorshanba", "Payshanba", "Juma", "Shanba"];

	function current_ws() {
		const r = frappe.get_route();
		const key = norm(r[r.length - 1]);
		return Object.keys(WS).find((n) => norm(n) === key);
	}

	async function count(spec) {
		try {
			return await frappe.db.count(spec.dt, { filters: spec.filters || {} });
		} catch (e) {
			return null;
		}
	}

	function chip_from(spec, n) {
		if (n === null) return { label: spec.label.replace("{n}", "—"), tone: "gray" };
		if (!n && spec.zero) return { label: spec.zero, tone: spec.zero_tone || "green" };
		return { label: spec.label.replace("{n}", n), tone: n ? spec.tone : spec.zero_tone || spec.tone };
	}

	async function trucks(mode) {
		try {
			const rows = await frappe.db.get_list("Order Detail", {
				fields: ["name", "kliyent", "order", "ombor", "`tabOrder Detail Fura`.xitoy_mashina_nomeri as plate", "`tabOrder Detail Fura`.kelish_sanasi as kel", "`tabOrder Detail Fura`.omborga_korinsin as ok"],
				filters: [["Order Detail Fura", "fakt_kelish_sanasi", "is", "not set"], ["Order Detail Fura", "xitoy_mashina_nomeri", "is", "set"]],
				limit: 500,
			});
			const days = (r) => (r.kel ? frappe.datetime.get_day_diff(T, r.kel) : 0);
			const list = mode === "ombor" ? rows.filter((r) => r.ok) : rows;
			const wi = {};
			if (mode === "ombor" && list.length) {
				try {
					(await frappe.db.get_list("Warehouse Intake", { filters: { docstatus: 0, fura: ["in", list.map((r) => r.plate)] }, fields: ["name", "fura"], limit: 500 })).forEach((w) => { wi[w.fura] = w.name; });
				} catch (e) {}
			}
			return {
				all: list,
				ombor: mode === "ombor" ? list.map((r) => ({ ...r, days: days(r), wi: wi[r.plate] })).sort((a, b) => (a.kel || "9999") < (b.kel || "9999") ? -1 : (a.kel || "9999") > (b.kel || "9999") ? 1 : 0) : [],
				late: list.filter((r) => days(r) > 0).sort((a, b) => days(b) - days(a)).map((r) => ({ ...r, days: days(r) })),
				arriving: list.filter((r) => r.kel && r.kel <= T1),
			};
		} catch (e) {
			return { all: [], late: [], arriving: [], error: true };
		}
	}

	async function ichki() {
		try {
			const [dep, trk, orders, ods] = await Promise.all([
				frappe.db.get_list("Order Detail", { fields: ["name", "kliyent", "`tabOrder Detail Fura`.xitoy_mashina_nomeri as plate"], filters: [["Order Detail Fura", "fakt_chiqish_sanasi", "is", "set"], ["Order Detail Fura", "fakt_kelish_sanasi", "is", "not set"]], limit: 500 }),
				frappe.db.get_list("Order Detail", { fields: ["name", "`tabInternal Logistics Tracking`.fura as fura"], filters: [["Internal Logistics Tracking", "sana", "=", T]], limit: 2000 }),
				frappe.db.get_list("Order", { fields: ["name", "kliyent"], filters: { docstatus: 1 }, order_by: "creation desc", limit: 1000 }),
				frappe.db.get_list("Order Detail", { fields: ["order"], limit: 5000 }),
			]);
			const done = new Set(trk.map((r) => r.name + "|" + r.fura));
			const has = new Set(ods.map((o) => o.order));
			return { on_road: dep.length, missing: dep.filter((r) => !done.has(r.name + "|" + r.plate)), noOd: orders.filter((o) => !has.has(o.name)) };
		} catch (e) {
			return { on_road: 0, missing: [], noOd: [] };
		}
	}

	async function nopekin() {
		try {
			const rows = await frappe.db.get_list("Order Detail", { fields: ["name", "kliyent", "`tabOrder Detail Fura`.xitoy_mashina_nomeri as plate", "`tabOrder Detail Fura`.fakt_tonna as ft"], filters: [["Order Detail Fura", "fakt_kelish_sanasi", "is", "not set"], ["Order Detail Fura", "xitoy_mashina_nomeri", "is", "set"]], limit: 1000 });
			return { list: rows.filter((r) => !(flt(r.ft) > 0)) };
		} catch (e) {
			return { list: [], error: true };
		}
	}

	// Tashqi operator: omborda turgan, lekin KZ furaga biriktirilmagan Xitoy furalar va bugun
	// joylashuvi yozilmagan yo'ldagi KZ furalar.
	async function nosug() {
		try {
			const list = await frappe.db.get_list("KZ Transit", { fields: ["name", "order", "kz_truck"], filters: { holati: ["in", ["Jo'nashga tayyor", "Yo'lda"]], sugurta_hujjat: ["is", "not set"] }, order_by: "creation desc", limit: 500 });
			return { list };
		} catch (e) { return { list: [] }; }
	}

	async function kzop() {
		try {
			const [rows, tds, kzt] = await Promise.all([
				frappe.db.get_list("Order Detail", { fields: ["name", "order", "`tabOrder Detail Fura`.xitoy_mashina_nomeri as plate"], filters: [["Order Detail Fura", "fura_holati", "=", "Omborda"]], limit: 2000 }),
				frappe.db.get_list("Truck Dispatch", { fields: ["name", "order", "`tabTruck Dispatch Fura`.china_truck as plate"], limit: 2000 }),
				frappe.db.get_list("KZ Transit", { fields: ["name", "order", "kz_truck", "`tabKZ Route Point`.sana as sana", "`tabKZ Route Point`.joylashuv as joy"], filters: { holati: "Yo'lda" }, limit: 2000 }),
			]);
			const [kors, tdr] = await Promise.all([
				frappe.db.get_list("KZ Ortish Rejasi", { filters: { docstatus: ["<", 2], holat: ["in", ["Qoralama", "Reja"]], jami_tonna: [">", 0] }, fields: ["name", "order", "orderlar", "chiqish_joyi", "sana", "truck_dispatch", "jami_tonna"], order_by: "sana asc", limit: 500 }),
				frappe.db.get_list("Truck Dispatch", { filters: { ortish_rejasi: ["is", "set"] }, fields: ["ortish_rejasi"], limit: 2000 }),
			]);
			const has_td = new Set(tdr.map((x) => x.ortish_rejasi));
			const need = kors.filter((k) => !k.truck_dispatch && !has_td.has(k.name)).map((k) => ({ kor: k.name, order: k.order || (k.orderlar || "").split(/[\n,]/)[0].trim(), label: k.name + " · " + (k.order || k.orderlar || "") + (k.chiqish_joyi ? " · " + k.chiqish_joyi : "") }));
			const by = {};
			kzt.forEach((r) => {
				const o = by[r.name] || (by[r.name] = { name: r.name, order: r.order, kz_truck: r.kz_truck, ok: false });
				if (r.sana === T && (r.joy || "").trim()) o.ok = true;
			});
			return { need, untracked: Object.values(by).filter((o) => !o.ok) };
		} catch (e) {
			return { need: [], untracked: [], error: true };
		}
	}

	async function kzplan() {
		try {
			const [tds, plans, loads] = await Promise.all([
				frappe.db.get_list("Truck Dispatch", { fields: ["name", "order", "mashina_raqami", "tonna", "kub", "ortish_rejasi"], filters: [["mashina_raqami", "is", "set"]], order_by: "creation desc", limit: 1000 }),
				frappe.db.get_list("KZ Ortish Rejasi", { fields: ["truck_dispatch", "order", "orderlar", "kz_truck"], filters: [["docstatus", "!=", 2]], limit: 2000 }),
				frappe.db.get_list("KZ Truck Loading", { fields: ["order", "orderlar", "kz_truck"], filters: { docstatus: 1 }, limit: 2000 }),
			]);
			const orders = (r) => [r.order, ...String(r.orderlar || "").split(/[\n,]/)].map((x) => (x || "").trim()).filter(Boolean);
			const byTd = new Set(plans.map((p) => p.truck_dispatch).filter(Boolean));
			const byTruck = new Set();
			plans.forEach((p) => orders(p).forEach((o) => byTruck.add(o + "|" + p.kz_truck)));
			const loaded = new Set();
			loads.forEach((l) => orders(l).forEach((o) => loaded.add(o + "|" + l.kz_truck)));
			return { noplan: tds.filter((t) => !t.ortish_rejasi && !byTd.has(t.name) && !byTruck.has(t.order + "|" + t.mashina_raqami) && !loaded.has(t.order + "|" + t.mashina_raqami)) };
		} catch (e) {
			return { noplan: [], error: true };
		}
	}

	async function xep() {
		try {
			const rows = (await frappe.call({ method: "frappe.client.get_list", args: { doctype: "Xitoy Eksport Paketi Qator", parent: XEP, fields: ["parent", "status"], limit_page_length: 5000 } })).message || [];
			const by = {};
			rows.forEach((r) => { (by[r.parent] = by[r.parent] || []).push(r.status); });
			const draft = [], pay = [], brk = [], retp = [], done = []; let ret = 0;
			Object.entries(by).forEach(([p, st]) => {
				if (st.includes("Qoralama")) draft.push(p);
				if (st.includes("To'lovchi tanlanmoqda") || st.includes("To'lov kutilmoqda")) pay.push(p);
				if (st.includes("Brokerda")) brk.push(p);
				if (st.includes("Qo'shimcha hujjat kerak")) retp.push(p);
				if (st.length && st.every((x) => ["To'lovchi tanlanmoqda", "To'lov kutilmoqda", "Buxgalter tasdig'ida", "Yakunlandi", "Biz qilmaymiz"].includes(x))) done.push(p);
				ret += st.filter((x) => x === "Qo'shimcha hujjat kerak").length;
			});
			const todo = [...new Set([...draft, ...retp, ...pay])];
			let labels = {};
			const lp = [...new Set([...brk, ...todo])];
			if (lp.length) {
				const ps = (await frappe.call({ method: "frappe.client.get_list", args: { doctype: XEP, filters: { name: ["in", lp] }, fields: ["name", "order", "kz_truck"], limit_page_length: 500 } })).message || [];
				ps.forEach((x) => { labels[x.name] = (x.kz_truck || x.name) + " · " + (x.order || ""); });
			}
			return { draft, pay, ret, brk, retp, done, todo, labels };
		} catch (e) {
			return { draft: [], pay: [], ret: 0, error: true };
		}
	}

	async function oxr() {
		try {
			const since = frappe.datetime.add_days(T, -30);
			const out = {};
			for (const [key, dt, tf, truck] of [["tush", "Warehouse Intake", "tushirish_xarajatlari", "fura"], ["ort", "KZ Truck Loading", "yuklash_xarajatlari", "kz_truck"]]) {
				const docs = await frappe.db.get_list(dt, { fields: ["name", "sana", truck], filters: [["docstatus", "=", 1], ["sana", ">=", since]], order_by: "sana desc", limit: 500 });
				let has = new Set();
				if (docs.length) {
					const items = (await frappe.call({ method: "frappe.client.get_list", args: { doctype: "Ombor Xarajati Item", parent: dt, fields: ["parent"], filters: [["parentfield", "=", tf], ["summa", ">", 0], ["parent", "in", docs.map((d) => d.name)]], limit_page_length: 5000 } })).message || [];
					has = new Set(items.map((i) => i.parent));
				}
				out[key] = docs.filter((d) => !has.has(d.name)).map((d) => ({ name: d.name, fura: d[truck] || "", dt }));
			}
			return out;
		} catch (e) {
			return { tush: [], ort: [], error: true };
		}
	}

	async function rate() {
		try {
			const r = await frappe.db.get_list("Currency Exchange", { fields: ["date", "from_currency", "to_currency", "exchange_rate"], order_by: "date desc, creation desc", limit: 1 });
			if (!r.length) return { chip: { label: __("Kurs kiritilmagan"), tone: "red" }, old: true };
			const age = frappe.datetime.get_day_diff(T, r[0].date);
			return { chip: { label: `${r[0].from_currency}→${r[0].to_currency} ${flt(r[0].exchange_rate, 4)} · ${frappe.datetime.str_to_user(r[0].date)}`, tone: age > 3 ? "amber" : "green" }, old: age > 3, text: r[0].date };
		} catch (e) {
			return { chip: { label: "—", tone: "gray" }, old: false };
		}
	}

	async function kzpul() {
		try {
			const [tr, kx] = await Promise.all([
				frappe.db.get_list("KZ Transit", { fields: ["name", "kz_truck", "order", "sana"], order_by: "sana asc", limit: 1000 }),
				frappe.db.get_list("KZ Reys Xarajati", { fields: ["name", "kz_transit", "haydovchi_summasi"], limit: 2000 }),
			]);
			const by = {};
			kx.forEach((k) => { if (!by[k.kz_transit] || k.haydovchi_summasi) by[k.kz_transit] = k; });
			return tr.filter((t) => !by[t.name] || !by[t.name].haydovchi_summasi).map((t) => ({ ...t, krx: by[t.name] ? by[t.name].name : null }));
		} catch (e) {
			return [];
		}
	}

	async function ldcmr() {
		try {
			return await frappe.db.get_list(LD, { filters: { status: ["in", ["Mijozdan invoice va pekin list kutilyapti", "ED va CMR qilinyapti", "Tranzitniy oformleniya qilinyapti"]] }, fields: ["name", "order", "kz_truck", "status"], order_by: "sana asc", limit: 500 });
		} catch (e) {
			return [];
		}
	}

	async function ldtodo() {
		try {
			return await frappe.db.get_list(LD, { filters: { status: "Peregruz qilinyapti" }, fields: ["name", "order", "kz_truck"], order_by: "sana asc", limit: 500 });
		} catch (e) {
			return [];
		}
	}

	// ---------------------------------------------------------------- yig'ish ---------
	async function build(name) {
		const cfg = WS[name];
		const [t, rt, ik, kp, np, ko, sg, xp, ox, ldq, kzp, ldc] = await Promise.all([cfg.trucks ? trucks(cfg.trucks) : null, JSON.stringify(cfg).includes('"rate') ? rate() : null, cfg.ichki ? ichki() : null, cfg.kzplan ? kzplan() : null, cfg.pekin ? nopekin() : null, cfg.kzop ? kzop() : null, cfg.sug ? nosug() : null, cfg.xep ? xep() : null, cfg.oxr ? oxr() : null, cfg.ld_todo ? ldtodo() : null, cfg.kzpul ? kzpul() : null, cfg.ldcmr || cfg.ldtb ? ldcmr() : null]);

		const special = {
			ld_cmr: () => ((ldc || []).length ? { label: __("CMR kutmoqda: {0}", [ldc.length]), tone: "red" } : { label: __("Navbat bo'sh"), tone: "green" }),
			kz_need: () => (ko.need.length ? { label: __("TD yaratilmagan: {0}", [ko.need.length]), tone: "red" } : { label: __("Hammasi biriktirilgan"), tone: "green" }),
			kz_untracked: () => (ko.untracked.length ? { label: __("Kuzatilmagan: {0}", [ko.untracked.length]), tone: "amber" } : { label: __("Bugun hammasi kuzatilgan"), tone: "green" }),
			on_road: () => ({ label: __("Yo'lda: {0} fura", [t ? t.all.length : ik.on_road]), tone: "blue" }),
			late: () => (t.late.length ? { label: __("{0} ta kechikyapti", [t.late.length]), tone: "red" } : { label: __("Kechikish yo'q"), tone: "green" }),
			arriving: () => (t.arriving.length ? { label: __("Bugun-ertaga: {0} fura", [t.arriving.length]), tone: "blue" } : { label: __("Kutilayotgan yo'q"), tone: "green" }),
			rate: () => rt.chip,
			no_pekin: () => (np.list.length ? { label: __("Pekin listsiz fura: {0}", [np.list.length]), tone: "red" } : { label: __("Hammasida pekin list bor"), tone: "green" }),
			xep_brk: () => (xp.error ? { label: "—", tone: "gray" } : xp.brk.length ? { label: __("Navbat: {0} paket", [xp.brk.length]), tone: "red" } : { label: __("Navbat bo'sh"), tone: "green" }),
			xep_retp: () => (xp.error ? { label: "—", tone: "gray" } : { label: __("Qaytarilgan: {0}", [xp.retp.length]), tone: xp.retp.length ? "amber" : "gray" }),
			xep_done: () => (xp.error ? { label: "—", tone: "gray" } : { label: __("Bajarilgan: {0} paket", [xp.done.length]), tone: xp.done.length ? "green" : "gray" }),
			xep_draft: () => (xp.error ? { label: "—", tone: "gray" } : xp.draft.length ? { label: __("Yuborilmagan: {0} fura", [xp.draft.length]), tone: "amber" } : { label: __("Hammasi yuborilgan"), tone: "green" }),
			xep_ret: () => (xp.ret ? { label: __("Qaytarilgan: {0} hujjat", [xp.ret]), tone: "red" } : { label: __("Qaytarilgan yo'q"), tone: "green" }),
			xep_pay: () => (xp.pay.length ? { label: __("To'lovchi tanlash: {0}", [xp.pay.length]), tone: "amber" } : { label: __("To'lovchi tanlash: 0"), tone: "gray" }),
			oxr_tush: () => (ox.error ? { label: __("O'qish ruxsati yo'q"), tone: "gray" } : ox.tush.length ? { label: __("Xarajat kiritilmagan: {0}", [ox.tush.length]), tone: "amber" } : { label: __("Hammasi kiritilgan"), tone: "green" }),
			oxr_ort: () => (ox.error ? { label: __("O'qish ruxsati yo'q"), tone: "gray" } : ox.ort.length ? { label: __("Xarajat kiritilmagan: {0}", [ox.ort.length]), tone: "amber" } : { label: __("Hammasi kiritilgan"), tone: "green" }),
			kz_noplan: () => (kp.error ? { label: __("Truck Dispatch'ni o'qish ruxsati yo'q"), tone: "gray" } : kp.noplan.length ? { label: __("Rejasiz KZ fura: {0}", [kp.noplan.length]), tone: "red" } : { label: __("Hammasida reja bor"), tone: "green" }),
			untracked: () => (ik.missing.length ? { label: __("Kuzatilmagan: {0}", [ik.missing.length]), tone: "amber" } : { label: __("Bugun hammasi kuzatilgan"), tone: "green" }),
			no_od: () => (ik.noOd.length ? { label: __("Order Detail'siz: {0}", [ik.noOd.length]), tone: "red" } : { label: __("Hammasida Order Detail bor"), tone: "green" }),
		};

		const cards = await Promise.all(cfg.cards.filter((c) => can(c.dt)).map(async (c) => {
			const nums = await Promise.all(c.chips.map((s) => (typeof s === "string" ? null : count(s))));
			const chips = c.chips.map((s, i) => (typeof s === "string" ? special[s]() : chip_from(s, nums[i])));
			let badge = 0;
			let badge_tone = "";
			if (c.badge === "late") [badge, badge_tone] = [t.late.length, "red"];
			else if (c.badge === "arriving") [badge, badge_tone] = [t.arriving.length, "blue"];
			else if (c.badge === "untracked") [badge, badge_tone] = [ik.missing.length, "amber"];
			else if (c.badge === "no_od") [badge, badge_tone] = [ik.noOd.length, "red"];
			else if (c.badge === "kz_noplan") [badge, badge_tone] = [kp.noplan.length, "red"];
			else if (c.badge === "no_pekin") [badge, badge_tone] = [np.list.length, "red"];
			else if (c.badge === "kz_need") [badge, badge_tone] = [ko.need.length, "red"];
			else if (c.badge === "kz_untracked") [badge, badge_tone] = [ko.untracked.length, "amber"];
			else if (c.badge === "oxr_tush") [badge, badge_tone] = [ox.tush.length, "amber"];
			else if (c.badge === "oxr_ort") [badge, badge_tone] = [ox.ort.length, "amber"];
			else if (c.badge === "xep_draft") [badge, badge_tone] = [xp.draft.length, "amber"];
			else if (c.badge === "ldcmr") [badge, badge_tone] = [(ldc || []).filter((r) => r.status === "ED va CMR qilinyapti").length, "red"];
			else if (c.badge === "kzpul") [badge, badge_tone] = [(kzp || []).length, "red"];
			else if (c.badge === "xep_todo") [badge, badge_tone] = [(xp.todo || []).length, "amber"];
			else if (c.badge === "xep_brk") [badge, badge_tone] = [xp.brk.length, "red"];
			else if (typeof c.badge === "number") {
				badge = nums[c.badge] || 0;
				badge_tone = c.chips[c.badge].tone;
			}
			const list_filters = c.ldnames && ldc ? { name: ["in", ldc.length ? ldc.map((r) => r.name) : ["-"]] } : c.names && xp ? { name: ["in", (xp[c.names] || []).length ? xp[c.names] : ["-"]] } : c.filters || {};
			const buttons = [[__("Ro'yxat"), ["List", c.dt, list_filters], false]];
			if (c.second) buttons.push([c.second[0], c.second[1], true]);
			else if (c.new !== false && can(c.dt, "create")) buttons.push([__("+ Yangi"), ["Form", c.dt, "new"], true]);
			return { ...c, chips, badge, badge_tone, buttons };
		}));

		const alerts = [];
		if (np && np.list.length) alerts.push({ title: __("{0} ta furaga pekin list yuklanmagan", [np.list.length]), text: __("Order Detail'da fura bor, lekin Ichki Deklaratsiya (pekin list) kiritilmagan"), tone: "red", chips: np.list.slice(0, 5).map((r) => ({ label: r.plate + " · " + r.name, tone: "red", route: ["Form", "Order Detail", r.name] })), btn: __("+ Pekin list"), route: ["Form", "Ichki Deklaratsiya", "new"] });
		if (kp && kp.noplan.length) alerts.push({ title: __("{0} ta KZ furaga ortish rejasi tuzilmagan", [kp.noplan.length]), text: __("Truck Dispatch biriktirilgan — yuk chiqishidan oldin KZ ortish rejasini to'ldiring"), tone: "red", chips: kp.noplan.slice(0, 5).map((r) => ({ label: r.mashina_raqami + " · " + r.order, tone: "red", route: ["new", "KZ Ortish Rejasi", { kz_truck: r.mashina_raqami, order: r.order, truck_dispatch: r.name, kz_tonna: r.tonna || 0, kz_kub: r.kub || 0 }] })), btn: __("+ Ortish rejasi"), route: ["Form", "KZ Ortish Rejasi", "new"] });
		if (ko && ko.need.length) alerts.push({ title: __("{0} ta KZ ortish rejasiga Truck Dispatch yaratilmagan", [ko.need.length]), text: __("Ortish rejasi tuzilgan — rejani oching va KZ furani (Truck Dispatch) biriktiring"), tone: "red", chips: ko.need.slice(0, 10).map((r) => ({ label: r.label, tone: "red", route: ["new", "Truck Dispatch", { ortish_rejasi: r.kor, order: r.order }] })), btn: __("+ KZ fura biriktirish"), route: ["new", "Truck Dispatch", { ortish_rejasi: ko.need[0].kor, order: ko.need[0].order }] });
		if (ko && ko.untracked.length) alerts.push({ title: __("{0} ta KZ furada bugungi slijeniya kiritilmagan", [ko.untracked.length]), text: __("Yo'ldagi KZ fura joylashuvini KZ Transit → Kunlik slijeniya'ga yozing"), tone: "amber", chips: ko.untracked.slice(0, 6).map((r) => ({ label: r.kz_truck + " · " + r.order, tone: "amber", route: ["Form", "KZ Transit", r.name], focus: { dt: "KZ Transit", name: r.name } })), btn: __("Kiritish"), route: ["Form", "KZ Transit", ko.untracked[0].name], focus: { dt: "KZ Transit", name: ko.untracked[0].name } });
		if (cfg.xep_broker && xp && xp.brk && xp.brk.length) alerts.push({ title: __("{0} ta eksport paketi ko'rib chiqishni kutmoqda", [xp.brk.length]), text: __("Paketni oching — zavod qatorida «Eksport hujjatini yuklash» yoki «Qo'shimcha hujjat so'rash»"), tone: "red", chips: xp.brk.slice(0, 6).map((p) => ({ label: xp.labels[p] || p, tone: "red", route: ["Form", XEP, p] })), btn: __("Ro'yxat"), route: ["List", XEP, { name: ["in", xp.brk] }] });
		if (cfg.xep_todo && xp && xp.todo && xp.todo.length) alerts.push({ title: __("{0} ta Xitoy eksport paketida ish bor", [xp.todo.length]), text: __("Yuborilmagan, qaytarilgan yoki to'lovchisi tanlanmagan paketlar — oching va bajaring"), tone: "amber", chips: xp.todo.slice(0, 6).map((p) => ({ label: xp.labels[p] || p, tone: "amber", route: ["Form", XEP, p] })), btn: __("Ro'yxat"), route: ["List", XEP, { name: ["in", xp.todo] }] });
		if (ldq && ldq.length) alerts.push({ title: __("{0} ta peregruz danniy (LD) qoralama holatida", [ldq.length]), text: __("Logistic Documentation'ni oching va peregruz ma'lumotlarini to'ldiring"), tone: "red", chips: ldq.slice(0, 8).map((r) => ({ label: (r.kz_truck || r.name) + " · " + (r.order || ""), tone: "red", route: ["Form", LD, r.name] })), btn: __("Ro'yxat"), route: ["List", LD, { status: "Peregruz qilinyapti" }] });
		if (kzp && kzp.length) alerts.push({ title: __("{0} ta KZ furaga fura puli kiritilmagan", [kzp.length]), text: __("Furani bosing — haydovchi bilan kelishilgan summani yozing"), tone: "red", chips: kzp.slice(0, 15).map((r) => ({ label: (r.kz_truck || r.name) + " · " + (r.order || ""), tone: "red", route: r.krx ? ["Form", "KZ Reys Xarajati", r.krx] : ["new", "KZ Reys Xarajati", { kz_transit: r.name }] })), btn: __("+ KZ fura puli"), route: ["Form", "KZ Reys Xarajati", "new"] });
		if (cfg.ldtb && ldc && ldc.filter((r) => r.status === "Tranzitniy oformleniya qilinyapti").length) { const L = ldc.filter((r) => r.status === "Tranzitniy oformleniya qilinyapti"); alerts.push({ title: __("{0} ta LD tranzit rasmiylashtiruvini kutmoqda", [L.length]), text: __("CMR / ED tayyor — LD'ni oching va tranzit hujjatini yuklang"), tone: "red", chips: L.slice(0, 15).map((r) => ({ label: (r.kz_truck || r.name) + " · " + (r.order || ""), tone: "red", route: ["Form", LD, r.name] })), btn: __("Ro'yxat"), route: ["List", LD, { status: "Tranzitniy oformleniya qilinyapti" }] }); }
		if (cfg.ldcmr && ldc && ldc.filter((r) => r.status === "ED va CMR qilinyapti").length) { const L = ldc.filter((r) => r.status === "ED va CMR qilinyapti"); alerts.push({ title: __("{0} ta LD'da CMR qilinyapti", [L.length]), text: __("Invoice yuklangan — CMR / ED'ni tayyorlab tashqi brokerga yuboring"), tone: "red", chips: L.slice(0, 15).map((r) => ({ label: (r.kz_truck || r.name) + " · " + (r.order || ""), tone: "red", route: ["Form", LD, r.name] })), btn: __("Ro'yxat"), route: ["List", LD, { status: "ED va CMR qilinyapti" }] }); }
		if (cfg.ldcmr && ldc && ldc.filter((r) => r.status === "Mijozdan invoice va pekin list kutilyapti").length) { const L = ldc.filter((r) => r.status === "Mijozdan invoice va pekin list kutilyapti"); alerts.push({ title: __("{0} ta LD'da mijozdan invoice kutilyapti", [L.length]), text: __("Peregruz danniy mijozga yuborilgan — invoice yuklanishini kuting"), tone: "amber", chips: L.slice(0, 15).map((r) => ({ label: (r.kz_truck || r.name) + " · " + (r.order || ""), tone: "amber", route: ["Form", LD, r.name] })), btn: __("Ro'yxat"), route: ["List", LD, { status: "Mijozdan invoice va pekin list kutilyapti" }] }); }
		if (ox && ox.tush.length && !cfg.oxr_no_tush) alerts.push({ title: __("{0} ta tushirishda xarajat kiritilmagan", [ox.tush.length]), text: __("Omborga qabulni oching va «Tushirish xarajatlari» jadvalini to'ldiring (oxirgi 30 kun)"), tone: "amber", chips: ox.tush.slice(0, 6).map((r) => ({ label: (r.fura ? r.fura + " · " : "") + r.name, tone: "amber", route: ["Form", r.dt, r.name] })), btn: __("Ro'yxat"), route: ["List", "Warehouse Intake", { docstatus: 1 }] });
		if (ox && ox.ort.length) alerts.push({ title: __("{0} ta ortishda xarajat kiritilmagan", [ox.ort.length]), text: __("KZ furaga ortishni oching va «Yuklash xarajatlari» jadvalini to'ldiring (oxirgi 30 kun)"), tone: "amber", chips: ox.ort.slice(0, 6).map((r) => ({ label: (r.fura ? r.fura + " · " : "") + r.name, tone: "amber", route: ["Form", r.dt, r.name] })), btn: __("Ro'yxat"), route: ["List", "KZ Truck Loading", { docstatus: 1 }] });
		if (sg && sg.list.length) alerts.push({ title: __("{0} ta KZ furada sug'urta hujjati yuklanmagan", [sg.list.length]), text: __("KZ Transit'ni oching va «Sug'urta hujjatini yuklash» tugmasini bosing"), tone: "amber", chips: sg.list.slice(0, 5).map((r) => ({ label: (r.kz_truck || r.name) + " · " + (r.order || ""), tone: "amber", route: ["Form", "KZ Transit", r.name] })), btn: __("Ro'yxat"), route: ["List", "KZ Transit", { holati: ["in", ["Jo'nashga tayyor", "Yo'lda"]], sugurta_hujjat: ["is", "not set"] }] });
		if (ik && ik.noOd.length) alerts.push({ title: __("{0} ta yangi buyurtmaga Order Detail ochilmagan", [ik.noOd.length]), text: __("Buyurtmani oching va Order Detail yarating"), tone: "red", chips: ik.noOd.slice(0, 5).map((o) => ({ label: o.name, tone: "red", route: ["Form", "Order", o.name] })), btn: __("Ochish"), route: ["Form", "Order", ik.noOd[0].name] });
		if (ik && ik.missing.length) alerts.push({ title: __("{0} ta furada bugungi kuzatuv kiritilmagan", [ik.missing.length]), text: __("Yo'ldagi fura joylashuvini Order Detail → Kunlik kuzatuv'ga kiriting"), tone: "amber", chips: ik.missing.slice(0, 5).map((r) => ({ label: r.plate + " · " + r.name, tone: "amber", route: ["Form", "Order Detail", r.name], focus: { name: r.name, fura: r.plate } })), btn: __("Kiritish"), route: ["Form", "Order Detail", ik.missing[0].name], focus: { name: ik.missing[0].name, fura: ik.missing[0].plate } });
		if (t && t.ombor && t.ombor.length) {
			const dm = (d) => (d ? d.slice(8, 10) + "." + d.slice(5, 7) : __("sana yo'q"));
			alerts.push({
				title: __("{0} ta fura omborga keladi", [t.ombor.length]),
				text: __("Furani bosing — qabul hujjati ochiladi (draft bo'lsa o'shani ochadi)"),
				tone: t.ombor.some((r) => r.days > 0) ? "red" : "amber",
				chips: t.ombor.slice(0, 15).map((r) => ({ label: `${r.plate} · ${r.kliyent || r.order || ""} · ${dm(r.kel)}${r.days > 0 ? " (+" + r.days + " " + __("kun") + ")" : ""}${r.wi ? " · " + __("draft") : ""}`, tone: r.days > 0 ? "red" : r.wi ? "amber" : r.kel && r.kel <= T1 ? "blue" : "gray", route: r.wi ? ["Form", "Warehouse Intake", r.wi] : ["new", "Warehouse Intake", { order: r.order, fura: r.plate, ombor: r.ombor }] })),
				btn: __("+ Omborga qabul"),
				route: ["Form", "Warehouse Intake", "new"],
			});
		}
		if (t && t.late.length && cfg.trucks !== "ombor") {
			alerts.push({
				title: __("{0} ta fura kechikyapti", [t.late.length]),
				text: __("Kelish sanasi o'tgan, omborga hali yetmagan"),
				tone: "red",
				chips: t.late.slice(0, 3).map((r) => ({ label: `${r.plate} · +${r.days} ${__("kun")}`, tone: "red", route: ["Form", "Order Detail", r.name] })),
				btn: __("Ko'rish"),
				route: ["Form", "Order Detail", t.late[0].name],
			});
		}
		const alert_counts = await Promise.all((cfg.alerts || []).map((a) => (typeof a === "string" || !can(a.dt) ? null : count(a))));
		for (const [ai, a] of (cfg.alerts || []).entries()) {
			if (a === "rate_old") {
				if (rt && rt.old) alerts.push({ title: __("Valyuta kursi eskirgan"), text: rt.chip.label, tone: "amber", chips: [], btn: __("Kurs kiritish"), route: ["Form", "Currency Exchange", "new"] });
				continue;
			}
			if (!can(a.dt)) continue;
			const n = alert_counts[ai];
			if (n) alerts.push({ title: a.label.replace("{n}", n), text: a.extra.text, tone: a.tone, chips: [], btn: a.extra.btn || __("Ochish"), route: ["List", a.dt, a.filters] });
		}

		const reports = (cfg.reports || [])
			.map(([target, title, sub, icon]) => {
				if (target.startsWith("#")) {
					const rep = target.slice(1);
					const ok = frappe.boot.user.all_reports && frappe.boot.user.all_reports[rep];
					return ok ? { title, sub, icon, route: ["query-report", rep] } : null;
				}
				const ok = !frappe.boot.allowed_pages || frappe.boot.allowed_pages.includes(target) || frappe.user.has_role("System Manager");
				return ok ? { title, sub, icon, route: [target] } : null;
			})
			.filter(Boolean);

		if (cfg.alert_users && !cfg.alert_users.includes(frappe.session.user)) alerts.length = 0;
		return { cfg, cards, alerts, reports };
	}

	// ---------------------------------------------------------------- chizish ---------
	const focus_attr = (f) => (f ? ` data-focus='${esc(JSON.stringify(f))}'` : "");
	// Kuzatuv kiritilmagan fura bosilsa: Order Detail ochiladi, "Kunlik kuzatuv"ga o'tadi va
	// shu fura + bugungi sana bilan qator tayyorlanadi — faqat joylashuvni yozish qoladi.
	if (!window.__lx_focus_hook) {
		window.__lx_focus_hook = true;
		frappe.ui.form.on("Order Detail", {
			refresh(frm) {
				const f = window.__lx_focus;
				if (!f || f.name !== frm.doc.name) return;
				window.__lx_focus = null;
				setTimeout(() => {
					const today = frappe.datetime.get_today();
					const rows = frm.doc.kunlik_kuzatuv || [];
					const row = rows.find((r) => r.fura === f.fura && r.sana === today) || frm.add_child("kunlik_kuzatuv", { fura: f.fura, sana: today, vaqt: frappe.datetime.now_time() });
					frm.refresh_field("kunlik_kuzatuv");
					frm.scroll_to_field("kunlik_kuzatuv");
					const grid_row = frm.fields_dict.kunlik_kuzatuv.grid.get_row(row.name);
					if (grid_row && grid_row.activate) grid_row.activate();
					setTimeout(() => {
						const input = grid_row && grid_row.row && grid_row.row.find('[data-fieldname="qayerdaligi"] input')[0];
						if (input) input.focus();
					}, 400);
					frappe.show_alert({ message: __("{0}: bugungi joylashuvni yozing va saqlang", [f.fura]), indicator: "orange" }, 6);
				}, 400);
			},
		});
	}

	if (!window.__lx_focus_hook_kzt) {
		window.__lx_focus_hook_kzt = true;
		frappe.ui.form.on("KZ Transit", {
			refresh(frm) {
				const f = window.__lx_focus;
				if (!f || f.dt !== "KZ Transit" || f.name !== frm.doc.name) return;
				window.__lx_focus = null;
				setTimeout(() => {
					const today = frappe.datetime.get_today();
					const row = (frm.doc.slijeniya || []).find((r) => r.sana === today && !(r.joylashuv || "").trim()) || frm.add_child("slijeniya", { sana: today, vaqt: frappe.datetime.now_time() });
					frm.refresh_field("slijeniya");
					frm.scroll_to_field("slijeniya");
					const grid_row = frm.fields_dict.slijeniya.grid.get_row(row.name);
					if (grid_row && grid_row.activate) grid_row.activate();
					setTimeout(() => {
						const input = grid_row && grid_row.row && grid_row.row.find('[data-fieldname="joylashuv"] input')[0];
						if (input) input.focus();
					}, 400);
					frappe.show_alert({ message: __("{0}: bugungi joylashuvni yozing va saqlang", [frm.doc.kz_truck]), indicator: "orange" }, 6);
				}, 400);
			},
		});
	}

	function chip(c) {
		return c.route ? `<a href="#" class="lx-chip lx-link ${esc(c.tone || "gray")}" title="${esc(__("Ochish"))}" ${route_attr(c.route)}${focus_attr(c.focus)}>${esc(c.label)}</a>` : `<span class="lx-chip ${esc(c.tone || "gray")}">${esc(c.label)}</span>`;
	}

	function render(name, data) {
		const { cfg, cards, alerts, reports } = data;
		const me = frappe.boot.user;
		const full = frappe.user.full_name() || frappe.session.user;
		const first = (me.first_name || full.split(" ")[0] || "").trim();
		const initials = full.split(/\s+/).slice(0, 2).map((p) => p[0]).join("").toUpperCase();
		const d = frappe.datetime.str_to_obj(T);
		const date_label = `${__(WEEK[d.getDay()])}, ${frappe.datetime.str_to_user(T)}`;
		const company = frappe.defaults.get_default("company") || frappe.boot.sysdefaults.company || __("Logistika");

		const others = (frappe.boot.allowed_workspaces || []).filter((w) => WS[w.name]);
		const nav_ws = others
			.map((w) => `<a href="#" class="lx-nav-item ${w.name === name ? "on" : ""}" ${route_attr([frappe.router.slug(w.title || w.name)])}><i>${esc(WS[w.name].icon)}</i><span>${esc(__(w.title || w.name))}</span></a>`)
			.join("");
		const nav_cards = cards
			.map((c) => `<a href="#" class="lx-nav-item" ${route_attr(c.buttons[0][1])}><i>${esc(c.icon)}</i><span>${esc(c.title)}</span><em class="lx-badge ${c.badge ? esc(c.badge_tone) : ""}">${c.badge || 0}</em></a>`)
			.join("");
		const nav_reports = reports.map((x) => `<a href="#" class="lx-nav-item" ${route_attr(x.route)}><i>${esc(x.icon)}</i><span>${esc(x.title)}</span></a>`).join("");
		const admin = frappe.user.has_role("System Manager")
			? `<div class="lx-nav-group"><div class="lx-nav-cap">${__("Sozlash")}</div>
				<a href="#" class="lx-nav-item" ${route_attr(["Form", "Workspace", name])}><i>⚙️</i><span>${__("Workspace")}</span></a></div>`
			: "";

		const alert_html = alerts
			.map(
				(a) => `<div class="lx-alert ${esc(a.tone)}"><div class="lx-dot">!</div>
				<div class="lx-alert-text"><b>${esc(a.title)}</b><small>${esc(a.text)}</small>${a.chips.length ? `<div class="lx-chips">${a.chips.map(chip).join("")}</div>` : ""}</div>
				<a href="#" class="lx-btn outline" ${route_attr(a.route)}${focus_attr(a.focus)}>${esc(a.btn)} →</a></div>`
			)
			.join("");
		const card_html = cards
			.map(
				(c) => `<div class="lx-card lx-doc"><div class="lx-doc-head"><div class="lx-icon">${esc(c.icon)}</div><div><b>${esc(c.title)}</b><small>${esc(__(c.sub))}</small></div></div>
				<div class="lx-chips">${c.chips.map(chip).join("")}</div>
				<div class="lx-btns ${c.buttons.length === 1 ? "one" : ""}">${c.buttons
					.map(([label, route, primary]) => `<a href="#" class="lx-btn ${primary ? "dark" : "outline"}" ${route_attr(route)}>${esc(label)}</a>`)
					.join("")}</div></div>`
			)
			.join("");
		const rep_html = reports.length
			? `${cfg.reports_title === "" ? "" : `<h4>${cfg.reports_title || __("Hisobotlar")}</h4>`}<div class="lx-grid">${reports
					.map((x) => `<a href="#" class="lx-card lx-report" ${route_attr(x.route)}><div class="lx-icon">${esc(x.icon)}</div><div><b>${esc(x.title)}</b><small>${esc(x.sub)}</small></div></a>`)
					.join("")}</div>`
			: "";
		const rep_cards = reports.map((x) => `<a href="#" class="lx-card lx-report" ${route_attr(x.route)}><div class="lx-icon">${esc(x.icon)}</div><div><b>${esc(x.title)}</b><small>${esc(x.sub)}</small></div></a>`).join("");
		const primary = cfg.primary && can(cfg.primary[1][1], "create") ? `<a href="#" class="lx-btn accent" ${route_attr(cfg.primary[1])}>${esc(cfg.primary[0])}</a>` : "";

		root.querySelector(".lx-root").innerHTML = `
			<div class="lx-mbar"><button type="button" class="lx-nav-toggle" aria-label="${__("Menyu")}">☰</button><b>${esc(cfg.title)}</b><button type="button" class="lx-refresh" aria-label="${__("Yangilash")}">🔄</button></div>
			${others.length > 1 ? `<nav class="lx-ws-strip">${nav_ws}</nav>` : ""}
			<div class="lx-scrim"></div>
			<aside class="lx-nav">
				<div class="lx-brand"><b>E</b><span>${esc(company)}</span></div>
				<div class="lx-me"><div class="lx-avatar">${me.user_image ? `<img src="${esc(me.user_image)}">` : esc(initials)}</div><div><b>${esc(full)}</b><small>${esc(cfg.role)}</small></div></div>
				${others.length > 1 ? `<div class="lx-nav-group"><div class="lx-nav-cap">${__("Oynalar")}</div>${nav_ws}</div>` : ""}
				<div class="lx-nav-group"><div class="lx-nav-cap">${esc(cfg.title)}</div>${nav_cards}</div>
				${reports.length ? `<div class="lx-nav-group"><div class="lx-nav-cap">${__("Nazorat")}</div>${nav_reports}</div>` : ""}
				${admin}
			</aside>
			<main class="lx-main">
				<div class="lx-head"><div><h1>${__("Assalomu alaykum, {0}", [esc(first)])}</h1><span>${esc(date_label)} · ${esc(cfg.title)}</span></div>${primary}</div>
				${alert_html}
				<div class="lx-grid">${card_html}${cfg.reports_title === "" ? rep_cards : ""}</div>
				${cfg.reports_title === "" ? "" : rep_html}
			</main>`;
	}

	// ---------------------------------------------------------------- workspace atrofi -
	// Akfa'dagidek: shu workspace'larda Frappe'ning chap paneli va sarlavhasi yashiriladi,
	// o'rniga blokning o'z menyusi chiqadi. Boshqa sahifaga o'tilganda hammasi qaytadi.
	function frame_on() {
		if (!document.getElementById("lgx-ws-css")) {
			const st = document.createElement("style");
			st.id = "lgx-ws-css";
			st.textContent = `
				body.lgx-ws .layout-side-section, body.lgx-ws .page-head { display: none !important; }
				body.lgx-ws .page-container .container, body.lgx-ws .page-body.container { max-width: 100% !important; padding-left: 0 !important; padding-right: 0 !important; }
				body.lgx-ws .layout-main-section-wrapper { flex: 0 0 100% !important; max-width: 100% !important; padding: 0 !important; }
				body.lgx-ws .layout-main-section { border: 0 !important; background: transparent !important; padding: 0 !important; }
				body.lgx-ws .codex-editor .ce-block__content { max-width: 100% !important; }
				body.lgx-ws .page-body { margin-top: 0 !important; }`;
			document.head.appendChild(st);
		}
		document.body.classList.add("lgx-ws");
	}
	if (!window.__lgx_ws_listener) {
		window.__lgx_ws_listener = true;
		$(document).on("page-change", () => {
			const r = frappe.get_route();
			const key = norm(r[r.length - 1]);
			const on = Object.keys(WS).some((n) => norm(n) === key);
			if (!on) document.body.classList.remove("lgx-ws");
		});
	}

	root.addEventListener("click", (e) => {
		// Telefon (2026-12-14): ☰ menyu, fon bosilsa yopiladi, 🔄 qayta yuklaydi.
		const lx = root.querySelector(".lx-root");
		if (e.target.closest(".lx-nav-toggle")) return lx.classList.toggle("nav-open");
		if (e.target.closest(".lx-scrim")) return lx.classList.remove("nav-open");
		if (e.target.closest(".lx-refresh")) return build(name).then((data) => render(name, data));
		lx.classList.remove("nav-open");
		const a = e.target.closest("[data-route]");
		if (!a) return;
		e.preventDefault();
		window.__lx_focus = a.dataset.focus ? JSON.parse(a.dataset.focus) : null;
		const r = JSON.parse(a.dataset.route);
		if (r[0] === "fn") return FN[r[1]] && FN[r[1]]();
		if (r[0] === "new") frappe.new_doc(r[1], r[2] || {});
		else frappe.set_route(...r);
	});

	// Zavod olib kelgan yuk (2026-12-09): omborchi Order, fura va omborni tanlaydi → qabul qoralamasi
	const FN = {
		async factory() {
			const [rows, omb] = await Promise.all([frappe.xcall("logistika.erp_for_logistics.omborchi.factory_orders"), frappe.xcall("logistika.erp_for_logistics.omborchi.omborlar")]);
			if (!(rows || []).length) return frappe.msgprint(__("\"Zavod omborgacha o'zi yetkazadi\" belgili Order yo'q"));
			const d = new frappe.ui.Dialog({
				title: __("🏭 Zavod olib kelgan yuk"),
				fields: [
					{ fieldname: "order", fieldtype: "Select", label: __("Qaysi Order yuki keldi?"), reqd: 1,
						options: rows.map((r) => ({ value: r.order, label: (r.kliyent || r.order) + " · " + r.order + (r.mahsulot ? " · " + r.mahsulot : "") })), default: rows[0].order },
					{ fieldname: "fura", fieldtype: "Data", label: __("Qaysi fura keldi (raqami)"), reqd: 1 },
					{ fieldname: "ombor", fieldtype: "Select", label: __("Ombor"), options: omb || [], default: (omb || [])[0] },
				],
				primary_action_label: __("Qabul qilish"),
				primary_action: async (v) => {
					d.hide();
					const n = await frappe.xcall("logistika.erp_for_logistics.omborchi.start_factory_intake", { order: v.order, fura: v.fura, ombor: v.ombor });
					if (n) frappe.set_route("Form", "Warehouse Intake", n);
				},
			});
			d.show();
		},
	};

	const name = current_ws();
	if (!name) {
		root.querySelector(".lx-root").innerHTML = `<div class="lx-empty">${__("Bu workspace uchun sozlama yo'q")}</div>`;
		return;
	}
	frame_on();
	build(name).then((data) => render(name, data));
};

// ---------------------------------------------------------------- joylashtirish ---
logistika.bosh.norm = (s) => String(s || "").toLowerCase().replace(/[^a-z0-9]/g, "");

logistika.bosh.WORKSPACES = [
	"Order sozdat qilish", "Ichki logistika", "Ichki logistika bo'limi", "Omborchi", "Quralay oyna", "Tashqi operator",
	"Tashqi broker", "Broker", "Buxgalteriya", "Buxgalter yordamchisi", "Ombor xarajatlari",
];

logistika.bosh.current = function () {
	const route = frappe.get_route() || [];
	if (route[0] !== "Workspaces") return null;
	const key = logistika.bosh.norm(route[route.length - 1]);
	return logistika.bosh.WORKSPACES.find((n) => logistika.bosh.norm(n) === key) || null;
};

logistika.bosh.mount = function (tries) {
	const name = logistika.bosh.current();
	if (!name) return;
	const $box = $(frappe.container && frappe.container.page).find(".layout-main-section .editor-js-container").first();
	if (!$box.length) {
		if ((tries || 0) < 30) setTimeout(() => logistika.bosh.current() === name && logistika.bosh.mount((tries || 0) + 1), 100);
		return;
	}
	$box.find(".lx-host").remove();
	const host = $('<div class="lx-host"></div>').prependTo($box)[0];
	host.dataset.ws = name;
	const shadow = host.attachShadow({ mode: "open" });
	const link = document.createElement("link");
	link.rel = "stylesheet";
	link.href = frappe.assets.bundled_asset("desk.bundle.css");
	const div = document.createElement("div");
	div.innerHTML = logistika.bosh.html();
	const style = document.createElement("style");
	style.textContent = logistika.bosh.STYLE;
	shadow.append(link, div, style);
	logistika.bosh.run(shadow);
};

// Workspace'ning o'z kontenti (bo'sh bo'lsa v16 "Welcome to … workspace" yozuvi; migrate'gacha eski blok)
// yashiriladi — tahrirlash rejimida ko'rinadi.
(function () {
	if (document.getElementById("lx-old-block")) return;
	const st = document.createElement("style");
	st.id = "lx-old-block";
	st.textContent = ".layout-main-section:not(.edit-mode) > .editor-js-container:has(> .lx-host) > :not(.lx-host) { display: none !important; }";
	document.head.appendChild(st);
})();

$(document).on("page-change", () => {
	$(".lx-host").remove();
	if (frappe.session && frappe.session.user !== "Guest") logistika.bosh.mount(0);
});
