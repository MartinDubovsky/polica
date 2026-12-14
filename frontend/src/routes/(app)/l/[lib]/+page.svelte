<script lang="ts">
	import ArrowDownWideNarrow from '@lucide/svelte/icons/arrow-down-wide-narrow';
	import ArrowUpNarrowWide from '@lucide/svelte/icons/arrow-up-narrow-wide';
	import ChartColumn from '@lucide/svelte/icons/chart-column';
	import Columns3 from '@lucide/svelte/icons/columns-3';
	import Download from '@lucide/svelte/icons/download';
	import LayoutGrid from '@lucide/svelte/icons/layout-grid';
	import ListFilterIcon from '@lucide/svelte/icons/list-filter';
	import Plus from '@lucide/svelte/icons/plus';
	import Rows3 from '@lucide/svelte/icons/rows-3';
	import X from '@lucide/svelte/icons/x';
	import { createWindowVirtualizer } from '@tanstack/svelte-virtual';
	import { DropdownMenu } from 'bits-ui';
	import { untrack } from 'svelte';
	import { goto } from '$app/navigation';
	import { page } from '$app/state';
	import { api, client, type Schemas } from '#lib/api/client.ts';
	import BulkBar from '#lib/components/BulkBar.svelte';
	import Cover from '#lib/components/Cover.svelte';
	import EmptyState from '#lib/components/EmptyState.svelte';
	import ExportDialog from '#lib/components/ExportDialog.svelte';
	import FacetFilter from '#lib/components/FacetFilter.svelte';
	import FilterRows from '#lib/components/FilterRows.svelte';
	import FormatIcon from '#lib/components/FormatIcon.svelte';
	import ListFilter from '#lib/components/ListFilter.svelte';
	import ReadFilter from '#lib/components/ReadFilter.svelte';
	import Modal from '#lib/components/Modal.svelte';
	import Spinner from '#lib/components/Spinner.svelte';
	import ViewPills from '#lib/components/ViewPills.svelte';
	import {
		clean,
		compose,
		countConditions,
		decompose,
		emptyGroup,
		QUICK_PARAMS,
		readAdvanced,
		readQuick,
		type Group
	} from '#lib/filters.ts';
	import { audienceLabel, books, errorMessage, FORMATS, formatLabel } from '#lib/i18n.ts';
	import { canEdit } from '#lib/library.svelte.ts';
	import { getLists, type WorkList } from '#lib/lists.ts';
	import { getLocations, type LocationTree } from '#lib/locations.ts';
	import { m } from '#lib/paraglide/messages.js';
	import { getPeople, type Person } from '#lib/people.ts';
	import { toast } from '#lib/toasts.svelte.ts';
	import type { PageProps } from './$types';

	let { data }: PageProps = $props();
	const lib = $derived(data.library);

	type Card = Schemas['WorkCard'];
	type Sort = 'title' | 'added' | 'year' | 'author' | 'list';
	const PAGE = 120;

	// ------------------------------------------------------------ filters in the URL
	const params = $derived(page.url.searchParams);
	const quick = $derived(readQuick(params));
	const advanced = $derived(readAdvanced(params));
	const tree = $derived(compose(quick, advanced));
	const advancedCount = $derived(countConditions(clean(advanced)));
	const singleList = $derived(quick.lists.length === 1 ? quick.lists[0]! : null);
	const sortParam = $derived((params.get('sort') ?? 'title') as Sort);
	const sort = $derived<Sort>(sortParam === 'list' && !singleList ? 'title' : sortParam);
	const desc = $derived(params.get('desc') === '1');
	const view = $derived(params.get('view') === 'table' ? 'table' : 'grid');
	const filtered = $derived(tree.items.length > 0);
	let exporting = $state(false);
	// the filter as URL parameters, for pages that use the same filter (statistics, export)
	const filterQuery = $derived.by(() => {
		const q = new URLSearchParams();
		for (const k of QUICK_PARAMS) for (const v of params.getAll(k)) q.append(k, v);
		const s = q.toString();
		return s ? `?${s}` : '';
	});

	function setParams(changes: Record<string, string | string[] | null>) {
		const url = new URL(page.url.href);
		for (const [name, value] of Object.entries(changes)) {
			url.searchParams.delete(name);
			for (const v of Array.isArray(value) ? value : value ? [value] : [])
				url.searchParams.append(name, v);
		}
		void goto(url.pathname + url.search, { replace: true, reset: false });
	}
	const setParam = (name: string, value: string | string[] | null) => setParams({ [name]: value });

	function toggleFormat(f: string) {
		setParam(
			'format',
			quick.formats.includes(f) ? quick.formats.filter((x) => x !== f) : [...quick.formats, f]
		);
	}

	function clearFilters() {
		setParams(Object.fromEntries(QUICK_PARAMS.map((p) => [p, null])));
	}

	// ------------------------------------------------------------ choices for the filters
	let locations = $state<LocationTree | null>(null);
	let lists = $state<WorkList[]>([]);
	let people = $state<Person[]>([]);
	const rooms = $derived(locations?.rooms ?? []);
	const currentList = $derived(lists.find((l) => l.id === singleList) ?? null);
	const loadLists = () =>
		getLists(lib.id)
			.then((l) => (lists = l))
			.catch(() => (lists = []));
	$effect(() => {
		getLocations(lib.id)
			.then((t) => (locations = t))
			.catch(() => (locations = null));
		void loadLists();
		getPeople(lib.id)
			.then((p) => (people = p))
			.catch(() => (people = []));
	});
	const shelfName = $derived.by(() => {
		for (const r of rooms)
			for (const b of r.bookcases)
				for (const s of b.shelves)
					if (s.id === quick.shelf) return `${r.name} › ${b.name} › ${s.name}`;
		return null;
	});

	// ------------------------------------------------------------ more filters
	let moreOpen = $state(false);
	let draft = $state<Group>(emptyGroup());
	function openMore() {
		draft = structuredClone($state.snapshot(advanced)) as Group;
		if (!draft.items.length) draft.items.push({ field: 'creator', values: [], negate: false });
		moreOpen = true;
	}
	function applyMore() {
		const g = clean($state.snapshot(draft) as Group);
		setParam('f', g.items.length ? JSON.stringify(g) : null);
		moreOpen = false;
	}

	// ------------------------------------------------------------ saved views
	function applyView(v: Schemas['ViewOut']) {
		const url = new URL(page.url.pathname, page.url.origin);
		for (const [k, vals] of Object.entries(decompose(v.filter as Group | null)))
			for (const x of vals) url.searchParams.append(k, x);
		if (v.sort !== 'title') url.searchParams.set('sort', v.sort);
		if (v.descending) url.searchParams.set('desc', '1');
		if (v.mode === 'table') url.searchParams.set('view', 'table');
		const cols = v.columns.filter((c): c is Column => (COLUMNS as readonly string[]).includes(c));
		if (cols.length) {
			columns = cols;
			localStorage.setItem('polica.columns', JSON.stringify(cols));
		}
		void goto(url.pathname + url.search, { replace: true, reset: false });
	}

	// ------------------------------------------------------------ paged data
	let total = $state<number | null>(null);
	let pages = $state<Record<number, Card[]>>({});
	let generation = 0;
	const inflight = new Set<number>();

	const query = $derived({
		filter: tree.items.length ? JSON.stringify(tree) : undefined,
		list: sort === 'list' && singleList ? [singleList] : [],
		sort,
		desc: desc || undefined
	});
	const reload = () => {
		generation++;
		inflight.clear();
		pages = {};
		void fetchPage(0, generation);
	};

	async function fetchPage(index: number, gen: number) {
		if (inflight.has(index) || pages[index]) return;
		inflight.add(index);
		try {
			const res = await api(
				client.GET('/api/v1/libraries/{library_id}/browse', {
					params: {
						path: { library_id: lib.id },
						query: { ...query, limit: PAGE, offset: index * PAGE }
					}
				})
			);
			if (gen !== generation) return;
			total = res.total;
			pages[index] = res.items;
		} catch (e) {
			if (gen === generation) toast(errorMessage(e), { tone: 'error' });
		} finally {
			inflight.delete(index);
		}
	}

	// Reset when the filters change.
	$effect(() => {
		void JSON.stringify(query);
		generation++;
		inflight.clear();
		pages = {};
		total = null;
		selected = new Set();
		const gen = generation;
		untrack(() => fetchPage(0, gen));
	});

	const seriesName = $derived(
		quick.series.length
			? (pages[0]?.find((w) => w.series_id === quick.series[0])?.series_name ?? null)
			: null
	);
	const itemAt = (i: number): Card | undefined => pages[Math.floor(i / PAGE)]?.[i % PAGE];

	// ------------------------------------------------------------ layout + virtualisation
	let listEl: HTMLDivElement | undefined = $state();
	let width = $state(0);
	const gap = 16;
	const cols = $derived(
		view === 'table'
			? 1
			: Math.max(2, Math.floor((width + gap) / ((width < 640 ? 140 : 164) + gap)))
	);
	const cardWidth = $derived(view === 'table' ? width : (width - gap * (cols - 1)) / cols);
	const rowHeight = $derived(view === 'table' ? 64 : Math.round(cardWidth * 1.5 + 76 + gap));
	const rowCount = $derived(total ? Math.ceil(total / cols) : 0);

	const virtualizer = createWindowVirtualizer<HTMLDivElement>({
		count: 0,
		estimateSize: () => 280,
		overscan: 3
	});

	$effect(() => {
		const options = {
			count: rowCount,
			estimateSize: () => rowHeight,
			scrollMargin: listEl?.offsetTop ?? 0
		};
		// setOptions updates the store; reading it here would loop.
		untrack(() => {
			$virtualizer.setOptions(options);
			$virtualizer.measure();
		});
	});

	const rows = $derived($virtualizer.getVirtualItems());

	// Load the pages that the visible rows need.
	$effect(() => {
		if (!rows.length || total === null) return;
		const first = rows[0]!.index * cols;
		const last = Math.min(total - 1, (rows[rows.length - 1]!.index + 1) * cols - 1);
		const gen = generation;
		untrack(() => {
			for (let p = Math.floor(first / PAGE); p <= Math.floor(last / PAGE); p++)
				void fetchPage(p, gen);
		});
	});

	// ------------------------------------------------------------ table columns
	const COLUMNS = ['authors', 'series', 'year', 'formats', 'copies', 'audience'] as const;
	type Column = (typeof COLUMNS)[number];
	const columnLabel: Record<Column, () => string> = {
		authors: m.col_authors,
		series: m.col_series,
		year: m.col_year,
		formats: m.col_formats,
		copies: m.col_copies,
		audience: m.col_audience
	};
	let columns = $state<Column[]>(
		JSON.parse(localStorage.getItem('polica.columns') ?? 'null') ?? [
			'authors',
			'series',
			'year',
			'formats',
			'copies'
		]
	);
	function toggleColumn(c: Column) {
		columns = columns.includes(c)
			? columns.filter((x) => x !== c)
			: COLUMNS.filter((x) => x === c || columns.includes(x));
		localStorage.setItem('polica.columns', JSON.stringify(columns));
	}

	// ------------------------------------------------------------ selection + bulk actions
	let selected = $state(new Set<string>());

	function toggleSelect(id: string) {
		const next = new Set(selected);
		if (next.has(id)) next.delete(id);
		else next.add(id);
		selected = next;
	}

	async function createList(name: string): Promise<WorkList> {
		const l = await api(
			client.POST('/api/v1/libraries/{library_id}/lists', {
				params: { path: { library_id: lib.id } },
				body: { name, personal: !canEdit() }
			})
		);
		await loadLists();
		return l;
	}

	const sortLabels = $derived<[Sort, string][]>([
		['title', m.sort_title()],
		['author', m.sort_author()],
		['year', m.sort_year()],
		['added', m.sort_added()],
		...(singleList ? [['list', m.sort_list()] as [Sort, string]] : [])
	]);
</script>

<svelte:head><title>{m.nav_library()} · {lib.name} · Polica</title></svelte:head>

<div class="page">
	<div class="mb-5 flex flex-wrap items-end justify-between gap-4">
		<div class="min-w-0">
			{#if currentList}
				<p class="text-label-lg text-on-surface-variant">
					<a class="hover:underline" href="/l/{lib.id}/lists">{m.nav_lists()}</a>
				</p>
				<h1 class="text-display-sm text-on-surface md:text-display-lg">{currentList.name}</h1>
				{#if currentList.description}
					<p class="mt-1 max-w-prose text-body-md text-on-surface-variant">
						{currentList.description}
					</p>
				{/if}
			{:else}
				<h1 class="text-display-sm text-on-surface md:text-display-lg">{m.nav_library()}</h1>
			{/if}
			<p class="mt-1 text-body-md text-on-surface-variant tabular-nums" aria-live="polite">
				{#if total !== null}{books(total)}{#if quick.q}&nbsp;· {m.search_for({
							q: quick.q
						})}{/if}{/if}
			</p>
		</div>
		<div class="flex flex-wrap items-center gap-2">
			<a class="btn-ghost" href="/l/{lib.id}/stats{filterQuery}">
				<ChartColumn size={18} aria-hidden="true" />{m.nav_stats()}
			</a>
			<button class="btn-ghost" onclick={() => (exporting = true)}>
				<Download size={18} aria-hidden="true" />{m.export_button()}
			</button>
			{#if canEdit()}
				<a class="btn-primary" href="/l/{lib.id}/add">
					<Plus size={18} aria-hidden="true" />{m.add_book()}
				</a>
			{/if}
		</div>
	</div>

	<ViewPills
		libraryId={lib.id}
		current={{ filter: tree, sort, descending: desc, mode: view, columns }}
		onapply={applyView}
	/>

	<!-- Filters -->
	<div class="mb-5 flex flex-wrap items-center gap-2" role="toolbar" aria-label={m.filters()}>
		<div
			class="relative -mx-4 flex min-w-0 flex-nowrap items-center gap-2 overflow-x-auto px-4 pb-1 sm:mx-0 sm:flex-wrap sm:overflow-visible sm:px-0 sm:pb-0 [&>*]:shrink-0"
		>
			{#each FORMATS as f (f)}
				<button
					class="chip"
					aria-pressed={quick.formats.includes(f)}
					onclick={() => toggleFormat(f)}
				>
					<FormatIcon format={f} />
					{formatLabel(f)}
				</button>
			{/each}
			<FacetFilter
				libraryId={lib.id}
				facet="creator"
				label={m.filter_field_creator()}
				values={quick.authors}
				onchange={(v) => setParam('author', v)}
			/>
			<FacetFilter
				libraryId={lib.id}
				facet="subject"
				label={m.filter_field_subject()}
				values={quick.subjects}
				onchange={(v) => setParam('subject', v)}
			/>
			{#if rooms.length}
				<select
					class="chip pr-8"
					aria-label={m.filter_room()}
					value={quick.room}
					onchange={(e) => setParam('room', e.currentTarget.value || null)}
				>
					<option value="">{m.filter_any_room()}</option>
					{#each rooms as r (r.id)}<option value={r.id}>{r.name}</option>{/each}
				</select>
			{/if}
			<ListFilter
				{lists}
				include={quick.lists}
				exclude={quick.notLists}
				any={quick.listsAny}
				manageHref="/l/{lib.id}/lists"
				onchange={(v) =>
					setParams({ list: v.include, xlist: v.exclude, listop: v.any ? 'or' : null })}
			/>
			<ReadFilter
				{people}
				state={quick.readState}
				person={quick.readPerson}
				onchange={(s, p) => setParams({ rs: s || null, rp: s ? p || null : null })}
			/>
			<button
				class="chip"
				aria-pressed={quick.unplaced}
				onclick={() => setParam('unplaced', quick.unplaced ? null : '1')}
			>
				{m.filter_unplaced()}
			</button>
			{#if quick.shelf}
				<button class="chip" aria-pressed="true" onclick={() => setParam('shelf', null)}>
					{shelfName ?? m.filter_one_shelf()}<X size={14} aria-hidden="true" />
				</button>
			{/if}
			{#if quick.series.length}
				<button class="chip" aria-pressed="true" onclick={() => setParam('series', null)}>
					{seriesName ?? m.filter_field_series()}<X size={14} aria-hidden="true" />
				</button>
			{/if}
			<button class="chip" aria-pressed={advancedCount > 0} onclick={openMore}>
				<ListFilterIcon size={16} aria-hidden="true" />{m.filter_more()}
				{#if advancedCount}<span class="tabular-nums">({advancedCount})</span>{/if}
			</button>
			{#if filtered}
				<button class="btn-ghost min-h-8 px-2 text-label-md" onclick={clearFilters}>
					<X size={16} aria-hidden="true" />{m.clear_filters()}
				</button>
			{/if}
		</div>

		<div class="ml-auto flex items-center gap-1">
			<select
				class="chip pr-8"
				aria-label={m.sort_by()}
				value={sort}
				onchange={(e) =>
					setParam('sort', e.currentTarget.value === 'title' ? null : e.currentTarget.value)}
			>
				{#each sortLabels as [value, label] (value)}<option {value}>{label}</option>{/each}
			</select>
			<button
				class="btn-icon"
				aria-label={desc ? m.sort_desc() : m.sort_asc()}
				title={desc ? m.sort_desc() : m.sort_asc()}
				onclick={() => setParam('desc', desc ? null : '1')}
			>
				{#if desc}<ArrowDownWideNarrow size={20} />{:else}<ArrowUpNarrowWide size={20} />{/if}
			</button>
			<div
				class="flex rounded-md border border-outline-variant p-0.5"
				role="group"
				aria-label={m.view_mode()}
			>
				<button
					class="btn-icon size-8"
					aria-pressed={view === 'grid'}
					aria-label={m.view_grid()}
					class:bg-primary-tint={view === 'grid'}
					onclick={() => setParam('view', null)}
				>
					<LayoutGrid size={18} />
				</button>
				<button
					class="btn-icon size-8"
					aria-pressed={view === 'table'}
					aria-label={m.view_table()}
					class:bg-primary-tint={view === 'table'}
					onclick={() => setParam('view', 'table')}
				>
					<Rows3 size={18} />
				</button>
			</div>
			{#if view === 'table'}
				<DropdownMenu.Root>
					<DropdownMenu.Trigger class="btn-icon" aria-label={m.columns()} title={m.columns()}>
						<Columns3 size={20} />
					</DropdownMenu.Trigger>
					<DropdownMenu.Portal>
						<DropdownMenu.Content
							class="z-50 min-w-48 rounded-md border border-outline-variant bg-surface p-1 shadow-pop"
							align="end"
							sideOffset={6}
						>
							{#each COLUMNS as c (c)}
								<DropdownMenu.CheckboxItem
									checked={columns.includes(c)}
									onCheckedChange={() => toggleColumn(c)}
									closeOnSelect={false}
									class="flex cursor-pointer items-center gap-2 rounded-sm px-3 py-2 text-body-md data-highlighted:bg-surface-container-low"
								>
									{#snippet children({ checked })}
										<span
											class="inline-flex size-4 items-center justify-center rounded-[4px] border border-outline {checked
												? 'border-primary-deep bg-primary-deep text-on-primary-deep'
												: ''}"
										>
											{checked ? '✓' : ''}
										</span>
										{columnLabel[c]()}
									{/snippet}
								</DropdownMenu.CheckboxItem>
							{/each}
						</DropdownMenu.Content>
					</DropdownMenu.Portal>
				</DropdownMenu.Root>
			{/if}
		</div>
	</div>

	{#if selected.size > 0}
		<BulkBar
			libraryId={lib.id}
			selected={[...selected]}
			{lists}
			{currentList}
			onclear={() => (selected = new Set())}
			ondone={() => {
				reload();
				void loadLists();
			}}
			onnewlist={createList}
		/>
	{/if}

	<div bind:clientWidth={width}>
		{#if total === null}
			<Spinner />
		{:else if total === 0}
			{#if filtered}
				<EmptyState title={m.no_results()} text={m.no_results_text()}>
					<button class="btn-outline" onclick={clearFilters}>{m.clear_filters()}</button>
				</EmptyState>
			{:else}
				<EmptyState title={m.library_empty()} text={m.library_empty_text()}>
					{#if canEdit()}
						<a class="btn-primary" href="/l/{lib.id}/add">{m.add_first_book()}</a>
					{/if}
				</EmptyState>
			{/if}
		{:else}
			{#if view === 'table'}
				<div
					class="hidden grid-cols-[2.5rem_3rem_minmax(0,2fr)_repeat(var(--cols),minmax(0,1fr))] items-center gap-3 border-b border-outline-variant px-2 pb-2 text-label-sm text-on-surface-variant uppercase md:grid"
					style="--cols: {columns.length}"
				>
					<span></span><span></span><span>{m.col_title()}</span>
					{#each columns as c (c)}<span>{columnLabel[c]()}</span>{/each}
				</div>
			{/if}
			<div
				bind:this={listEl}
				class="relative w-full"
				style="height: {$virtualizer.getTotalSize()}px"
			>
				{#each rows as row (row.key)}
					<div
						class="absolute top-0 left-0 w-full"
						style="height: {row.size}px; transform: translateY({row.start -
							$virtualizer.options.scrollMargin}px)"
					>
						{#if view === 'grid'}
							<div class="grid gap-4" style="grid-template-columns: repeat({cols}, minmax(0, 1fr))">
								{#each Array.from({ length: cols }, (_, c) => row.index * cols + c) as i (i)}
									{#if i < (total ?? 0)}
										{@const w = itemAt(i)}
										{#if w}
											<div class="group relative">
												<a
													href="/l/{lib.id}/works/{w.id}"
													class="block rounded-lg transition-transform duration-180 ease-gentle hover:-translate-y-0.5"
												>
													<Cover libraryId={lib.id} coverId={w.cover_id} title={w.title} />
													<div class="mt-2 px-0.5">
														<div class="line-clamp-2 font-headline text-title-md text-on-surface">
															{w.title}
														</div>
														<div
															class="mt-0.5 flex items-center gap-1.5 text-body-sm text-on-surface-variant"
														>
															<span class="truncate">{w.authors.join(', ')}</span>
															{#each w.formats.filter((f) => f !== 'print_book') as f (f)}<FormatIcon
																	format={f}
																/>{/each}
														</div>
													</div>
												</a>
												{#if canEdit()}
													<input
														type="checkbox"
														class="absolute top-2 left-2 size-5 cursor-pointer accent-primary-deep opacity-0 group-hover:opacity-100 checked:opacity-100 focus:opacity-100"
														aria-label={m.select_book({ title: w.title })}
														checked={selected.has(w.id)}
														onchange={() => toggleSelect(w.id)}
													/>
												{/if}
											</div>
										{:else}
											<div>
												<div
													class="aspect-[2/3] animate-pulse rounded-cover bg-surface-container-low"
												></div>
												<div
													class="mt-2 h-4 w-3/4 animate-pulse rounded bg-surface-container-low"
												></div>
											</div>
										{/if}
									{/if}
								{/each}
							</div>
						{:else}
							{@const w = itemAt(row.index)}
							{#if w}
								<div
									class="grid h-full grid-cols-[2.5rem_3rem_minmax(0,1fr)] items-center gap-3 border-b border-outline-variant px-2 hover:bg-surface-container-low md:grid-cols-[2.5rem_3rem_minmax(0,2fr)_repeat(var(--cols),minmax(0,1fr))]"
									style="--cols: {columns.length}"
								>
									{#if canEdit()}
										<input
											type="checkbox"
											class="size-4 cursor-pointer accent-primary-deep"
											aria-label={m.select_book({ title: w.title })}
											checked={selected.has(w.id)}
											onchange={() => toggleSelect(w.id)}
										/>
									{:else}<span></span>{/if}
									<Cover
										libraryId={lib.id}
										coverId={w.cover_id}
										title={w.title}
										size="200"
										class="w-9"
									/>
									<a href="/l/{lib.id}/works/{w.id}" class="min-w-0">
										<div class="truncate text-label-lg text-on-surface">{w.title}</div>
										<div class="truncate text-body-sm text-on-surface-variant md:hidden">
											{w.authors.join(', ')}
										</div>
									</a>
									{#each columns as c (c)}
										<div class="hidden truncate text-body-md text-on-surface-variant md:block">
											{#if c === 'authors'}{w.authors.join(', ')}
											{:else if c === 'series'}{w.series_name ?? ''}{w.series_position != null
													? ` #${w.series_position}`
													: ''}
											{:else if c === 'year'}<span class="tabular-nums">{w.year ?? ''}</span>
											{:else if c === 'formats'}<span class="flex gap-1.5">
													{#each w.formats as f (f)}<FormatIcon format={f} size={16} />{/each}
												</span>
											{:else if c === 'copies'}<span class="tabular-nums">{w.item_count}</span>
											{:else if c === 'audience'}{w.audience ? audienceLabel(w.audience) : ''}{/if}
										</div>
									{/each}
								</div>
							{:else}
								<div
									class="h-full animate-pulse border-b border-outline-variant bg-surface-container-low/50"
								></div>
							{/if}
						{/if}
					</div>
				{/each}
			</div>
		{/if}
	</div>
</div>

<Modal bind:open={moreOpen} title={m.filter_more()} description={m.filter_more_text()} wide>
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
		<button class="btn-ghost" onclick={() => (moreOpen = false)}>{m.cancel()}</button>
		<button class="btn-primary" onclick={applyMore}>{m.filter_apply()}</button>
	{/snippet}
</Modal>

<ExportDialog
	bind:open={exporting}
	libraryId={lib.id}
	filter={query.filter}
	{filterQuery}
	{sort}
	{desc}
	listId={singleList}
/>
