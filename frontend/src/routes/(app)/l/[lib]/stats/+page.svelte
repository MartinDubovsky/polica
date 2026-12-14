<script lang="ts">
	import ListFilterIcon from '@lucide/svelte/icons/list-filter';
	import Printer from '@lucide/svelte/icons/printer';
	import X from '@lucide/svelte/icons/x';
	import { goto } from '$app/navigation';
	import { page } from '$app/state';
	import { api, client, type Schemas } from '#lib/api/client.ts';
	import Alert from '#lib/components/Alert.svelte';
	import Spinner from '#lib/components/Spinner.svelte';
	import BarList, { type BarRow } from '#lib/components/stats/BarList.svelte';
	import ColumnChart, { type ColumnSeries } from '#lib/components/stats/ColumnChart.svelte';
	import { monthShort } from '#lib/dates.ts';
	import {
		clean,
		compose,
		countConditions,
		QUICK_PARAMS,
		readAdvanced,
		readQuick
	} from '#lib/filters.ts';
	import { audienceLabel, errorMessage, formatLabel, formatNumber } from '#lib/i18n.ts';
	import { m } from '#lib/paraglide/messages.js';
	import { getLocale } from '#lib/paraglide/runtime.js';
	import { getPeople, type Person } from '#lib/people.ts';
	import type { PageProps } from './$types';

	let { data }: PageProps = $props();
	const lib = $derived(data.library);
	const base = $derived(`/l/${lib.id}`);

	type Tab = 'library' | 'reading';
	const TABS: [Tab, () => string][] = [
		['library', m.stats_tab_library],
		['reading', m.stats_tab_reading]
	];
	const params = $derived(page.url.searchParams);
	const tab = $derived<Tab>(params.get('tab') === 'reading' ? 'reading' : 'library');
	const year = $derived(Number(params.get('year')) || null);
	const person = $derived(params.get('person') ?? '');

	// the same filter as the library page (its URL parameters)
	const tree = $derived(compose(readQuick(params), readAdvanced(params)));
	const filterCount = $derived(countConditions(clean(tree)));
	const filter = $derived(tree.items.length ? JSON.stringify(tree) : undefined);
	const filterQuery = $derived.by(() => {
		const q = new URLSearchParams();
		for (const k of QUICK_PARAMS) for (const v of params.getAll(k)) q.append(k, v);
		return q.toString();
	});

	function setParams(changes: Record<string, string | null>) {
		const url = new URL(page.url.href);
		for (const [k, v] of Object.entries(changes)) {
			if (v === null) url.searchParams.delete(k);
			else url.searchParams.set(k, v);
		}
		void goto(url.pathname + url.search, { replace: true });
	}

	let libStats = $state<Schemas['LibraryStats'] | null>(null);
	let readStats = $state<Schemas['ReadingStats'] | null>(null);
	let error = $state('');
	let people = $state<Person[]>([]);

	$effect(() => {
		void getPeople(lib.id).then((p) => (people = p));
	});

	$effect(() => {
		const path = { library_id: lib.id };
		error = '';
		if (tab === 'library') {
			const f = filter;
			libStats = null;
			api(
				client.GET('/api/v1/libraries/{library_id}/stats/library', {
					params: { path, query: { filter: f } }
				})
			)
				.then((s) => (libStats = s))
				.catch((e) => (error = errorMessage(e)));
		} else {
			const query = { filter, year: year ?? undefined, person: person ? [person] : [] };
			readStats = null;
			api(client.GET('/api/v1/libraries/{library_id}/stats/reading', { params: { path, query } }))
				.then((s) => (readStats = s))
				.catch((e) => (error = errorMessage(e)));
		}
	});

	// ------------------------------------------------------------ labels and links
	let languageNames: Intl.DisplayNames | null = null;
	function languageLabel(code: string | null | undefined): string {
		if (!code) return m.stats_unknown();
		try {
			languageNames ??= new Intl.DisplayNames([getLocale()], { type: 'language' });
			return languageNames.of(code) ?? code;
		} catch {
			return code;
		}
	}

	const link = (k: string, v: string) => `${base}?${new URLSearchParams({ [k]: v })}`;
	type Count = Schemas['Count'];
	const rows = (
		list: Count[],
		label: (c: Count) => string,
		href?: (c: Count) => string | undefined
	): BarRow[] => list.map((c) => ({ label: label(c), count: c.count, href: href?.(c) }));

	// copies added per year (the API gives months)
	const addedPerYear = $derived.by(() => {
		if (!libStats?.added.length) return null;
		const by = new Map<number, number>();
		for (const c of libStats.added) {
			const y = Number(c.key?.slice(0, 4));
			by.set(y, (by.get(y) ?? 0) + c.count);
		}
		const first = Math.min(...by.keys());
		const last = Math.max(...by.keys());
		const years = Array.from({ length: last - first + 1 }, (_, i) => first + i);
		return { categories: years.map(String), values: years.map((y) => by.get(y) ?? 0) };
	});

	function yearSeries(list: Count[]) {
		if (!list.length) return null;
		const nums = list.map((c) => Number(c.key));
		const first = Math.min(...nums);
		const last = Math.max(...nums);
		const step = list === libStats?.decades ? 10 : 1;
		const keys = Array.from({ length: (last - first) / step + 1 }, (_, i) => first + i * step);
		const by = new Map(list.map((c) => [Number(c.key), c.count]));
		return {
			categories: keys.map((k) => (step === 10 ? `${k}s` : String(k))),
			values: keys.map((k) => by.get(k) ?? 0)
		};
	}

	// colour follows the person (their place among the library's people), never the rank
	const slotOf = $derived(new Map(people.slice(0, 7).map((p, i) => [p.id, i + 1])));
	const monthSeries = $derived.by((): ColumnSeries[] => {
		if (!readStats) return [];
		const out: ColumnSeries[] = [];
		const other = Array<number>(12).fill(0);
		let hasOther = false;
		for (const p of readStats.people) {
			if (!p.months.some(Boolean)) continue;
			const slot = slotOf.get(p.person_id);
			if (slot) out.push({ label: p.name, color: slot, values: p.months });
			else {
				hasOther = true;
				p.months.forEach((v, i) => (other[i] = (other[i] ?? 0) + v));
			}
		}
		out.sort((a, b) => a.color - b.color);
		if (hasOther) out.push({ label: m.stats_others(), color: 8, values: other });
		return out;
	});
	const months = Array.from({ length: 12 }, (_, i) => i);
	const unknownMonth = $derived(readStats?.people.reduce((s, p) => s + p.unknown_month, 0) ?? 0);
	const household = $derived(people.filter((p) => p.kind === 'household'));
	const yearOptions = $derived(
		[...(readStats?.years ?? [])].map((c) => Number(c.key)).sort((a, b) => b - a)
	);

	const ratingLabel = (r: number | null | undefined) =>
		r == null ? '–' : new Intl.NumberFormat(getLocale(), { maximumFractionDigits: 1 }).format(r);
</script>

<svelte:head><title>{m.nav_stats()} · {lib.name} · Polica</title></svelte:head>

{#snippet tile(label: string, value: string, note?: string)}
	<div class="card px-4 py-3">
		<p class="text-label-md text-on-surface-variant">{label}</p>
		<p class="font-headline text-display-sm text-on-surface tabular-nums">{value}</p>
		{#if note}<p class="text-body-sm text-on-surface-variant">{note}</p>{/if}
	</div>
{/snippet}

{#snippet panel(title: string, body: import('svelte').Snippet)}
	<section class="card p-4">
		<h2 class="mb-3 font-headline text-title-lg text-on-surface">{title}</h2>
		{@render body()}
	</section>
{/snippet}

<div class="page">
	<div class="mb-2">
		<h1 class="text-display-sm text-on-surface md:text-display-lg">{m.nav_stats()}</h1>
		<p class="mt-1 max-w-prose text-body-md text-on-surface-variant">{m.stats_intro()}</p>
	</div>

	<div class="mt-4 mb-5 flex flex-wrap items-center gap-2">
		<div class="flex rounded-md border border-outline-variant p-0.5" role="tablist">
			{#each TABS as [value, label] (value)}
				<button
					role="tab"
					aria-selected={tab === value}
					class="rounded-sm px-3 py-1.5 text-label-lg {tab === value
						? 'bg-primary-tint text-on-primary-tint'
						: 'text-on-surface-variant'}"
					onclick={() => setParams({ tab: value === 'library' ? null : value })}
				>
					{label()}
				</button>
			{/each}
		</div>
		{#if tab === 'reading'}
			<select
				class="input w-auto"
				aria-label={m.stats_year()}
				value={year ? String(year) : ''}
				onchange={(e) => setParams({ year: e.currentTarget.value || null })}
			>
				<option value="">{m.stats_all_years()}</option>
				{#each yearOptions as y (y)}
					<option value={String(y)}>{y}</option>
				{/each}
			</select>
			<select
				class="input w-auto"
				aria-label={m.note_person()}
				value={person}
				onchange={(e) => setParams({ person: e.currentTarget.value || null })}
			>
				<option value="">{m.notes_anyone()}</option>
				{#each household as p (p.id)}
					<option value={p.id}>{p.name}</option>
				{/each}
			</select>
		{/if}
		<div class="ml-auto flex flex-wrap items-center gap-2">
			{#if filterCount}
				<a
					class="chip border-primary bg-primary-tint text-on-primary-tint"
					href="{base}?{filterQuery}"
				>
					<ListFilterIcon size={16} aria-hidden="true" />{m.stats_filtered({ count: filterCount })}
				</a>
				<a class="btn-ghost" href="?{new URLSearchParams(tab === 'reading' ? { tab } : {})}">
					<X size={16} aria-hidden="true" />{m.clear_filters()}
				</a>
			{:else}
				<a class="chip print:hidden" href={base}>
					<ListFilterIcon size={16} aria-hidden="true" />{m.stats_filter_hint()}
				</a>
			{/if}
			<button class="btn-ghost print:hidden" onclick={() => window.print()}>
				<Printer size={16} aria-hidden="true" />{m.export_print()}
			</button>
		</div>
	</div>

	{#if error}
		<Alert>{error}</Alert>
	{:else if tab === 'library'}
		{#if !libStats}
			<Spinner />
		{:else}
			{@const s = libStats}
			<div class="mb-4 grid grid-cols-2 gap-3 lg:grid-cols-4">
				{@render tile(
					m.stats_works(),
					formatNumber(s.works),
					m.stats_editions({ count: s.editions })
				)}
				{@render tile(
					m.stats_copies(),
					formatNumber(s.physical_items + s.digital_items),
					m.stats_copies_split({ physical: s.physical_items, digital: s.digital_items })
				)}
				{@render tile(m.stats_creators(), formatNumber(s.creators))}
				{@render tile(m.stats_pages(), formatNumber(s.pages), m.stats_pages_note())}
			</div>
			<div class="grid gap-4 md:grid-cols-2">
				{#snippet formats()}
					<BarList
						rows={rows(
							s.formats,
							(c) => formatLabel(c.key ?? ''),
							(c) => (c.key ? link('format', c.key) : undefined)
						)}
					/>
				{/snippet}
				{@render panel(m.stats_by_format(), formats)}
				{#snippet languages()}
					<BarList rows={rows(s.languages, (c) => languageLabel(c.key))} />
				{/snippet}
				{@render panel(m.stats_by_language(), languages)}
				{#snippet subjects()}
					<BarList
						rows={rows(
							s.subjects,
							(c) => c.label ?? '',
							(c) => link('subject', c.key ?? '')
						)}
					/>
				{/snippet}
				{@render panel(m.stats_by_subject(), subjects)}
				{#snippet authors()}
					<BarList
						rows={rows(
							s.authors,
							(c) => c.label ?? '',
							(c) => link('author', c.key ?? '')
						)}
					/>
				{/snippet}
				{@render panel(m.stats_by_author(), authors)}
				{#snippet rooms()}
					<BarList
						rows={rows(
							s.rooms,
							(c) => c.label ?? m.stats_unplaced(),
							(c) => (c.key ? link('room', c.key) : link('unplaced', '1'))
						)}
					/>
				{/snippet}
				{@render panel(m.stats_by_room(), rooms)}
				{#snippet audiences()}
					<BarList
						rows={rows(s.audiences, (c) => (c.key ? audienceLabel(c.key) : m.stats_unknown()))}
					/>
				{/snippet}
				{@render panel(m.stats_by_audience(), audiences)}
				{#snippet added()}
					{#if addedPerYear}
						<ColumnChart
							categories={addedPerYear.categories}
							series={[{ label: m.stats_copies(), color: 1, values: addedPerYear.values }]}
							label={m.stats_added()}
						/>
					{:else}
						<p class="text-body-sm text-on-surface-variant">{m.stats_nothing()}</p>
					{/if}
				{/snippet}
				{@render panel(m.stats_added(), added)}
				{#snippet decades()}
					{@const d = yearSeries(s.decades)}
					{#if d}
						<ColumnChart
							categories={d.categories}
							series={[{ label: m.stats_works(), color: 1, values: d.values }]}
							label={m.stats_by_decade()}
						/>
					{:else}
						<p class="text-body-sm text-on-surface-variant">{m.stats_nothing()}</p>
					{/if}
				{/snippet}
				{@render panel(m.stats_by_decade(), decades)}
				{#snippet loans()}
					<dl class="mb-3 grid grid-cols-3 gap-2 text-center">
						{#each [[m.stats_lent_out(), s.loans.active_out], [m.stats_borrowed(), s.loans.active_in], [m.stats_overdue(), s.loans.overdue]] as [label, value] (label)}
							<div class="rounded-md bg-surface-container-low px-2 py-2">
								<dt class="text-body-sm text-on-surface-variant">{label}</dt>
								<dd class="font-headline text-title-lg tabular-nums">{value}</dd>
							</div>
						{/each}
					</dl>
					{@const y = yearSeries(s.loans.lent_per_year)}
					{#if y}
						<ColumnChart
							categories={y.categories}
							series={[{ label: m.stats_lent_out(), color: 1, values: y.values }]}
							label={m.stats_lent_per_year()}
							height={140}
						/>
					{/if}
				{/snippet}
				{@render panel(m.stats_loans(), loans)}
			</div>
		{/if}
	{:else if !readStats}
		<Spinner />
	{:else}
		{@const s = readStats}
		<div class="mb-4 grid grid-cols-2 gap-3 lg:grid-cols-4">
			{@render tile(
				m.stats_finished(),
				formatNumber(s.finished),
				year ? String(year) : m.stats_all_years()
			)}
			{@render tile(m.stats_pages_read(), formatNumber(s.pages))}
			{@render tile(
				m.stats_average_rating(),
				ratingLabel(s.average_rating),
				m.stats_rating_out_of()
			)}
			{@render tile(
				m.stats_reading_now(),
				formatNumber(s.people.reduce((n, p) => n + p.reading, 0))
			)}
		</div>
		<div class="grid gap-4 md:grid-cols-2">
			<section class="card p-4 md:col-span-2">
				{#if year}
					<h2 class="mb-3 font-headline text-title-lg text-on-surface">
						{m.stats_per_month({ year })}
					</h2>
					{#if monthSeries.length}
						<ColumnChart
							categories={months.map((i) => monthShort(i))}
							series={monthSeries}
							label={m.stats_per_month({ year })}
						/>
					{:else}
						<p class="text-body-sm text-on-surface-variant">{m.stats_nothing()}</p>
					{/if}
					{#if unknownMonth}
						<p class="mt-2 text-body-sm text-on-surface-variant">
							{m.stats_unknown_month({ count: unknownMonth })}
						</p>
					{/if}
				{:else}
					<h2 class="mb-3 font-headline text-title-lg text-on-surface">{m.stats_per_year()}</h2>
					{@const y = yearSeries(s.years)}
					{#if y}
						<ColumnChart
							categories={y.categories}
							series={[{ label: m.stats_finished(), color: 1, values: y.values }]}
							label={m.stats_per_year()}
						/>
					{:else}
						<p class="text-body-sm text-on-surface-variant">{m.stats_nothing()}</p>
					{/if}
				{/if}
			</section>

			<section class="card p-4 md:col-span-2">
				<h2 class="mb-3 font-headline text-title-lg text-on-surface">{m.stats_readers()}</h2>
				{#if s.people.length}
					<div class="overflow-x-auto">
						<table class="w-full text-left text-body-md tabular-nums">
							<thead class="text-body-sm text-on-surface-variant">
								<tr>
									<th class="py-2 pr-3 font-normal">{m.note_person()}</th>
									<th class="py-2 pr-3 text-right font-normal">{m.stats_finished()}</th>
									<th class="py-2 pr-3 text-right font-normal">{m.stats_pages_read()}</th>
									<th class="py-2 pr-3 text-right font-normal">{m.stats_average_rating()}</th>
									<th class="py-2 pr-3 text-right font-normal">{m.stats_reading_now()}</th>
									<th class="py-2 text-right font-normal">{m.stats_abandoned()}</th>
								</tr>
							</thead>
							<tbody>
								{#each s.people as p (p.person_id)}
									{@const slot = slotOf.get(p.person_id)}
									<tr class="border-t border-outline-variant">
										<th class="py-2 pr-3 font-normal">
											<span class="flex items-center gap-2">
												<span
													class="chart-swatch size-2.5 shrink-0 rounded-full"
													style="background: var(--c-chart-{slot ?? 8})"
													aria-hidden="true"
												></span>{p.name}
											</span>
										</th>
										<td class="py-2 pr-3 text-right">{formatNumber(p.finished)}</td>
										<td class="py-2 pr-3 text-right">{formatNumber(p.pages)}</td>
										<td class="py-2 pr-3 text-right">{ratingLabel(p.average_rating)}</td>
										<td class="py-2 pr-3 text-right">{formatNumber(p.reading)}</td>
										<td class="py-2 text-right">{formatNumber(p.abandoned)}</td>
									</tr>
								{/each}
							</tbody>
						</table>
					</div>
				{:else}
					<p class="text-body-sm text-on-surface-variant">{m.stats_nothing()}</p>
				{/if}
			</section>

			{#snippet authors()}
				<BarList
					rows={rows(
						s.authors,
						(c) => c.label ?? '',
						(c) => link('author', c.key ?? '')
					)}
				/>
			{/snippet}
			{@render panel(m.stats_top_authors(), authors)}
			{#snippet subjects()}
				<BarList
					rows={rows(
						s.subjects,
						(c) => c.label ?? '',
						(c) => link('subject', c.key ?? '')
					)}
				/>
			{/snippet}
			{@render panel(m.stats_top_subjects(), subjects)}
		</div>
	{/if}
</div>
