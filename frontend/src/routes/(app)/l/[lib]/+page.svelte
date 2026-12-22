<script lang="ts">
	import ArrowDownWideNarrow from '@lucide/svelte/icons/arrow-down-wide-narrow';
	import ArrowUpNarrowWide from '@lucide/svelte/icons/arrow-up-narrow-wide';
	import ArrowDown from '@lucide/svelte/icons/arrow-down';
	import ArrowUp from '@lucide/svelte/icons/arrow-up';
	import ChartColumn from '@lucide/svelte/icons/chart-column';
	import BookmarkPlus from '@lucide/svelte/icons/bookmark-plus';
	import Check from '@lucide/svelte/icons/check';
	import Columns3 from '@lucide/svelte/icons/columns-3';
	import Download from '@lucide/svelte/icons/download';
	import LayoutGrid from '@lucide/svelte/icons/layout-grid';
	import ListFilterIcon from '@lucide/svelte/icons/list-filter';
	import Rows3 from '@lucide/svelte/icons/rows-3';
	import X from '@lucide/svelte/icons/x';
	import { createWindowVirtualizer } from '@tanstack/svelte-virtual';
	import { DropdownMenu } from 'bits-ui';
	import { untrack } from 'svelte';
	import { goto, preloadData } from '$app/navigation';
	import { page } from '$app/state';
	import { api, client, type Schemas } from '#lib/api/client.ts';
	import { rememberBrowse } from '#lib/browseNav.ts';
	import BulkBar from '#lib/components/BulkBar.svelte';
	import Cover from '#lib/components/Cover.svelte';
	import EmptyState from '#lib/components/EmptyState.svelte';
	import ExportDialog from '#lib/components/ExportDialog.svelte';
	import FacetFilter from '#lib/components/FacetFilter.svelte';
	import FilterRows from '#lib/components/FilterRows.svelte';
	import Flower from '#lib/components/Flower.svelte';
	import FormatFilter from '#lib/components/FormatFilter.svelte';
	import FormatIcon from '#lib/components/FormatIcon.svelte';
	import ListFilter from '#lib/components/ListFilter.svelte';
	import ReadFilter from '#lib/components/ReadFilter.svelte';
	import Modal from '#lib/components/Modal.svelte';
	import MoreMenu from '#lib/components/MoreMenu.svelte';
	import PageHead from '#lib/components/PageHead.svelte';
	import Segmented from '#lib/components/Segmented.svelte';
	import SelectBox from '#lib/components/SelectBox.svelte';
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
	import {
		audienceLabel,
		books,
		errorMessage,
		formatDate,
		formatNumber,
		genreLabel
	} from '#lib/i18n.ts';
	import { canEdit } from '#lib/library.svelte.ts';
	import { getLists, type WorkList } from '#lib/lists.ts';
	import type { LocationTree } from '#lib/locations.ts';
	import { m } from '#lib/paraglide/messages.js';
	import type { Person } from '#lib/people.ts';
	import { toast } from '#lib/toasts.svelte.ts';
	import type { PageProps } from './$types';

	let { data }: PageProps = $props();
	const lib = $derived(data.library);

	type Card = Schemas['WorkCard'];
	type Sort = 'title' | 'added' | 'year' | 'author' | 'list' | 'community_rating';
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
	// how many filters are on, for the button that opens them on a phone
	const filterCount = $derived(
		quick.formats.length +
			quick.authors.length +
			quick.genres.length +
			quick.subjects.length +
			quick.series.length +
			quick.lists.length +
			quick.notLists.length +
			[quick.room, quick.shelf, quick.unplaced, quick.readState].filter(Boolean).length +
			advancedCount
	);
	let filtersOpen = $state(false);
	let pills: ReturnType<typeof ViewPills> | undefined = $state();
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

	function clearFilters() {
		setParams(Object.fromEntries(QUICK_PARAMS.map((p) => [p, null])));
	}

	// ------------------------------------------------------------ choices for the filters
	// loaded with the page (+page.ts), so the filter bar is complete at once
	let locations = $state<LocationTree | null>(untrack(() => data.locations));
	let lists = $state<WorkList[]>(untrack(() => data.lists));
	let people = $state<Person[]>(untrack(() => data.people));
	$effect(() => {
		locations = data.locations;
		lists = data.lists;
		people = data.people;
	});
	const rooms = $derived(locations?.rooms ?? []);
	const currentList = $derived(lists.find((l) => l.id === singleList) ?? null);
	const loadLists = () =>
		getLists(lib.id)
			.then((l) => (lists = l))
			.catch(() => (lists = []));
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
		filtersOpen = false;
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
		const cols = COLUMNS.filter((c) => v.columns.includes(c));
		if (cols.length) {
			columns = cols;
			localStorage.setItem('polica.columns', JSON.stringify(cols));
		}
		void goto(url.pathname + url.search, { replace: true, reset: false });
	}

	// ------------------------------------------------------------ table columns
	type ColumnDef = {
		label: () => string;
		/** share of the free width (the title has 2.4) */
		width: number;
		sort?: Sort;
		numeric?: boolean;
		/** needs the details of the works (browse?details=true) */
		details?: boolean;
	};
	const COLUMN_DEFS = {
		authors: { label: m.col_authors, width: 1.3, sort: 'author' },
		series: { label: m.col_series, width: 1.1 },
		year: { label: m.col_year, width: 0.55, sort: 'year', numeric: true },
		formats: { label: m.col_formats, width: 0.75 },
		copies: { label: m.col_copies, width: 0.6, numeric: true },
		audience: { label: m.col_audience, width: 0.8 },
		genres: { label: m.export_col_genres, width: 1.2, details: true },
		subjects: { label: m.export_col_subjects, width: 1.2, details: true },
		publisher: { label: m.export_col_publisher, width: 1, details: true },
		isbn: { label: m.export_col_isbn, width: 1, details: true, numeric: true },
		language: { label: m.export_col_language, width: 0.6, details: true },
		pages: { label: m.export_col_pages, width: 0.55, details: true, numeric: true },
		location: { label: m.export_col_location, width: 1.5, details: true },
		read_by: { label: m.export_col_read_by, width: 1.1, details: true },
		last_read: { label: m.export_col_last_read, width: 0.9, details: true, numeric: true },
		rating: { label: m.export_col_rating, width: 0.7, details: true, numeric: true },
		community_rating: {
			label: m.col_community_rating,
			width: 0.8,
			sort: 'community_rating',
			details: true,
			numeric: true
		},
		added: { label: m.export_col_added, width: 0.8, sort: 'added', details: true, numeric: true }
	} satisfies Record<string, ColumnDef>;
	type Column = keyof typeof COLUMN_DEFS;
	const COLUMNS = Object.keys(COLUMN_DEFS) as Column[];
	const def = (c: Column): ColumnDef => COLUMN_DEFS[c];
	const stored: unknown = JSON.parse(localStorage.getItem('polica.columns') ?? 'null');
	let columns = $state<Column[]>(
		Array.isArray(stored)
			? COLUMNS.filter((c) => stored.includes(c))
			: ['authors', 'series', 'year', 'formats', 'copies']
	);
	function toggleColumn(c: Column) {
		columns = columns.includes(c)
			? columns.filter((x) => x !== c)
			: COLUMNS.filter((x) => x === c || columns.includes(x));
		localStorage.setItem('polica.columns', JSON.stringify(columns));
	}
	const needDetails = $derived(view === 'table' && columns.some((c) => def(c).details));
	// the checkbox, cover and title columns, then the chosen ones (desktop only)
	const template = $derived(
		`2rem 2.5rem minmax(0,2.4fr) ${columns.map((c) => `minmax(0,${def(c).width}fr)`).join(' ')}`
	);
	function sortBy(key: Sort) {
		if (sort === key) setParam('desc', desc ? null : '1');
		else setParams({ sort: key === 'title' ? null : key, desc: null });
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
		desc: desc || undefined,
		details: needDetails || undefined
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
	// a phone fits three covers side by side
	const phone = $derived(width < 640);
	const gap = $derived(phone ? 12 : 16);
	const cols = $derived(
		view === 'table' ? 1 : Math.max(2, Math.floor((width + gap) / ((phone ? 96 : 164) + gap)))
	);
	const cardWidth = $derived(view === 'table' ? width : (width - gap * (cols - 1)) / cols);
	const rowHeight = $derived(
		view === 'table' ? 64 : Math.round(cardWidth * 1.5 + (phone ? 68 : 76) + gap)
	);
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

	// ------------------------------------------------------------ selection + bulk actions
	// Ctrl/Cmd+click or the tick selects a book, Shift+click a range, a long
	// press on a touch screen starts selecting; while some books are selected a
	// plain click selects too. Escape clears the selection.
	let selected = $state(new Set<string>());
	let anchor: number | null = null;
	const selecting = $derived(selected.size > 0);

	function toggleSelect(id: string, index: number) {
		const next = new Set(selected);
		if (next.has(id)) next.delete(id);
		else next.add(id);
		selected = next;
		anchor = index;
	}

	function selectRange(from: number, to: number) {
		const next = new Set(selected);
		for (let i = Math.min(from, to); i <= Math.max(from, to); i++) {
			const w = itemAt(i);
			if (w) next.add(w.id);
		}
		selected = next;
	}

	/** The tick or a modified click: returns true when the click was used for selecting. */
	function select(e: MouseEvent, id: string, index: number, plain = false): boolean {
		if (!canEdit()) return false;
		if (e.shiftKey && anchor !== null) selectRange(anchor, index);
		else if (plain || e.ctrlKey || e.metaKey || selecting) toggleSelect(id, index);
		else return false;
		e.preventDefault();
		e.stopPropagation();
		return true;
	}

	let pressTimer: ReturnType<typeof setTimeout> | undefined;
	let pressStart: { x: number; y: number } | null = null;
	let pressed = false;
	function pressDown(e: PointerEvent, id: string, index: number) {
		if (e.pointerType !== 'touch' || !canEdit()) return;
		pressStart = { x: e.clientX, y: e.clientY };
		pressed = false;
		pressTimer = setTimeout(() => {
			pressed = true;
			toggleSelect(id, index);
			navigator.vibrate?.(10);
		}, 450);
	}
	function pressMove(e: PointerEvent) {
		if (pressStart && Math.hypot(e.clientX - pressStart.x, e.clientY - pressStart.y) > 8)
			pressCancel();
	}
	function pressCancel() {
		clearTimeout(pressTimer);
		pressStart = null;
	}
	function open(e: MouseEvent, id: string, index: number) {
		if (pressed) {
			// the long press already selected the book; this is its release
			pressed = false;
			e.preventDefault();
			return;
		}
		if (!select(e, id, index)) remember(index);
	}
	// A table row is no link, so it does not preload on hover by itself: load the
	// book once the pointer rests on its row, so the click opens it at once.
	let hoverTimer: ReturnType<typeof setTimeout> | undefined;
	function hoverRow(id: string) {
		clearTimeout(hoverTimer);
		hoverTimer = setTimeout(() => void preloadData(`/l/${lib.id}/works/${id}`).catch(() => {}), 80);
	}
	/** The book page steps through this list with its arrows. */
	const remember = (index: number) =>
		rememberBrowse({ lib: lib.id, query: $state.snapshot(query), index, total: total ?? 0 });

	/** Every book matching the filter, not only the loaded ones. */
	async function selectAll() {
		if (!canEdit()) return;
		try {
			const res = await api(
				client.GET('/api/v1/libraries/{library_id}/browse/ids', {
					params: { path: { library_id: lib.id }, query: { filter: query.filter } }
				})
			);
			selected = new Set(res.ids);
			if (res.total > res.ids.length)
				toast(m.select_all_limited({ count: formatNumber(res.ids.length) }));
		} catch (e) {
			toast(errorMessage(e), { tone: 'error' });
		}
	}

	function keydown(e: KeyboardEvent) {
		if (e.defaultPrevented) return;
		const t = e.target as HTMLElement | null;
		if (t?.closest('[role="dialog"], [role="menu"], input, textarea, select, [contenteditable]'))
			return;
		if (e.key === 'Escape' && selecting) selected = new Set();
		else if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'a' && canEdit() && total) {
			e.preventDefault();
			void selectAll();
		}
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
		['community_rating', m.sort_community_rating()],
		...(singleList ? [['list', m.sort_list()] as [Sort, string]] : [])
	]);
</script>

<svelte:head><title>{m.nav_library()} · {lib.name} · Polica</title></svelte:head>
<svelte:window onkeydown={keydown} />

<div class="page">
	{#snippet count()}
		{#if total !== null}{books(total)}{#if quick.q}&nbsp;· {m.search_for({ q: quick.q })}{/if}{/if}
	{/snippet}
	<PageHead
		title={currentList?.name ?? m.nav_library()}
		meta={count}
		back={currentList ? { href: `/l/${lib.id}/lists`, label: m.nav_lists() } : undefined}
	>
		{#if view === 'table'}
			<DropdownMenu.Root>
				<DropdownMenu.Trigger
					class="btn-icon max-md:hidden"
					aria-label={m.columns()}
					title={m.columns()}
				>
					<Columns3 size={20} />
				</DropdownMenu.Trigger>
				<DropdownMenu.Portal>
					<DropdownMenu.Content
						class="menu max-h-[min(32rem,var(--bits-floating-available-height,70dvh))] min-w-52 overflow-y-auto"
						align="end"
						sideOffset={6}
					>
						{#each COLUMNS as c (c)}
							<DropdownMenu.CheckboxItem
								checked={columns.includes(c)}
								onCheckedChange={() => toggleColumn(c)}
								closeOnSelect={false}
								class="menu-item"
							>
								{#snippet children({ checked })}
									<span
										class="inline-flex size-4 shrink-0 items-center justify-center rounded-[5px] border transition-colors duration-150 {checked
											? 'border-primary-deep bg-primary-deep text-on-primary-deep'
											: 'border-outline'}"
									>
										{#if checked}<Check size={12} strokeWidth={3} aria-hidden="true" />{/if}
									</span>
									{def(c).label()}
								{/snippet}
							</DropdownMenu.CheckboxItem>
						{/each}
					</DropdownMenu.Content>
				</DropdownMenu.Portal>
			</DropdownMenu.Root>
		{/if}
		<div class="hidden items-center gap-1 md:flex">{@render sorting()}</div>
		<Segmented
			size="sm"
			label={m.view_mode()}
			options={[
				{ value: 'grid', label: m.view_grid(), icon: LayoutGrid, iconOnly: true },
				{ value: 'table', label: m.view_table(), icon: Rows3, iconOnly: true }
			]}
			value={view}
			onchange={(v) => setParam('view', v === 'grid' ? null : v)}
		/>
		<MoreMenu
			items={[
				{
					label: m.nav_stats(),
					icon: ChartColumn,
					href: `/l/${lib.id}/stats${filterQuery}`
				},
				{ label: m.export_button(), icon: Download, run: () => (exporting = true) },
				{ label: m.view_save(), icon: BookmarkPlus, run: () => pills?.saveCurrent() }
			]}
		/>
	</PageHead>
	{#if currentList?.description}
		<p class="mb-3 max-w-prose text-body-md text-on-surface-variant">{currentList.description}</p>
	{/if}

	<ViewPills
		bind:this={pills}
		libraryId={lib.id}
		initial={data.views}
		current={{ filter: tree, sort, descending: desc, mode: view, columns }}
		onapply={applyView}
	/>

	<!-- Filters: a row of chips on a wide screen, a sheet on a phone -->
	<div
		class="mb-4 hidden flex-wrap items-center gap-2 md:flex"
		role="toolbar"
		aria-label={m.filters()}
	>
		<FormatFilter values={quick.formats} onchange={(v) => setParam('format', v)} />
		{@render filterChips()}
		{#if filtered}
			<button class="btn-ghost min-h-8 px-2 text-label-md" onclick={clearFilters}>
				<X size={16} aria-hidden="true" />{m.clear_filters()}
			</button>
		{/if}
	</div>
	<div class="mb-3 flex items-center gap-2 md:hidden">
		<button
			class="chip px-4"
			aria-pressed={filterCount > 0}
			aria-haspopup="dialog"
			onclick={() => (filtersOpen = true)}
		>
			<ListFilterIcon size={18} aria-hidden="true" />{m.filters()}
			{#if filterCount}<span class="tabular-nums">({filterCount})</span>{/if}
		</button>
		{#if filtered}
			<button class="btn-icon" aria-label={m.clear_filters()} onclick={clearFilters}>
				<X size={20} />
			</button>
		{/if}
		<div class="ml-auto flex min-w-0 items-center">{@render sorting()}</div>
	</div>

	<div bind:clientWidth={width} class="min-h-[50dvh]">
		{#if total === 0}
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
		{:else if width > 0}
			{#if view === 'table'}
				<div
					class="sticky top-(--header-h) z-10 hidden items-center gap-x-5 border-b border-outline-variant bg-background px-2 py-2.5 text-label-sm text-on-surface-variant uppercase md:grid"
					style="grid-template-columns: {template}"
				>
					<span></span><span></span>
					{@render headerCell(m.col_title(), 'title', false)}
					{#each columns as c (c)}{@render headerCell(
							def(c).label(),
							def(c).sort,
							def(c).numeric
						)}{/each}
				</div>
			{/if}
			{#if total === null}
				<!-- the same geometry as the books, so nothing moves when they arrive -->
				<div aria-hidden="true">
					{#if view === 'grid'}
						<div
							class="grid gap-3 sm:gap-4"
							style="grid-template-columns: repeat({cols}, minmax(0, 1fr))"
						>
							{#each Array.from({ length: cols * 2 }, (_, i) => i) as i (i)}
								{@render cardSkeleton()}
							{/each}
						</div>
					{:else}
						{#each Array.from({ length: 10 }, (_, i) => i) as i (i)}
							<div style="height: {rowHeight}px">{@render rowSkeleton()}</div>
						{/each}
					{/if}
				</div>
			{:else}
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
								<div
									class="grid gap-3 sm:gap-4"
									style="grid-template-columns: repeat({cols}, minmax(0, 1fr))"
								>
									{#each Array.from({ length: cols }, (_, c) => row.index * cols + c) as i (i)}
										{#if i < (total ?? 0)}
											{@const w = itemAt(i)}
											{#if w}{@render card(w, i)}{:else}{@render cardSkeleton()}{/if}
										{/if}
									{/each}
								</div>
							{:else}
								{@const w = itemAt(row.index)}
								{#if w}{@render tableRow(w, row.index)}{:else}{@render rowSkeleton()}{/if}
							{/if}
						</div>
					{/each}
				</div>
			{/if}
		{/if}
	</div>
	<!-- room for the floating selection bar, so it never covers the last books -->
	{#if selecting}<div class="h-20" aria-hidden="true"></div>{/if}
</div>

{#if selecting}
	<BulkBar
		libraryId={lib.id}
		selected={[...selected]}
		{lists}
		{currentList}
		total={total ?? 0}
		onselectall={selectAll}
		onclear={() => (selected = new Set())}
		ondone={() => {
			reload();
			void loadLists();
		}}
		onnewlist={createList}
	/>
{/if}

{#snippet sorting()}
	<select
		class="chip min-w-0 pr-8"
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
{/snippet}

{#snippet filterChips()}
	<FacetFilter
		libraryId={lib.id}
		facet="creator"
		label={m.filter_field_creator()}
		values={quick.authors}
		onchange={(v) => setParam('author', v)}
	/>
	<FacetFilter
		libraryId={lib.id}
		facet="genre"
		label={m.filter_field_genre()}
		values={quick.genres}
		onchange={(v) => setParam('genre', v)}
	/>
	{#if quick.subjects.length}
		<FacetFilter
			libraryId={lib.id}
			facet="subject"
			label={m.filter_field_subject()}
			values={quick.subjects}
			onchange={(v) => setParam('subject', v)}
		/>
	{/if}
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
		onchange={(v) => setParams({ list: v.include, xlist: v.exclude, listop: v.any ? 'or' : null })}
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
{/snippet}

{#snippet headerCell(label: string, key: Sort | undefined, numeric: boolean | undefined)}
	{#if key}
		<button
			class="-mx-1 flex min-w-0 items-center gap-1 rounded-sm px-1 py-0.5 uppercase transition-colors duration-150 hover:text-on-surface {numeric
				? 'justify-end'
				: ''} {sort === key ? 'text-on-surface' : ''}"
			aria-label={m.sort_by_column({ column: label })}
			onclick={() => sortBy(key)}
		>
			<span class="truncate">{label}</span>
			{#if sort === key}
				{#if desc}<ArrowDown size={13} aria-hidden="true" />{:else}<ArrowUp
						size={13}
						aria-hidden="true"
					/>{/if}
			{/if}
		</button>
	{:else}
		<span class="truncate {numeric ? 'text-right' : ''}">{label}</span>
	{/if}
{/snippet}

{#snippet cardSkeleton()}
	<div>
		<div class="aspect-[2/3] animate-pulse rounded-cover bg-surface-container-low"></div>
		<div class="mt-2 h-4 w-3/4 animate-pulse rounded-sm bg-surface-container-low"></div>
		<div class="mt-1.5 h-3 w-1/2 animate-pulse rounded-sm bg-surface-container-low"></div>
	</div>
{/snippet}

{#snippet rowSkeleton()}
	<div class="flex h-full items-center gap-3 border-b border-outline-variant px-2 md:gap-x-5">
		<div class="w-8 shrink-0"></div>
		<div class="aspect-[2/3] w-9 shrink-0 animate-pulse rounded-sm bg-surface-container-low"></div>
		<div class="h-4 w-1/3 animate-pulse rounded-sm bg-surface-container-low"></div>
	</div>
{/snippet}

{#snippet card(w: Card, i: number)}
	{@const on = selected.has(w.id)}
	<div class="group relative">
		<a
			href="/l/{lib.id}/works/{w.id}"
			class="block rounded-cover select-none [-webkit-touch-callout:none]"
			aria-label={w.title}
			draggable="false"
			onclick={(e) => open(e, w.id, i)}
			onpointerdown={(e) => pressDown(e, w.id, i)}
			onpointermove={pressMove}
			onpointerup={pressCancel}
			onpointercancel={pressCancel}
		>
			<div
				class="origin-bottom transition-transform duration-250 ease-settle {on
					? 'scale-[0.93]'
					: 'group-hover:-translate-y-1'}"
			>
				<Cover
					libraryId={lib.id}
					coverId={w.cover_id}
					title={w.title}
					class="transition-shadow duration-200 {on
						? 'ring-2 ring-primary-deep ring-offset-2 ring-offset-background'
						: 'group-hover:shadow-pop'}"
				/>
			</div>
		</a>
		<div class="mt-1.5 flex items-start gap-2 px-0.5 sm:mt-2">
			<a
				href="/l/{lib.id}/works/{w.id}"
				class="min-w-0 flex-1"
				tabindex="-1"
				aria-hidden="true"
				onclick={(e) => open(e, w.id, i)}
			>
				<div
					class="line-clamp-2 font-headline text-title-md text-on-surface max-sm:text-[0.9375rem] max-sm:leading-5"
				>
					{w.title}
				</div>
				<div class="mt-0.5 flex items-center gap-1.5 text-body-sm text-on-surface-variant">
					<span class="truncate">{w.authors.join(', ')}</span>
					{#each w.formats.filter((f) => f !== 'print_book') as f (f)}<FormatIcon
							format={f}
						/>{/each}
				</div>
			</a>
			{#if canEdit()}
				<SelectBox
					class="mt-0.5 {selecting ? '' : 'pointer-coarse:hidden'}"
					checked={on}
					visible={selecting}
					label={m.select_book({ title: w.title })}
					onclick={(e) => select(e, w.id, i, true)}
				/>
			{/if}
		</div>
	</div>
{/snippet}

{#snippet tableRow(w: Card, i: number)}
	{@const on = selected.has(w.id)}
	{@const d = w.details}
	<!-- The title is the link (keyboard); a click anywhere else on the row opens the book too. -->
	<!-- svelte-ignore a11y_click_events_have_key_events, a11y_no_static_element_interactions -->
	<div
		class="group grid h-full cursor-pointer grid-cols-[2rem_2.5rem_minmax(0,1fr)] items-center gap-3 border-b md:gap-x-5 border-outline-variant px-2 transition-colors duration-150 md:[grid-template-columns:var(--template)] {on
			? 'bg-primary-tint/60'
			: 'hover:bg-surface-container-low'}"
		style="--template: {template}"
		onclick={(e) => {
			if ((e.target as HTMLElement).closest('a, button')) return;
			if (pressed) {
				pressed = false;
				return;
			}
			if (!select(e, w.id, i)) {
				remember(i);
				void goto(`/l/${lib.id}/works/${w.id}`);
			}
		}}
		onpointerdown={(e) => pressDown(e, w.id, i)}
		onpointerenter={(e) => e.pointerType === 'mouse' && hoverRow(w.id)}
		onpointerleave={() => clearTimeout(hoverTimer)}
		onpointermove={pressMove}
		onpointerup={pressCancel}
		onpointercancel={pressCancel}
	>
		{#if canEdit()}
			<SelectBox
				checked={on}
				label={m.select_book({ title: w.title })}
				onclick={(e) => select(e, w.id, i, true)}
			/>
		{:else}<span></span>{/if}
		<Cover libraryId={lib.id} coverId={w.cover_id} title={w.title} size="200" class="w-9" />
		<a href="/l/{lib.id}/works/{w.id}" class="min-w-0" onclick={(e) => open(e, w.id, i)}>
			<div class="truncate text-label-lg text-on-surface group-hover:underline">{w.title}</div>
			<div class="truncate text-body-sm text-on-surface-variant md:hidden">
				{w.authors.join(', ')}
			</div>
		</a>
		{#each columns as c (c)}
			<div
				class="hidden truncate text-body-md text-on-surface-variant md:block {def(c).numeric
					? 'text-right tabular-nums'
					: ''}"
			>
				{#if c === 'authors'}{w.authors.join(', ')}
				{:else if c === 'series'}{w.series_name ?? ''}{w.series_position != null
						? ` #${w.series_position}`
						: ''}
				{:else if c === 'year'}{w.year ?? ''}
				{:else if c === 'formats'}<span class="flex gap-1.5">
						{#each w.formats as f (f)}<FormatIcon format={f} size={16} />{/each}
					</span>
				{:else if c === 'copies'}{w.item_count}
				{:else if c === 'audience'}{w.audience ? audienceLabel(w.audience) : ''}
				{:else if !d}<span
						class="inline-block h-3 w-2/3 animate-pulse rounded-sm bg-surface-container-low"
					></span>
				{:else if c === 'genres'}{d.genres.map(genreLabel).join(', ')}
				{:else if c === 'subjects'}{d.subjects.join(', ')}
				{:else if c === 'publisher'}{d.publishers.join(', ')}
				{:else if c === 'isbn'}{d.isbns[0] ?? ''}
				{:else if c === 'language'}{d.languages.map((l) => l.toUpperCase()).join(', ')}
				{:else if c === 'pages'}{d.pages ? formatNumber(d.pages) : ''}
				{:else if c === 'location'}<span title={d.locations.join('\n')}>
						{d.locations[0] ?? ''}
					</span>{#if d.locations.length > 1}<span class="ml-1 text-body-sm">
							+{d.locations.length - 1}
						</span>{/if}
				{:else if c === 'read_by'}{d.read_by.join(', ')}
				{:else if c === 'last_read'}{d.last_read ? formatDate(d.last_read) : ''}
				{:else if c === 'rating'}{#if d.rating}<span class="inline-flex items-center gap-1">
							{formatNumber(d.rating)}<Flower size={14} />
						</span>{/if}
				{:else if c === 'community_rating'}{#if d.community_rating != null}<span
							title={m.community_rating_count({ count: d.community_rating_count ?? 0 })}
						>
							{formatNumber(d.community_rating)}&thinsp;/&thinsp;5
						</span>{/if}
				{:else if c === 'added'}{formatDate(d.added)}{/if}
			</div>
		{/each}
	</div>
{/snippet}

<Modal bind:open={filtersOpen} title={m.filters()}>
	<div class="flex flex-col gap-4">
		<FormatFilter inline values={quick.formats} onchange={(v) => setParam('format', v)} />
		<div class="flex flex-wrap gap-2">{@render filterChips()}</div>
	</div>
	{#snippet footer()}
		{#if filtered}
			<button class="btn-ghost mr-auto" onclick={clearFilters}>{m.clear_filters()}</button>
		{/if}
		<button class="btn-primary" onclick={() => (filtersOpen = false)}>
			{m.filters_show({ count: total === null ? '…' : formatNumber(total) })}
		</button>
	{/snippet}
</Modal>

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
