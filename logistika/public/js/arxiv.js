// Arxivni yuklab olmasdan ochish (2026-12-11): desk'dagi .zip / .rar / .7z havolasi bosilsa — brauzer (yoki
// yuklab olish dasturi) kompyuterga yuklab olmaydi, ichidagi fayllar oynada ochiladi: rasm / PDF shu yerda,
// Excel — jadval. Ctrl / Cmd bilan bosilsa — odatdagidek (yuklab olish).

frappe.provide("logistika.arxiv");

logistika.arxiv.RE = /^\/(private\/)?files\/.+\.(zip|rar|7z)$/i;

logistika.arxiv.url = function (file_url, i) {
	return `/api/method/logistika.erp_for_logistics.arxiv.ochish?${$.param({ file_url, i })}`;
};

logistika.arxiv.hajm = (b) => (b >= 1048576 ? `${(b / 1048576).toFixed(1)} MB` : `${Math.max(1, Math.round(b / 1024))} KB`);

logistika.arxiv.ochish = function (file_url) {
	const esc = (v) => frappe.utils.escape_html(v == null ? "" : String(v));
	const d = new frappe.ui.Dialog({
		title: __("Arxiv"),
		size: "extra-large",
		fields: [{ fieldtype: "HTML", fieldname: "body" }],
	});
	const $body = d.fields_dict.body.$wrapper;
	$body.html(`<div class="text-muted">${__("Yuklanmoqda...")}</div>`);
	d.show();
	frappe
		.call({ method: "logistika.erp_for_logistics.arxiv.tarkib", args: { file_url } })
		.then((r) => {
			const a = r.message || {};
			const files = a.fayllar || [];
			d.set_title(`${__("Arxiv")}: ${a.nom || ""}`);
			const icon = { rasm: "🖼", pdf: "📕", jadval: "📊", matn: "📄", boshqa: "📎" };
			const list = files.length
				? files
						.map(
							(f) => `<a class="arxiv-fayl" data-i="${f.i}">${icon[f.tur] || "📎"} ${esc(f.nom)}
								${f.hajm ? `<span class="text-muted small">· ${esc(logistika.arxiv.hajm(f.hajm))}</span>` : ""}</a>`
						)
						.join("")
				: `<div class="text-muted">${__("Arxiv bo'sh")}</div>`;
			$body.html(`
				<div class="arxiv-oyna">
					<div class="arxiv-royxat">${list}
						<div class="arxiv-yuklab"><a href="${esc(a.yuklab_olish)}" download data-arxiv-skip="1">⬇ ${__("Arxivni yuklab olish")}</a></div>
					</div>
					<div class="arxiv-korish text-muted">${__("Chapdan faylni tanlang")}</div>
				</div>`);
			const show = (f) => {
				const $view = $body.find(".arxiv-korish").removeClass("text-muted");
				$body.find(".arxiv-fayl").removeClass("active");
				$body.find(`.arxiv-fayl[data-i="${f.i}"]`).addClass("active");
				const src = logistika.arxiv.url(file_url, f.i);
				if (f.tur === "rasm") $view.html(`<img src="${esc(src)}" alt="">`);
				else if (f.tur === "pdf" || f.tur === "matn") $view.html(`<iframe src="${esc(src)}"></iframe>`);
				else if (f.tur === "jadval") {
					$view.html(`<div class="text-muted">${__("Yuklanmoqda...")}</div>`);
					frappe.call({ method: "logistika.erp_for_logistics.arxiv.jadval", args: { file_url, i: f.i } }).then((res) => {
						const sheets = (res.message || {}).varaqlar || [];
						$view.html(
							sheets
								.map(
									(s) => `<div class="arxiv-varaq">${esc(s.nom)}</div>
									<div class="arxiv-jadval"><table class="table table-bordered table-sm small">
										${s.qatorlar.map((row) => `<tr>${row.map((c) => `<td>${esc(c)}</td>`).join("")}</tr>`).join("")}
									</table></div>`
								)
								.join("") || `<div class="text-muted">${__("Jadval bo'sh")}</div>`
						);
					});
				} else {
					$view.html(`<div>${__("Bu turdagi faylni brauzer ko'rsata olmaydi")} —
						<a href="${esc(src)}" target="_blank" rel="noopener">${__("faylni ochish")}</a></div>`);
				}
			};
			$body.on("click", ".arxiv-fayl", (e) => show(files.find((f) => f.i === cint($(e.currentTarget).attr("data-i")))));
			const first = files.find((f) => f.tur !== "boshqa");
			if (first) show(first);
		})
		.catch(() => d.hide());
};

// Desk'dagi istalgan arxiv havolasi (Attach maydoni, LD zavod qatorlari ...).
$(document).on("click", "a[href]", function (e) {
	if (e.ctrlKey || e.metaKey || e.shiftKey || e.button || this.dataset.arxivSkip) return;
	let path;
	try {
		const u = new URL(this.href, window.location.origin);
		if (u.origin !== window.location.origin) return;
		path = decodeURIComponent(u.pathname);
	} catch (err) {
		return;
	}
	if (!logistika.arxiv.RE.test(path)) return;
	e.preventDefault();
	e.stopPropagation();
	logistika.arxiv.ochish(path); // File.file_url — kodlanmagan nom bilan saqlanadi
});

frappe.dom.set_style(`
.arxiv-oyna { display: flex; gap: 12px; min-height: 60vh; }
.arxiv-royxat { width: 280px; flex-shrink: 0; overflow: auto; max-height: calc(100vh - 220px); border-right: 1px solid var(--border-color); padding-right: 8px; }
.arxiv-fayl { display: block; padding: 6px 8px; border-radius: 6px; cursor: pointer; word-break: break-all; text-decoration: none; }
.arxiv-fayl:hover, .arxiv-fayl.active { background: var(--subtle-fg); }
.arxiv-yuklab { margin-top: 12px; padding: 6px 8px; }
.arxiv-korish { flex: 1; min-width: 0; overflow: auto; max-height: calc(100vh - 220px); }
.arxiv-korish img { max-width: 100%; border-radius: 8px; }
.arxiv-korish iframe { width: 100%; height: calc(100vh - 240px); border: 0; }
.arxiv-varaq { font-weight: 600; margin: 4px 0; }
.arxiv-jadval { overflow: auto; }
.arxiv-jadval td { white-space: nowrap; }
`);
