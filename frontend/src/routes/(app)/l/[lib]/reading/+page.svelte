<script lang="ts">
	import ChevronLeft from '@lucide/svelte/icons/chevron-left';
	import ChevronRight from '@lucide/svelte/icons/chevron-right';
	import ListFilterIcon from '@lucide/svelte/icons/list-filter';
	import { untrack } from 'svelte';
	import { goto } from '$app/navigation';
	import { page } from '$app/state';
	import { api, client, type Schemas } from '#lib/api/client.ts';
	import Alert from '#lib/components/Alert.svelte';
	import Segmented from '#lib/components/Segmented.svelte';
	import CalendarFeed from '#lib/components/CalendarFeed.svelte';
	import Cover from '#lib/components/Cover.svelte';
	import FilterRows from '#lib/components/FilterRows.svelte';
	import InProgress from '#lib/components/InProgress.svelte';
	import PageHead from '#lib/components/PageHead.svelte';
	import Modal from '#lib/components/Modal.svelte';
	import Spinner from '#lib/components/Spinner.svelte';
	import {
		daysBetween,
		isoDay,
		monthLabel,
		monthShort,
		parseDay,
		today,
		weekdays
	} from '#lib/dates.ts';
	import { clean, countConditions, emptyGroup, readAdvanced, type Group } from '#lib/filters.ts';
	import { errorMessage } from '#lib/i18n.ts';
	import { getLists, type WorkList } from '#lib/lists.ts';
	import { getLocations, type LocationTree } from '#lib/locations.ts';
	import { m } from '#lib/paraglide/messages.js';
	import { getPeople, type Person } from '#lib/people.ts';
	import type { PageProps } from './$types';

	let { data }: PageProps = $props();
	const lib = $derived(data.library);

	type Row = Schemas['ReadingView'];
	type Mode = 'month' | 'year' | 'timeline';

	// ------------------------------------------------------------ state in the URL
	const params = $derived(page.url.searchParams);
	const now = new Date();
	const mode = $derived((params.get('view') ?? 'month') as Mode);
	const year = $derived(Number(params.get('y')) || now.getFullYear());
	const month = $derived(params.has('m') ? Number(params.get('m')) : now.getMonth());
	const personIds = $derived(params.getAll('person'));
	const advanced = $derived(readAdvanced(params));
	const filterCount = $derived(countConditions(clean(advanced)));

	function setParams(changes: Record<string, string | string[] | null>) {
		const url = new URL(page.url.href);
		for (const [k, v] of Object.entries(changes)) {
			url.searchParams.delete(k);
			for (const x of Array.isArray(v) ? v : v !== null ? [v] : []) url.searchParams.append(k, x);
		}
		void goto(url.pathname + url.search, { replace: true });
	}

	function step(delta: number) {
		if (mode === 'month') {
			const d = new Date(year, month + delta, 1);
			setParams({ y: String(d.getFullYear()), m: String(d.getMonth()) });
		} else setParams({ y: String(year + delta) });
	}

	const range = $derived(
		mode === 'month'
			? { start: isoDay(new Date(year, month, 1)), end: isoDay(new Date(year, month + 1, 0)) }
			: { start: `${year}-01-01`, end: `${year}-12-31` }
	);

	// ------------------------------------------------------------ data
	let rows = $state<Row[] | null>(null);
	let people = $state<Person[]>([]);
	let error = $state('');
	$effect(() => {
		getPeople(lib.id)
			.then((p) => (people = p))
			.catch(() => (people = []));
	});

	let seq = 0;
	$effect(() => {
		const query = {
			start: range.start,
			end: range.end,
			person_id: personIds,
			filter: filterCount ? JSON.stringify(clean(advanced)) : undefined
		};
		const n = ++seq;
		rows = null;
		untrack(async () => {
			try {
				const r = await api(
					client.GET('/api/v1/libraries/{library_id}/readings/overview', {
						params: { path: { library_id: lib.id }, query }
					})
				);
				if (n === seq) rows = r;
			} catch (e) {
				error = errorMessage(e);
			}
		});
	});

	const household = $derived(people.filter((p) => p.kind === 'household'));
	const name = (id: string) => people.find((p) => p.id === id)?.name ?? '?';
	const togglePerson = (id: string) =>
		setParams({
			person: personIds.includes(id) ? personIds.filter((x) => x !== id) : [...personIds, id]
		});

	const finished = $derived((rows ?? []).filter((r) => r.reading.status === 'finished'));
	const precision = (r: Row) => r.reading.finished_precision ?? 'day';

	// ------------------------------------------------------------ month grid
	const cells = $derived.by(() => {
		const first = new Date(year, month, 1);
		const offset = (first.getDay() + 6) % 7; // Monday first
		const days = new Date(year, month + 1, 0).getDate();
		return Array.from({ length: Math.ceil((offset + days) / 7) * 7 }, (_, i) => {
			const day = i - offset + 1;
			return day >= 1 && day <= days ? isoDay(new Date(year, month, day)) : null;
		});
	});
	const byDay = $derived(
		finished.reduce<Record<string, Row[]>>((acc, r) => {
			if (precision(r) === 'day' && r.reading.finished_on)
				(acc[r.reading.finished_on] ??= []).push(r);
			return acc;
		}, {})
	);
	const vague = $derived(
		finished.filter((r) => precision(r) !== 'day' && (mode !== 'year' || precision(r) === 'year'))
	);
	const todayIso = today();

	// ------------------------------------------------------------ year
	const byMonth = $derived(
		finished.reduce<Record<number, Row[]>>((acc, r) => {
			if (r.reading.finished_on && precision(r) !== 'year')
				(acc[parseDay(r.reading.finished_on).getMonth()] ??= []).push(r);
			return acc;
		}, {})
	);

	// ------------------------------------------------------------ timeline
	const yearDays = $derived(daysBetween(`${year}-01-01`, `${year}-12-31`) + 1);
	function bar(r: Row): { left: number; width: number } {
		const s = r.reading;
		const from = s.started_on ?? s.finished_on ?? todayIso;
		const to = s.finished_on ?? (s.status === 'reading' ? todayIso : from);
		const a = Math.max(0, daysBetween(`${year}-01-01`, from));
		const b = Math.min(yearDays - 1, daysBetween(`${year}-01-01`, to));
		return { left: (a / yearDays) * 100, width: (Math.max(1, b - a + 1) / yearDays) * 100 };
	}
	const lanes = $derived.by(() => {
		const map = new Map<string, Row[]>();
		for (const r of rows ?? [])
			for (const p of r.reading.participants ?? []) {
				if (personIds.length && !personIds.includes(p.person_id)) continue;
				map.set(p.person_id, [...(map.get(p.person_id) ?? []), r]);
			}
		const start = (r: Row) => r.reading.started_on ?? r.reading.finished_on ?? '';
		for (const items of map.values()) items.sort((a, b) => start(a).localeCompare(start(b)));
		return [...map.entries()].sort((a, b) => name(a[0]).localeCompare(name(b[0])));
	});
	const tones = ['bg-petal', 'bg-primary', 'bg-success', 'bg-accent'];

	// ------------------------------------------------------------ filter
	let filterOpen = $state(false);
	let draft = $state<Group>(emptyGroup());
	let lists = $state<WorkList[]>([]);
	let locations = $state<LocationTree | null>(null);
	async function openFilter() {
		draft = structuredClone($state.snapshot(advanced)) as Group;
		if (!draft.items.length) draft.items.push({ field: 'creator', values: [], negate: false });
		filterOpen = true;
		[lists, locations] = await Promise.all([
			getLists(lib.id).catch(() => []),
			getLocations(lib.id).catch(() => null)
		]);
	}
	function applyFilter() {
		const g = clean($state.snapshot(draft) as Group);
		setParams({ f: g.items.length ? JSON.stringify(g) : null });
		filterOpen = false;
	}

	const MODES: [Mode, () => string][] = [
		['month', m.calendar_month],
		['year', m.calendar_year],
		['timeline', m.timeline]
	];
	const title = $derived(mode === 'month' ? monthLabel(year, month) : String(year));
</script>

<svelte:head><title>{m.nav_reading()} · {lib.name} · Polica</title></svelte:head>

{#snippet thumb(r: Row, cls = 'w-10')}
	<a
		href="/l/{lib.id}/works/{r.work.id}"
		class="block shrink-0 {cls}"
		title="{r.work.title} – {(r.reading.participants ?? [])
			.map((p) => name(p.person_id))
			.join(', ')}"
	>
		<Cover libraryId={lib.id} coverId={r.work.cover_id} title={r.work.title} size="200" />
	</a>
{/snippet}

<div class="page">
	<PageHead
		title={m.nav_reading()}
		meta={rows === null ? undefined : m.calendar_finished_count({ count: finished.length })}
	>
		<button
			class="btn-ghost btn-head"
			aria-pressed={filterCount > 0}
			aria-label={m.filters()}
			onclick={openFilter}
		>
			<ListFilterIcon size={20} aria-hidden="true" />
			<span class="btn-head-text">{m.filters()}</span>
			{#if filterCount}<span class="badge bg-primary-tint text-on-primary-tint">
					{filterCount}
				</span>{/if}
		</button>
		<CalendarFeed libraryId={lib.id} />
	</PageHead>
	<InProgress libraryId={lib.id} books={data.books} />

	<div class="mb-2 flex flex-wrap items-center justify-between gap-x-3 gap-y-2 md:mb-3">
		<Segmented
			tabs
			label={m.nav_reading()}
			options={MODES.map(([value, l]) => ({ value, label: l() }))}
			value={mode}
			onchange={(v) => setParams({ view: v === 'month' ? null : v })}
		/>
		<div class="flex items-center justify-between gap-1 max-sm:w-full">
			<button class="btn-icon" aria-label={m.previous()} onclick={() => step(-1)}>
				<ChevronLeft size={20} />
			</button>
			<h2 class="min-w-32 text-center font-headline text-title-lg capitalize" aria-live="polite">
				{title}
			</h2>
			<button class="btn-icon" aria-label={m.next()} onclick={() => step(1)}>
				<ChevronRight size={20} />
			</button>
		</div>
	</div>
	{#if household.length > 1}
		<div class="chip-row mb-2 md:mb-3">
			{#each household as p (p.id)}
				<button
					class="chip"
					aria-pressed={personIds.includes(p.id)}
					onclick={() => togglePerson(p.id)}
				>
					{p.name}
				</button>
			{/each}
		</div>
	{/if}

	{#if error}
		<Alert>{error}</Alert>
	{:else if rows === null}
		<Spinner />
	{:else}
		{#if mode === 'month'}
			<div>
				<div
					class="grid grid-cols-7 gap-px overflow-hidden rounded-lg border border-outline-variant bg-outline-variant"
				>
					{#each weekdays() as d (d)}
						<div
							class="bg-surface-container-low px-1 py-1.5 text-label-sm text-on-surface-variant uppercase sm:px-2"
						>
							{d}
						</div>
					{/each}
					{#each cells as day, i (i)}
						<div
							class="min-h-16 min-w-0 bg-surface p-1 sm:min-h-28 sm:p-1.5 {day === todayIso
								? 'ring-2 ring-primary ring-inset'
								: ''} {day ? '' : 'bg-surface-container-low/60'}"
						>
							{#if day}
								<div class="text-label-md text-on-surface-variant tabular-nums">
									{parseDay(day).getDate()}
								</div>
								<div class="mt-1 flex flex-wrap gap-1">
									{#each byDay[day] ?? [] as r (r.reading.id)}{@render thumb(
											r,
											'w-6 sm:w-10'
										)}{/each}
								</div>
							{/if}
						</div>
					{/each}
				</div>
			</div>
		{:else if mode === 'year'}
			<div class="grid gap-3 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4">
				{#each Array.from({ length: 12 }, (_, i) => i) as mo (mo)}
					<button
						class="flex min-h-36 flex-col rounded-lg border border-outline-variant bg-surface p-3 text-left hover:bg-surface-container-low"
						onclick={() => setParams({ view: null, m: String(mo) })}
					>
						<span class="flex items-baseline justify-between">
							<span class="font-headline text-title-md capitalize">{monthShort(mo)}</span>
							<span class="text-label-md text-on-surface-variant tabular-nums">
								{(byMonth[mo] ?? []).length || ''}
							</span>
						</span>
						<span class="mt-2 flex flex-wrap gap-1">
							{#each (byMonth[mo] ?? []).slice(0, 12) as r (r.reading.id)}
								<span class="w-8">
									<Cover
										libraryId={lib.id}
										coverId={r.work.cover_id}
										title={r.work.title}
										size="200"
									/>
								</span>
							{/each}
						</span>
					</button>
				{/each}
			</div>
		{:else}
			{#if lanes.length === 0}
				<p class="text-body-md text-on-surface-variant">{m.calendar_nothing()}</p>
			{:else}
				<div class="overflow-x-auto">
					<div class="min-w-[48rem]">
						<div
							class="ml-32 grid grid-cols-12 border-b border-outline-variant pb-1 text-label-sm text-on-surface-variant"
						>
							{#each Array.from({ length: 12 }, (_, i) => i) as mo (mo)}<span class="capitalize">
									{monthShort(mo)}
								</span>{/each}
						</div>
						{#each lanes as [pid, items], li (pid)}
							<div class="flex items-start border-b border-outline-variant py-2">
								<div class="w-32 shrink-0 truncate pr-2 text-label-lg">{name(pid)}</div>
								<div class="relative flex-1" style="height: {Math.max(1, items.length) * 36}px">
									{#each items as r, i (r.reading.id)}
										{@const b = bar(r)}
										{@const late = b.left > 65}
										<a
											href="/l/{lib.id}/works/{r.work.id}"
											class="group absolute inset-x-0 h-8 rounded-sm hover:bg-surface-container-low"
											style="top: {i * 36}px"
											title={r.work.title}
										>
											<!-- Title above the bar, so short readings stay legible. -->
											<span
												class="absolute top-0 max-w-[50%] truncate text-label-sm text-on-surface group-hover:underline {late
													? 'text-right'
													: ''}"
												style={late
													? `right: ${Math.max(0, 100 - b.left - b.width)}%`
													: `left: ${b.left}%`}
											>
												{r.work.title}
											</span>
											<span
												class="absolute top-5 h-2.5 rounded-full {tones[li % tones.length]} {r
													.reading.status === 'reading'
													? 'opacity-60'
													: ''}"
												style="left: {b.left}%; width: max({b.width}%, 0.625rem)"
											></span>
										</a>
									{/each}
								</div>
							</div>
						{/each}
					</div>
				</div>
			{/if}
		{/if}

		{#if mode !== 'timeline' && vague.length}
			<h3 class="mt-6 mb-2 text-title-md">{m.calendar_without_day()}</h3>
			<div class="flex flex-wrap gap-2">
				{#each vague as r (r.reading.id)}{@render thumb(r, 'w-12')}{/each}
			</div>
		{/if}
	{/if}
</div>

<Modal bind:open={filterOpen} title={m.filters()} description={m.filter_more_text()} wide>
	<div class="mb-4 flex flex-wrap items-center gap-2 text-body-md">
		<span>{m.filter_show_books_matching()}</span>
		<select class="input min-h-9 w-auto py-1" aria-label={m.filter_match()} bind:value={draft.op}>
			<option value="and">{m.filter_all()}</option>
			<option value="or">{m.filter_any()}</option>
		</select>
	</div>
	<FilterRows group={draft} libraryId={lib.id} {lists} {locations} {people} />
	{#snippet footer()}
		<button class="btn-ghost mr-auto" onclick={() => (draft = emptyGroup())}>
			{m.clear_filters()}
		</button>
		<button class="btn-ghost" onclick={() => (filterOpen = false)}>{m.cancel()}</button>
		<button class="btn-primary" onclick={applyFilter}>{m.filter_apply()}</button>
	{/snippet}
</Modal>
