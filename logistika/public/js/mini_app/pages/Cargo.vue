<template>
	<div class="scr">
		<div v-if="!data" class="empty">{{ error ? t("error") : t("loading") }}</div>
		<template v-else>
			<TrackMap v-if="track && track.trucks.length" :track="track" />
			<ChinaRoute v-else-if="data.stage < 3" :cargo="data" :destination="track && track.destination ? track.destination.text : ''" />
			<router-link class="btn trk-history" :to="`/yuk/${encodeURIComponent(data.name)}/tarix`">{{ t("history") }}</router-link>
			<div class="card">
				<div class="row"><span class="h">{{ data.name }}</span><span class="chip" :class="{ ok: data.stage === 6 }">{{ store.me.labels[data.stage] }}</span></div>
				<div v-if="data.mahsulot" class="muted">{{ data.mahsulot }}</div>
				<div v-if="data.kutilayotgan_sana && data.stage < 6" class="muted">{{ t("expected") }}: <b>{{ fmtDate(data.kutilayotgan_sana) }}</b></div>
				<!-- Bosqichlar: har birida sana; kunlik joylashuv o'z bosqichi ichida (joriyda ochiq). -->
				<ul class="steps">
					<li v-for="(label, i) in store.me.labels" :key="i" :class="i < data.stage || data.stage === 6 ? 'done' : i === data.stage ? 'cur' : 'todo'">
						<span class="dot"></span>
						<span style="flex: 1">
							<b v-if="i === data.stage">{{ label }}</b><template v-else>{{ label }}</template>
							<br v-if="dateOf(i)" /><span v-if="dateOf(i)" class="muted">{{ dateOf(i) }}</span>
							<template v-if="locs(i).length">
								<br /><a class="click muted" @click="toggle(i)">📍 {{ locs(i).length }} {{ t("locations_n") }} {{ isOpen(i) ? "▴" : "▾" }}</a>
								<div v-if="isOpen(i)">
									<div v-for="(l, j) in locs(i)" :key="j" class="item" style="padding: 6px 0">
										<div class="row">
											<span>{{ l.text }}</span>
											<span class="muted">{{ fmtDate(l.sana) }} {{ l.vaqt || "" }}</span>
										</div>
										<div class="row muted">
											<span>{{ l.kz_fura ? `${t("kz_truck")}: ${l.kz_fura}` : l.fura ? `🚛 ${l.fura}` : "" }}</span>
											<a v-if="l.lat && l.lng" class="click" @click="openMap(l.lat, l.lng)">🗺 {{ t("on_map") }}</a>
										</div>
									</div>
								</div>
							</template>
						</span>
					</li>
				</ul>
			</div>

			<div class="card">
				<div class="h">{{ t("trucks") }}</div>
				<div v-for="f in data.furalar" :key="f.plate" class="item">
					<div class="row"><b>{{ f.plate }}</b><span class="muted">{{ f.truck_type || "" }}</span></div>
					<div class="muted">
						{{ t("left") }}: {{ f.chiqdi ? fmtDate(f.chiqdi) : `~${fmtDate(f.chiqish_reja)} (${t("approx")})` }} ·
						<template v-if="f.keldi">{{ t("arrived") }}: {{ fmtDate(f.keldi) }}</template>
						<template v-else>{{ t("arrives") }}: ~{{ fmtDate(f.kelish_reja) }} ({{ t("approx") }})</template>
					</div>
					<div class="muted">{{ t("your_load") }}: {{ fmtNum(f.tonna) }} t · {{ fmtNum(f.kub) }} {{ t("m3") }}</div>
				</div>
				<!-- KZ fura: belgilangan (Truck Dispatch) yoki ortilgan. -->
				<div v-for="k in data.kz_furalar || []" :key="'kz' + k.plate" class="item">
					<div class="row"><b>{{ t("kz_truck") }}: {{ k.plate }}</b><span class="chip" :class="{ ok: k.holat === 'ortildi' }">{{ k.holat === "ortildi" ? t("kz_loaded") : t("kz_assigned") }}</span></div>
					<div v-if="k.holat === 'ortildi'" class="muted">{{ k.sana ? fmtDate(k.sana) : "" }} · {{ t("your_load") }}: {{ fmtNum(k.tonna) }} t · {{ fmtNum(k.kub) }} {{ t("m3") }}</div>
					<div v-else-if="k.sana" class="muted">{{ t("warehouse_entry") }}: {{ fmtDate(k.sana) }}</div>
				</div>
			</div>

			<div class="card">
				<div class="h">{{ t("packing") }}</div>
				<div v-if="!data.packing.rows.length" class="muted" style="padding-top: 6px">{{ t("no_packing") }}</div>
				<table v-else>
					<tr><th>{{ t("product") }}</th><th class="num">{{ t("pkgs") }}</th><th class="num">{{ t("kg") }}</th><th class="num">{{ t("m3") }}</th></tr>
					<tr v-for="(r, i) in data.packing.rows" :key="i">
						<td>{{ r.part_name }}<div v-if="r.kam" class="kam">{{ t("short") }}: {{ fmtNum(r.kam) }} {{ t("pkgs").toLowerCase() }}</div></td>
						<td class="num">{{ fmtNum(r.total_boxes) }}</td>
						<td class="num">{{ fmtNum(r.weight) }}</td>
						<td class="num">{{ fmtNum(r.volume_cbm) }}</td>
					</tr>
					<tr>
						<th>{{ t("total") }}</th>
						<th class="num">{{ fmtNum(data.packing.jami.total_boxes) }}</th>
						<th class="num">{{ fmtNum(data.packing.jami.weight) }}</th>
						<th class="num">{{ fmtNum(data.packing.jami.volume_cbm) }}</th>
					</tr>
				</table>
			</div>
			<router-link class="btn" :to="`/buyurtma/${encodeURIComponent(data.order)}/chat`">💬 {{ t("chat") }}</router-link>
		</template>
	</div>
</template>

<script setup>
import { onBeforeUnmount, onMounted, reactive, ref } from "vue";
import { call, fmtDate, fmtNum, openMap } from "../api";
import TrackMap from "../TrackMap.vue";
import ChinaRoute from "../ChinaRoute.vue";
import { t } from "../i18n";
import { store } from "../store";

const props = defineProps({ name: String });
const data = ref(null);
const error = ref(false);
const opened = reactive({});
const track = ref(null);
let timer = null;

// Xarita: KZ fura yo'lda bo'lsa har daqiqada yangilanadi (sahifa ochiq turganda).
async function loadTrack() {
	try {
		track.value = await call("track", { order_detail: props.name });
	} catch (e) {
		/* xarita ixtiyoriy — xato yukni ko'rsatishga xalaqit bermaydi */
	}
	clearTimeout(timer);
	if (track.value && track.value.trucks.some((tr) => tr.state === "yolda")) timer = setTimeout(loadTrack, 60000);
}
onBeforeUnmount(() => clearTimeout(timer));

function locs(i) {
	return data.value ? data.value.locations.filter((l) => l.bosqich === i) : [];
}
function isOpen(i) {
	return opened[i] !== undefined ? opened[i] : i === Math.min(data.value.stage, 3) || (i === 3 && data.value.stage >= 3);
}
function toggle(i) {
	opened[i] = !isOpen(i);
}
function dateOf(i) {
	const d = data.value.stage_dates[i];
	if (d) return fmtDate(d);
	if (i === 6 && data.value.kutilayotgan_sana) return `~${fmtDate(data.value.kutilayotgan_sana)} (${t("approx")})`;
	return "";
}

onMounted(async () => {
	try {
		data.value = await call("cargo", { order_detail: props.name });
	} catch (e) {
		error.value = true;
	}
	if (data.value) loadTrack();
});
</script>
