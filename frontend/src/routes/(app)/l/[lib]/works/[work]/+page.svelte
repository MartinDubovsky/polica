<script lang="ts" module>
	import type { Schemas } from '#lib/api/client.ts';

	/** Whether Obálky knih can fill in books, per library (asked once). */
	const enrichKnown = new Map<string, boolean>();
	/** The direction of the last step through the list: the next one likely goes the same way. */
	let lastStep: -1 | 1 = 1;
	/** Books of a series or an author, for the rows under the overview (kept while browsing). */
	const rowCache = new Map<string, Schemas['WorkCard'][]>();
</script>

<script lang="ts">
	import ArrowLeft from '@lucide/svelte/icons/arrow-left';
	import ChevronLeft from '@lucide/svelte/icons/chevron-left';
	import ChevronRight from '@lucide/svelte/icons/chevron-right';
	import BookCheck from '@lucide/svelte/icons/book-check';
	import Headphones from '@lucide/svelte/icons/headphones';
	import BookOpen from '@lucide/svelte/icons/book-open';
	import Bookmark from '@lucide/svelte/icons/bookmark';
	import ClockFading from '@lucide/svelte/icons/clock-fading';
	import ExternalLink from '@lucide/svelte/icons/external-link';
	import CloudUpload from '@lucide/svelte/icons/cloud-upload';
	import FileText from '@lucide/svelte/icons/file-text';
	import HandHelping from '@lucide/svelte/icons/hand-helping';
	import ListPlus from '@lucide/svelte/icons/list-plus';
	import Lock from '@lucide/svelte/icons/lock';
	import MapPin from '@lucide/svelte/icons/map-pin';
	import Pencil from '@lucide/svelte/icons/pencil';
	import Plus from '@lucide/svelte/icons/plus';
	import RefreshCw from '@lucide/svelte/icons/refresh-cw';
	import ShoppingBag from '@lucide/svelte/icons/shopping-bag';
	import Trash from '@lucide/svelte/icons/trash';
	import Undo2 from '@lucide/svelte/icons/undo-2';
	import { DropdownMenu, Tabs } from 'bits-ui';
	import { onDestroy, untrack } from 'svelte';
	import { goto, invalidate } from '$app/navigation';
	import { page } from '$app/state';
	import {
		fetchAhead,
		forgetAll,
		forgetWork,
		neighbours,
		neighboursNow,
		stepBrowse,
		type Neighbours
	} from '#lib/browseNav.ts';
	import BookRow from '#lib/components/detail/BookRow.svelte';
	import { api, client } from '#lib/api/client.ts';
	import Confirm from '#lib/components/Confirm.svelte';
	import Cover from '#lib/components/Cover.svelte';
	import CoverAdd from '#lib/components/CoverAdd.svelte';
	import MoreMenu from '#lib/components/MoreMenu.svelte';
	import FileList from '#lib/components/detail/FileList.svelte';
	import FileDrop from '#lib/components/FileDrop.svelte';
	import EditionEdit from '#lib/components/detail/EditionEdit.svelte';
	import ItemEdit from '#lib/components/detail/ItemEdit.svelte';
	import NotesSection from '#lib/components/detail/NotesSection.svelte';
	import ReadingsSection from '#lib/components/detail/ReadingsSection.svelte';
	import WorkEdit from '#lib/components/detail/WorkEdit.svelte';
	import LoanEdit from '#lib/components/LoanEdit.svelte';
	import { formatDay, today } from '#lib/dates.ts';
	import { getPeople, type Person } from '#lib/people.ts';
	import FormatIcon from '#lib/components/FormatIcon.svelte';
	import {
		audienceLabel,
		conditionLabel,
		errorMessage,
		formatDate,
		formatLabel,
		formatNumber,
		genreLabel,
		ownershipLabel,
		workRoleLabel
	} from '#lib/i18n.ts';
	import { duration, isAudio, readUrl } from '#lib/files.ts';
	import { canEdit } from '#lib/library.svelte.ts';
	import { changeListWorks, getLists, type WorkList } from '#lib/lists.ts';
	import Modal from '#lib/components/Modal.svelte';
	import { m } from '#lib/paraglide/messages.js';
	import { player } from '#lib/player.svelte.ts';
	import { bookcaseHref } from '#lib/photos.ts';
	import { toast } from '#lib/toasts.svelte.ts';
	import type { PageProps } from './$types';

	let { data }: PageProps = $props();
	const lib = $derived(data.library);
	const d = $derived(data.detail);
	const w = $derived(d.work);

	const creator = (id: string) => d.creators.find((c) => c.id === id)?.name ?? '?';
	const authors = $derived((w.contributors ?? []).filter((c) => c.role === 'author'));
	const others = $derived((w.contributors ?? []).filter((c) => c.role !== 'author'));
	const cover = $derived(d.editions.find((e) => e.cover_id)?.cover_id ?? null);
	// a new cover goes to the edition you own a copy of
	const coverEdition = $derived(
		d.editions.find((e) => d.items.some((i) => i.edition_id === e.id)) ?? d.editions[0]
	);
	const shelfPath = (id: string | null | undefined) => {
		const s = d.shelves.find((x) => x.shelf_id === id);
		return s ? `${s.room} › ${s.bookcase} › ${s.shelf}` : null;
	};
	const bookcaseOf = (id: string | null | undefined) =>
		d.shelves.find((x) => x.shelf_id === id)?.bookcase_id;
	const filesOf = (itemId: string) => d.files.filter((f) => f.item_id === itemId);
	let addFile = $state(false);
	const itemsOf = (editionId: string) => d.items.filter((i) => i.edition_id === editionId);

	const reload = () => {
		rowCache.clear(); // an edit may move the book to another series or author
		forgetWork(lib.id, w.id);
		return invalidate('app:work');
	};

	// dialogs
	let editWork = $state(false);
	let editionDialog = $state<{ open: boolean; edition: Schemas['EditionOut'] | null }>({
		open: false,
		edition: null
	});
	let itemDialog = $state<{
		open: boolean;
		editionId: string;
		digital: boolean;
		item: Schemas['ItemOut'] | null;
	}>({
		open: false,
		editionId: '',
		digital: false,
		item: null
	});
	let confirmDelete = $state(false);

	async function remove(
		path:
			| '/api/v1/libraries/{library_id}/editions/{entity_id}'
			| '/api/v1/libraries/{library_id}/items/{entity_id}'
			| '/api/v1/libraries/{library_id}/files/{entity_id}',
		restorePath:
			| '/api/v1/libraries/{library_id}/editions/{entity_id}/restore'
			| '/api/v1/libraries/{library_id}/items/{entity_id}/restore'
			| '/api/v1/libraries/{library_id}/files/{entity_id}/restore',
		id: string,
		version: number
	) {
		const ids = { library_id: lib.id, entity_id: id };
		try {
			await api(client.DELETE(path, { params: { path: ids, query: { version, cascade: true } } }));
			await reload();
			toast(m.moved_to_trash({ count: 1 }), {
				action: {
					label: m.undo(),
					run: async () => {
						await api(client.POST(restorePath, { params: { path: ids } }));
						await reload();
					}
				}
			});
		} catch (e) {
			toast(errorMessage(e), { tone: 'error' });
		}
	}

	async function deleteWork() {
		const ids = { library_id: lib.id, entity_id: w.id };
		await api(
			client.DELETE('/api/v1/libraries/{library_id}/works/{entity_id}', {
				params: { path: ids, query: { version: w.version, cascade: true } }
			})
		);
		toast(m.book_trashed({ title: w.title }), {
			action: {
				label: m.undo(),
				run: async () => {
					await api(
						client.POST('/api/v1/libraries/{library_id}/works/{entity_id}/restore', {
							params: { path: ids }
						})
					);
					await goto(`/l/${lib.id}/works/${w.id}`);
				}
			}
		});
		await goto(`/l/${lib.id}`);
	}

	// wishes of the signed-in person for this book
	let me = $state<Schemas['PersonOut'] | null>(null);
	let wishes = $state<Schemas['WishOut'][]>([]);
	$effect(() => {
		const path = { library_id: lib.id };
		void w.id;
		Promise.all([
			api(client.GET('/api/v1/libraries/{library_id}/people/me', { params: { path } })),
			api(
				client.GET('/api/v1/libraries/{library_id}/wishes', {
					params: { path, query: { limit: 500 } }
				})
			)
		])
			.then(([p, page]) => {
				me = p;
				wishes = page.items.filter((x) => x.work_id === w.id && x.person_id === p?.id);
			})
			.catch(() => {});
	});
	const wish = (kind: 'read' | 'buy') => wishes.find((x) => x.kind === kind);

	async function toggleWish(kind: 'read' | 'buy') {
		if (!me) return;
		const path = { library_id: lib.id };
		try {
			const existing = wish(kind);
			if (existing) {
				await api(
					client.DELETE('/api/v1/libraries/{library_id}/wishes/{entity_id}', {
						params: { path: { ...path, entity_id: existing.id } }
					})
				);
				wishes = wishes.filter((x) => x.id !== existing.id);
			} else {
				const created = await api(
					client.POST('/api/v1/libraries/{library_id}/wishes', {
						params: { path },
						body: { person_id: me.id, work_id: w.id, kind }
					})
				);
				wishes = [...wishes, created];
				toast(kind === 'read' ? m.wish_read_added() : m.wish_buy_added());
			}
		} catch (e) {
			toast(errorMessage(e), { tone: 'error' });
		}
	}

	// lists
	let allLists = $state<WorkList[]>([]);
	let newListOpen = $state(false);
	let newListName = $state('');
	const loadLists = () =>
		getLists(lib.id)
			.then((l) => (allLists = l))
			.catch(() => {});

	async function toggleList(l: WorkList, on: boolean) {
		try {
			await changeListWorks(lib.id, l.id, on ? { add: [w.id] } : { remove: [w.id] });
			toast(on ? m.list_added_to({ name: l.name }) : m.list_removed_from({ name: l.name }));
			await reload();
		} catch (e) {
			toast(errorMessage(e), { tone: 'error' });
		}
	}

	async function createList(e: SubmitEvent) {
		e.preventDefault();
		try {
			const l = await api(
				client.POST('/api/v1/libraries/{library_id}/lists', {
					params: { path: { library_id: lib.id } },
					body: { name: newListName.trim(), personal: !canEdit(), work_ids: [w.id] }
				})
			);
			newListOpen = false;
			toast(m.list_added_to({ name: l.name }));
			await reload();
		} catch (err) {
			toast(errorMessage(err), { tone: 'error' });
		}
	}

	// people, readings and loans
	let people = $state<Person[]>(untrack(() => data.people));
	$effect(() => {
		void lib.id;
		getPeople(lib.id)
			.then((p) => (people = p))
			.catch(() => {});
	});
	const personName = (id: string) => people.find((p) => p.id === id)?.name ?? '?';
	const todayIso = today();
	const openLoan = (itemId: string) =>
		d.loans.find((l) => l.item_id === itemId && !l.returned_on) ?? null;
	// what one asks first: where the book is, who has it, who read it
	const places = $derived([
		...new Set(
			d.items.flatMap((i) =>
				i.shelf_id && shelfPath(i.shelf_id) && !openLoan(i.id) ? [i.shelf_id] : []
			)
		)
	]);
	const itemOn = (shelfId: string) => d.items.find((i) => i.shelf_id === shelfId)!;
	const activeLoans = $derived(d.loans.filter((l) => !l.returned_on));
	const readersOf = (status: string) =>
		[
			...new Set(
				d.readings
					.filter((x) => x.status === status)
					.flatMap((x) => (x.participants ?? []).map((p) => personName(p.person_id)))
			)
		].join(', ');
	let loanDialog = $state<{
		open: boolean;
		itemId: string;
		loan: Schemas['LoanOut'] | null;
		direction: 'out' | 'in';
	}>({ open: false, itemId: '', loan: null, direction: 'out' });

	async function returnLoan(l: Schemas['LoanOut']) {
		try {
			await api(
				client.PATCH('/api/v1/libraries/{library_id}/loans/{entity_id}', {
					params: { path: { library_id: lib.id, entity_id: l.id } },
					body: { returned_on: today(), version: l.version }
				})
			);
			await reload();
			toast(m.loan_returned_toast());
		} catch (e) {
			toast(errorMessage(e), { tone: 'error' });
		}
	}

	// readers' rating, table of contents and fill-in from Obálky knih
	const rated = $derived(
		d.editions
			.filter((e) => e.community_rating != null)
			.sort((a, b) => (b.community_rating_count ?? 0) - (a.community_rating_count ?? 0))[0] ?? null
	);
	const tocs = $derived(d.editions.filter((e) => e.toc_text || e.toc_url));
	const linkHost = (url: string) => {
		try {
			return new URL(url).hostname.replace(/^www\./, '');
		} catch {
			return url;
		}
	};
	let enrichEnabled = $state(untrack(() => enrichKnown.get(lib.id) ?? false));
	let enriching = $state(false);
	$effect(() => {
		const id = lib.id;
		// asked once per library: stepping through books does not repeat it
		if (!canEdit() || enrichKnown.has(id)) return;
		api(
			client.GET('/api/v1/libraries/{library_id}/enrich/obalky-knih', {
				params: { path: { library_id: id } }
			})
		)
			.then((s) => {
				enrichKnown.set(id, s.enabled);
				enrichEnabled = s.enabled;
			})
			.catch(() => (enrichEnabled = false));
	});
	async function enrich() {
		enriching = true;
		try {
			const res = (await api(
				client.POST('/api/v1/libraries/{library_id}/enrich/obalky-knih', {
					params: { path: { library_id: lib.id } },
					body: { work_ids: [w.id] }
				})
			)) as Schemas['EnrichOut'];
			await reload();
			const groupId = res.group_id;
			if (!groupId) {
				toast(res.found ? m.enrich_nothing_new() : m.enrich_not_found());
				return;
			}
			toast(m.enrich_done_one(), {
				action: {
					label: m.undo(),
					run: async () => {
						await api(
							client.POST('/api/v1/libraries/{library_id}/history/{group_id}/revert', {
								params: { path: { library_id: lib.id, group_id: groupId } }
							})
						);
						await reload();
						toast(m.undone());
					}
				}
			});
		} catch (e) {
			toast(errorMessage(e), { tone: 'error' });
		} finally {
			enriching = false;
		}
	}

	// ---- tabs (kept in the address, so a link opens the right one)
	const TABS = ['overview', 'readings', 'notes', 'editions'] as const;
	type Tab = (typeof TABS)[number];
	const tabOf = (v: string | null): Tab =>
		(TABS as readonly string[]).includes(v ?? '') ? (v as Tab) : 'overview';
	// the shown tab answers at once; the address follows
	// a link (or a step to another book) brings its own tab; reloading the data
	// does not, so only a change of the parameter itself switches the tab
	const urlTab = $derived(page.url.searchParams.get('tab'));
	let tab = $state<Tab>(tabOf(page.url.searchParams.get('tab')));
	$effect(() => {
		tab = tabOf(urlTab);
	});
	function setTab(value: string) {
		tab = tabOf(value);
		// Only the address changes: a navigation would rerun the loads and redraw
		// the page (losing a note being typed); the router's state is kept as is.
		const url = new URL(location.href);
		if (value === 'overview') url.searchParams.delete('tab');
		else url.searchParams.set('tab', value);
		history.replaceState(history.state, '', url);
	}
	const copies = $derived(d.items.length);

	// ---- reading in the app: the file opened last, else the EPUB before the PDF
	const placeOf = (id: string) => d.positions.find((p) => p.file_id === id);
	const progressOf = (id: string) => {
		const p = placeOf(id);
		// read to the end: the next time starts over
		return p && p.fraction < 0.999 ? `${Math.round(p.fraction * 100)} %` : null;
	};
	// all tracks of an audiobook share one place
	const audio = $derived(d.files.find((f) => isAudio(f) && placeOf(f.id)) ?? d.files.find(isAudio));
	const heard = $derived(audio ? progressOf(audio.id) : null);
	const ebook = $derived(
		d.files
			.filter((f) => !isAudio(f))
			.sort(
				(a, b) =>
					(placeOf(b.id)?.updated_at ?? '').localeCompare(placeOf(a.id)?.updated_at ?? '') ||
					(a.format ?? '').localeCompare(b.format ?? '')
			)[0]
	);

	// ---- previous / next book in the list the book was opened from
	let around = $state<Neighbours | null>(null);
	const bookHref = (id: string) =>
		`/l/${lib.id}/works/${id}${tab === 'overview' ? '' : `?tab=${tab}`}`;
	/** Fetch the books around `id`: three in the direction of travel, one behind. */
	function fetchAround(libId: string, id: string, dir: -1 | 1) {
		const peek = (from: string) => neighboursNow(libId, from, false);
		let cur: string | null | undefined = id;
		for (let i = 0; i < 3 && cur; i++) {
			const n = peek(cur);
			cur = dir > 0 ? n?.next : n?.prev;
			if (cur) fetchAhead(libId, cur);
		}
		const behind = peek(id);
		const back = dir > 0 ? behind?.prev : behind?.next;
		if (back) fetchAhead(libId, back);
	}
	$effect(() => {
		const id = w.id;
		const libId = lib.id;
		untrack(() => {
			const now = neighboursNow(libId, id);
			around = now;
			if (now) fetchAround(libId, id, lastStep);
			else
				neighbours(libId, id)
					.then((n) => {
						if (w.id !== id) return;
						around = n;
						if (n) fetchAround(libId, id, lastStep);
					})
					.catch(() => (around = null));
		});
	});
	onDestroy(() => {
		forgetAll();
		rowCache.clear();
	});
	/** The book a step is on its way to: quick presses go on from there, not from this page. */
	let target: string | null = null;
	function step(by: -1 | 1) {
		const from = target ?? w.id;
		const n = neighboursNow(lib.id, from, false) ?? (from === w.id ? around : null);
		const id = by < 0 ? n?.prev : n?.next;
		if (!id) return;
		lastStep = by;
		target = id;
		stepBrowse(lib.id, by);
		fetchAhead(lib.id, id);
		fetchAround(lib.id, id, by);
		// stepping replaces the page in the history: "back" returns to the library
		// a quicker press supersedes this navigation: that one ends it
		goto(bookHref(id), { replace: true })
			.catch(() => {})
			.finally(() => {
				if (target === id) target = null;
			});
	}
	function onkeydown(e: KeyboardEvent) {
		if (e.altKey || e.ctrlKey || e.metaKey || e.shiftKey || e.defaultPrevented) return;
		if (e.key !== 'ArrowLeft' && e.key !== 'ArrowRight') return;
		const t = e.target as HTMLElement | null;
		if (
			t?.closest('input, textarea, select, [contenteditable], [role="tablist"], [role="slider"]') ||
			document.querySelector('[role="dialog"], [role="alertdialog"], [role="menu"]')
		)
			return;
		e.preventDefault();
		step(e.key === 'ArrowLeft' ? -1 : 1);
	}

	// ---- more in the series and by the author
	let inSeries = $state<Schemas['WorkCard'][]>([]);
	let byAuthor = $state<Schemas['WorkCard'][]>([]);
	const firstAuthor = $derived(authors[0]?.creator_id ?? null);
	$effect(() => {
		const id = w.id;
		const seriesId = d.series?.id ?? null;
		const authorId = firstAuthor;
		const libId = lib.id;
		const show = (series: Schemas['WorkCard'][], author: Schemas['WorkCard'][]) => {
			inSeries = series
				.filter((x) => x.id !== id)
				.sort(
					(a, b) =>
						(a.series_position ?? 1e9) - (b.series_position ?? 1e9) || (a.year ?? 0) - (b.year ?? 0)
				);
			const shown = new Set(series.map((x) => x.id));
			byAuthor = author.filter((x) => x.id !== id && !shown.has(x.id));
		};
		const sKey = seriesId && `${libId}/series/${seriesId}`;
		const aKey = authorId && `${libId}/creator/${authorId}`;
		const known = (key: string | null) => (key ? rowCache.get(key) : []);
		const [s0, a0] = [known(sKey), known(aKey)];
		// stepping inside one series or author: the rows are known already
		if (s0 && a0) return show(s0, a0);
		const get = (key: string | null, query: { series_id?: string; creator_id?: string }) =>
			key
				? api(
						client.GET('/api/v1/libraries/{library_id}/browse', {
							params: { path: { library_id: libId }, query: { ...query, sort: 'year', limit: 60 } }
						})
					).then((r) => {
						rowCache.set(key, r.items);
						if (rowCache.size > 40) rowCache.delete(rowCache.keys().next().value as string);
						return r.items;
					})
				: Promise.resolve([]);
		// quick steps through the list do not ask for the rows of every book passed
		const timer = setTimeout(() => {
			Promise.all([
				s0 ?? get(sKey, { series_id: seriesId ?? undefined }),
				a0 ?? get(aKey, { creator_id: authorId ?? undefined })
			])
				.then(([series, author]) => {
					if (w.id === id) show(series, author);
				})
				.catch(() => {});
		}, 150);
		return () => clearTimeout(timer);
	});
</script>

<svelte:head><title>{w.title} · Polica</title></svelte:head>
<svelte:window {onkeydown} />

<div class="page">
	<div class="mb-2 flex min-h-11 items-center gap-1 md:mb-4 md:gap-2">
		<a
			href="/l/{lib.id}"
			class="btn-ghost -ml-3 px-3 max-sm:w-11"
			aria-label={m.back_to_library()}
			onclick={(e) => {
				if (history.length > 1) {
					e.preventDefault();
					history.back();
				}
			}}
		>
			<ArrowLeft size={20} aria-hidden="true" />
			<span class="max-sm:hidden">{m.back_to_library()}</span>
		</a>
		{#if around && around.total > 1}
			<nav class="ml-auto flex items-center gap-1" aria-label={m.book_nav()}>
				<button
					class="btn-icon"
					disabled={!around.prev}
					aria-label={m.book_prev()}
					title="{m.book_prev()} (←)"
					onclick={() => step(-1)}
				>
					<ChevronLeft size={20} />
				</button>
				<span class="min-w-16 text-center text-label-md text-on-surface-variant tabular-nums">
					{m.progress_of({
						done: formatNumber(around.index + 1),
						total: formatNumber(around.total)
					})}
				</span>
				<button
					class="btn-icon"
					disabled={!around.next}
					aria-label={m.book_next()}
					title="{m.book_next()} (→)"
					onclick={() => step(1)}
				>
					<ChevronRight size={20} />
				</button>
			</nav>
		{/if}
		<div class="flex items-center gap-1 {around && around.total > 1 ? '' : 'ml-auto'}">
			{#if canEdit()}
				<button
					class="btn-icon"
					aria-label={m.edit()}
					title={m.edit()}
					onclick={() => (editWork = true)}
				>
					<Pencil size={20} />
				</button>
			{/if}
			<MoreMenu
				items={[
					canEdit() &&
						enrichEnabled && {
							label: m.enrich_obalky(),
							icon: RefreshCw,
							disabled: enriching,
							run: enrich
						},
					{
						label: m.nav_history(),
						icon: ClockFading,
						href: `/l/${lib.id}/history?entity=${w.id}`
					},
					canEdit() && {
						label: m.move_to_trash(),
						icon: Trash,
						danger: true,
						run: () => (confirmDelete = true)
					}
				]}
			/>
		</div>
	</div>

	<div
		class="grid grid-cols-[7rem_minmax(0,1fr)] gap-x-4 md:grid-cols-[13.75rem_minmax(0,1fr)] md:grid-rows-[auto_1fr] md:gap-x-8"
	>
		<div class="md:row-span-2">
			{#if !cover && canEdit() && coverEdition}
				{#key w.id}
					<CoverAdd
						libraryId={lib.id}
						edition={coverEdition}
						title={w.title ?? ''}
						onsaved={reload}
					/>
				{/key}
			{:else}
				<Cover libraryId={lib.id} coverId={cover} title={w.title ?? ''} size="full" />
			{/if}
		</div>

		<div class="min-w-0">
			{#if d.series}
				<a
					href="/l/{lib.id}?series={d.series.id}&sort=year"
					class="text-label-md text-primary-deep hover:underline"
				>
					{d.series.name}{w.series_position != null
						? ` · ${m.series_part({ n: w.series_position })}`
						: ''}
				</a>
			{/if}
			<h1 class="text-headline-lg text-on-surface max-sm:text-headline-md md:text-display-lg">
				{w.title}
			</h1>
			{#if w.subtitle}<p
					class="mt-0.5 font-headline text-title-md text-on-surface-variant md:mt-1 md:text-headline-md"
				>
					{w.subtitle}
				</p>{/if}
			<p class="mt-1.5 text-body-lg text-on-surface md:mt-3">
				{#each authors as a, i (a.creator_id)}{i > 0 ? ', ' : ''}<a
						class="hover:underline"
						href="/l/{lib.id}?author={a.creator_id}"
					>
						{creator(a.creator_id)}
					</a>{/each}
			</p>
			{#if others.length}
				<p class="mt-1 text-body-md text-on-surface-variant">
					{others
						.map((c) => `${workRoleLabel(c.role ?? '')}: ${creator(c.creator_id)}`)
						.join(' · ')}
				</p>
			{/if}

			<!-- where it is, who has it, who read it -->
			<ul class="mt-2 flex flex-col items-start gap-0.5 text-body-md md:mt-3">
				{#each activeLoans as l (l.id)}
					{@const late = !!l.due_on && l.due_on < todayIso}
					<li>
						<a class="fact {late ? 'text-error' : ''}" href="?tab=editions">
							<HandHelping size={18} class="mt-px shrink-0" aria-hidden="true" />
							<span>
								{l.direction === 'out'
									? m.loan_lent_to({ name: personName(l.person_id) })
									: m.loan_borrowed_from({ name: personName(l.person_id) })}{#if l.due_on}&nbsp;·
									{m.loan_until({ date: formatDay(l.due_on) })}{/if}
							</span>
						</a>
					</li>
				{/each}
				{#each places as id (id)}
					<li>
						<a class="fact" href={bookcaseHref(lib.id, bookcaseOf(id)!, itemOn(id).id)}>
							<MapPin size={18} class="mt-px shrink-0 text-primary-deep" aria-hidden="true" />
							<span>{shelfPath(id)}</span>
						</a>
					</li>
				{/each}
				{#each [['reading', BookOpen, m.fact_reading], ['finished', BookCheck, m.fact_read]] as const as [status, Icon, text] (status)}
					{@const names = readersOf(status)}
					{#if names}
						<li>
							<a class="fact" href="?tab=readings">
								<Icon size={18} class="mt-px shrink-0 text-primary-deep" aria-hidden="true" />
								<span>{text({ names })}</span>
							</a>
						</li>
					{/if}
				{/each}
			</ul>
		</div>

		<div class="col-span-2 min-w-0 md:col-span-1 md:col-start-2">
			<div class="mt-3 flex flex-wrap gap-1.5">
				{#if w.first_published_year}<span class="badge bg-surface-container text-on-surface">
						{w.first_published_year}
					</span>{/if}
				{#if w.audience}<span class="badge bg-violet-container text-on-violet-container">
						{audienceLabel(w.audience)}
					</span>{/if}
				{#each w.genres ?? [] as g (g)}<a
						class="badge bg-primary-tint text-on-primary-tint hover:underline"
						href="/l/{lib.id}?genre={g}"
					>
						{genreLabel(g)}
					</a>{/each}
				{#each w.subjects ?? [] as s (s)}<a
						class="badge border border-outline-variant text-on-surface-variant hover:underline"
						href="/l/{lib.id}?subject={encodeURIComponent(s)}"
					>
						{s}
					</a>{/each}
			</div>

			<div class="chip-row mt-3">
				{#if ebook}
					<a class="btn-primary shrink-0 rounded-full px-5" href={readUrl(lib.id, ebook.id)}>
						<BookOpen size={18} aria-hidden="true" />
						{progressOf(ebook.id)
							? m.reader_continue({ percent: progressOf(ebook.id)! })
							: m.reader_read()}
					</a>
				{/if}
				{#if audio}
					<button
						class="{ebook ? 'btn-outline' : 'btn-primary'} shrink-0 rounded-full px-5"
						onclick={() => player.open(lib.id, audio.id)}
					>
						<Headphones size={18} aria-hidden="true" />
						{heard ? m.player_continue({ percent: heard }) : m.player_listen()}
					</button>
				{/if}
				{#if me}
					<button
						class="chip min-h-10 px-4"
						aria-pressed={!!wish('read')}
						onclick={() => toggleWish('read')}
					>
						<Bookmark size={16} aria-hidden="true" />{m.wish_read()}
					</button>
					<button
						class="chip min-h-10 px-4"
						aria-pressed={!!wish('buy')}
						onclick={() => toggleWish('buy')}
					>
						<ShoppingBag size={16} aria-hidden="true" />{m.wish_buy()}
					</button>
				{/if}
				<DropdownMenu.Root onOpenChange={(o) => o && loadLists()}>
					<DropdownMenu.Trigger class="chip min-h-10 px-4">
						<ListPlus size={16} aria-hidden="true" /><span class="max-sm:sr-only">
							{m.lists_add_to()}
						</span>
					</DropdownMenu.Trigger>
					<DropdownMenu.Portal>
						<DropdownMenu.Content
							class="menu max-h-[min(20rem,var(--bits-floating-available-height,20rem))] overflow-y-auto"
							sideOffset={6}
							align="start"
						>
							{#each allLists as l (l.id)}
								<DropdownMenu.CheckboxItem
									checked={d.lists.some((x) => x.id === l.id)}
									onCheckedChange={(on) => toggleList(l, on)}
									class="flex cursor-pointer items-center gap-2 rounded-inset px-3 py-2 text-body-md data-highlighted:bg-surface-container-low"
								>
									{#snippet children({ checked })}
										<span
											class="inline-flex size-4 shrink-0 items-center justify-center rounded-[4px] border border-outline {checked
												? 'border-primary-deep bg-primary-deep text-on-primary-deep'
												: ''}"
										>
											{checked ? '✓' : ''}
										</span>
										<span class="truncate">{l.name}</span>
									{/snippet}
								</DropdownMenu.CheckboxItem>
							{/each}
							{#if allLists.length}<DropdownMenu.Separator
									class="my-1 h-px bg-outline-variant"
								/>{/if}
							<DropdownMenu.Item
								class="flex cursor-pointer items-center gap-2 rounded-inset px-3 py-2 text-body-md data-highlighted:bg-surface-container-low"
								onSelect={() => {
									newListName = '';
									newListOpen = true;
								}}
							>
								<Plus size={16} aria-hidden="true" />{m.list_new()}…
							</DropdownMenu.Item>
						</DropdownMenu.Content>
					</DropdownMenu.Portal>
				</DropdownMenu.Root>
			</div>

			{#if d.lists.length}
				<p class="mt-3 flex flex-wrap items-center gap-2 text-body-md text-on-surface-variant">
					<span>{m.lists_on()}</span>
					{#each d.lists as l (l.id)}
						<a class="chip min-h-8" href="/l/{lib.id}?list={l.id}&sort=list">
							{#if l.personal}<Lock size={13} aria-label={m.personal()} />{/if}{l.name}
						</a>
					{/each}
				</p>
			{/if}

			<Tabs.Root value={tab} onValueChange={setTab} class="mt-4">
				<Tabs.List
					class="-mx-1 flex gap-1 overflow-x-auto border-b border-outline-variant px-1 [scrollbar-width:none]"
					aria-label={m.book_sections()}
				>
					{#each [['overview', m.tab_overview(), null], ['readings', m.tab_readings(), d.readings.length], ['notes', m.tab_notes(), d.notes.length], ['editions', m.tab_editions_short(), copies || d.editions.length]] as const as [value, label, count] (value)}
						<Tabs.Trigger
							{value}
							class="-mb-px flex min-h-11 shrink-0 items-center gap-1.5 border-b-2 border-transparent px-3 text-label-lg text-on-surface-variant transition-colors duration-150 hover:text-on-surface data-[state=active]:border-primary-deep data-[state=active]:text-on-surface"
						>
							{label}
							{#if count}<span
									class="rounded-full bg-surface-container px-1.5 text-label-sm text-on-surface-variant tabular-nums"
								>
									{count}
								</span>{/if}
						</Tabs.Trigger>
					{/each}
				</Tabs.List>

				<Tabs.Content value="overview" class="pt-2">
					{#if w.description}
						<p class="mt-4 max-w-prose text-body-lg whitespace-pre-line text-on-surface">
							{w.description}
						</p>
					{/if}
					{#if w.original_title}
						<p class="mt-3 text-body-md text-on-surface-variant">
							{m.field_original_title()}: {w.original_title}
						</p>
					{/if}
					{#if rated}
						<p class="mt-4 text-body-md text-on-surface-variant">
							{m.community_rating_label()}:
							<span class="font-medium text-on-surface">
								{formatNumber(rated.community_rating ?? 0)}&thinsp;/&thinsp;5
							</span>
							· {m.community_rating_count({ count: rated.community_rating_count ?? 0 })}
						</p>
					{/if}
					{#if (w.external_links ?? []).length}
						<p class="mt-3 flex flex-wrap gap-2">
							{#each w.external_links ?? [] as url (url)}
								<a class="chip min-h-8" href={url} target="_blank" rel="noopener noreferrer">
									<ExternalLink size={14} aria-hidden="true" />{linkHost(url)}
								</a>
							{/each}
						</p>
					{/if}
					{#each tocs as e (e.id)}
						<details class="mt-4 max-w-prose">
							<summary class="cursor-pointer text-label-lg text-on-surface">
								{m.toc_title()}{tocs.length > 1 && e.isbn13 ? ` · ${e.isbn13}` : ''}
							</summary>
							{#if e.toc_text}
								<p class="mt-2 text-body-md whitespace-pre-line text-on-surface">{e.toc_text}</p>
							{/if}
							{#if e.toc_url}
								<a
									class="btn-ghost mt-1 -ml-3 px-3"
									href={e.toc_url}
									target="_blank"
									rel="noopener noreferrer"
								>
									<FileText size={16} aria-hidden="true" />{m.toc_pdf()}
								</a>
							{/if}
						</details>
					{/each}

					{#if !w.description && !rated && !tocs.length && !(w.external_links ?? []).length}
						<p class="mt-4 text-body-md text-on-surface-variant">{m.overview_empty()}</p>
					{/if}
					{#if inSeries.length && d.series}
						<BookRow
							libraryId={lib.id}
							title={m.more_in_series({ name: d.series.name })}
							href="/l/{lib.id}?series={d.series.id}&sort=year"
							books={inSeries}
							label={(b) =>
								b.series_position != null ? m.series_part({ n: b.series_position }) : null}
						/>
					{/if}
					{#if byAuthor.length && firstAuthor}
						<BookRow
							libraryId={lib.id}
							title={m.more_by_author({ name: creator(firstAuthor) })}
							href="/l/{lib.id}?author={firstAuthor}&sort=year"
							books={byAuthor}
							label={(b) => (b.year ? String(b.year) : null)}
						/>
					{/if}
				</Tabs.Content>

				<Tabs.Content value="readings">
					<ReadingsSection
						libraryId={lib.id}
						workId={w.id}
						readings={d.readings}
						{people}
						{me}
						onchange={reload}
					/>
				</Tabs.Content>
				<Tabs.Content value="notes">
					<NotesSection
						libraryId={lib.id}
						workId={w.id}
						notes={d.notes}
						editions={d.editions}
						{people}
						{me}
						onchange={reload}
					/>
				</Tabs.Content>
				<Tabs.Content value="editions">
					<!-- editions and copies -->
					<section class="mt-4" aria-labelledby="editions-h">
						<div class="mb-3 flex min-h-9 flex-wrap items-center justify-end gap-2">
							<!-- the tab names the section -->
							<h2 id="editions-h" class="sr-only">{m.editions_and_copies()}</h2>
							{#if canEdit()}
								<button class="btn-ghost" onclick={() => (addFile = true)}>
									<CloudUpload size={16} aria-hidden="true" />{m.file_add()}
								</button>
								<button
									class="btn-ghost"
									onclick={() => (editionDialog = { open: true, edition: null })}
								>
									<Plus size={16} aria-hidden="true" />{m.add_edition()}
								</button>
							{/if}
						</div>
						<div class="flex flex-col gap-3">
							{#each d.editions as e (e.id)}
								{@const digital = e.format === 'ebook' || e.format === 'audiobook'}
								<article class="card p-4">
									<div class="flex flex-wrap items-start justify-between gap-2">
										<div class="min-w-0">
											<div class="flex items-center gap-2 text-label-lg text-on-surface">
												<FormatIcon format={e.format ?? ''} size={18} />{formatLabel(
													e.format ?? ''
												)}
												{#if e.edition_statement}<span class="text-on-surface-variant">
														· {e.edition_statement}
													</span>{/if}
											</div>
											<div class="mt-1 text-body-md text-on-surface-variant">
												{[
													e.publisher,
													e.published_year,
													e.language?.toUpperCase(),
													e.page_count ? m.n_pages({ n: e.page_count }) : null,
													duration(e.duration_seconds),
													e.binding
												]
													.filter(Boolean)
													.join(' · ')}
											</div>
											{#if e.isbn13}<div
													class="mt-0.5 text-body-sm text-on-surface-variant tabular-nums"
												>
													ISBN {e.isbn13}
												</div>{/if}
										</div>
										{#if canEdit()}
											<div class="flex gap-1">
												<button
													class="btn-icon"
													aria-label={m.edit_edition()}
													onclick={() => (editionDialog = { open: true, edition: e })}
												>
													<Pencil size={16} />
												</button>
												<button
													class="btn-icon"
													aria-label={m.delete_edition()}
													onclick={() =>
														remove(
															'/api/v1/libraries/{library_id}/editions/{entity_id}',
															'/api/v1/libraries/{library_id}/editions/{entity_id}/restore',
															e.id,
															e.version
														)}
												>
													<Trash size={16} />
												</button>
											</div>
										{/if}
									</div>

									<ul
										class="mt-3 flex flex-col divide-y divide-outline-variant border-t border-outline-variant"
									>
										{#each itemsOf(e.id) as it (it.id)}
											<li class="flex flex-wrap items-center gap-x-4 gap-y-1 py-2.5">
												<span class="badge bg-surface-container text-on-surface">
													{ownershipLabel(it.ownership ?? 'owned')}
												</span>
												{#if shelfPath(it.shelf_id)}
													<a
														class="inline-flex items-center gap-1 text-body-md text-primary-deep hover:underline"
														href={bookcaseHref(lib.id, bookcaseOf(it.shelf_id)!, it.id)}
														title={m.where_is_it()}
													>
														<MapPin size={15} aria-hidden="true" />{shelfPath(it.shelf_id)}
													</a>
												{:else if !digital}
													<span class="text-body-md text-on-surface-variant">
														{m.no_location()}
													</span>
												{/if}
												{#if it.condition}<span class="text-body-sm text-on-surface-variant">
														{conditionLabel(it.condition)}
													</span>{/if}
												{#if it.signed}<span
														class="badge bg-warning-container text-on-warning-container"
													>
														{m.field_signed()}
													</span>{/if}
												{#if it.first_edition}<span
														class="badge bg-warning-container text-on-warning-container"
													>
														{m.field_first_edition()}
													</span>{/if}
												{#if it.acquired_on}<span class="text-body-sm text-on-surface-variant">
														{formatDate(it.acquired_on)}
													</span>{/if}
												{#if openLoan(it.id)}
													{@const ln = openLoan(it.id)!}
													<span
														class="badge {ln.due_on && ln.due_on < todayIso
															? 'bg-error-container text-on-error-container'
															: 'bg-warning-container text-on-warning-container'}"
													>
														{ln.direction === 'out'
															? m.loan_lent_to({ name: personName(ln.person_id) })
															: m.loan_borrowed_from({
																	name: personName(ln.person_id)
																})}{#if ln.due_on}&nbsp;·
															{m.loan_until({ date: formatDay(ln.due_on) })}{/if}
													</span>
												{/if}
												{#if it.note}<span class="w-full text-body-sm text-on-surface-variant">
														{it.note}
													</span>{/if}
												{#if canEdit()}
													<span class="ml-auto flex gap-1">
														{#if openLoan(it.id)}
															{@const ln = openLoan(it.id)!}
															<button
																class="btn-ghost min-h-8 px-2 text-label-md"
																onclick={() => returnLoan(ln)}
															>
																<Undo2 size={15} aria-hidden="true" />{m.loan_mark_returned()}
															</button>
															<button
																class="btn-icon size-8"
																aria-label={m.loan_edit()}
																onclick={() =>
																	(loanDialog = {
																		open: true,
																		itemId: it.id,
																		loan: ln,
																		direction: 'out'
																	})}
															>
																<HandHelping size={15} />
															</button>
														{:else if !digital}
															<button
																class="btn-ghost min-h-8 px-2 text-label-md"
																onclick={() =>
																	(loanDialog = {
																		open: true,
																		itemId: it.id,
																		loan: null,
																		direction: ['borrowed', 'library_loan'].includes(
																			it.ownership ?? ''
																		)
																			? 'in'
																			: 'out'
																	})}
															>
																<HandHelping size={15} aria-hidden="true" />{(it.ownership ??
																	'owned') === 'owned'
																	? m.loan_lend()
																	: m.loan_record()}
															</button>
														{/if}
														<button
															class="btn-icon size-8"
															aria-label={m.edit_copy()}
															onclick={() =>
																(itemDialog = { open: true, editionId: e.id, digital, item: it })}
														>
															<Pencil size={15} />
														</button>
														<button
															class="btn-icon size-8"
															aria-label={m.delete_copy()}
															onclick={() =>
																remove(
																	'/api/v1/libraries/{library_id}/items/{entity_id}',
																	'/api/v1/libraries/{library_id}/items/{entity_id}/restore',
																	it.id,
																	it.version
																)}
														>
															<Trash size={15} />
														</button>
													</span>
												{/if}
												{#if filesOf(it.id).length}
													<FileList
														libraryId={lib.id}
														files={filesOf(it.id)}
														onremove={(f) =>
															remove(
																'/api/v1/libraries/{library_id}/files/{entity_id}',
																'/api/v1/libraries/{library_id}/files/{entity_id}/restore',
																f.id,
																f.version
															)}
													/>
												{/if}
											</li>
										{:else}
											<li class="py-2.5 text-body-md text-on-surface-variant">{m.no_copies()}</li>
										{/each}
									</ul>
									{#if canEdit()}
										<button
											class="btn-ghost mt-1 -ml-2 min-h-8 px-2 text-label-md"
											onclick={() =>
												(itemDialog = { open: true, editionId: e.id, digital, item: null })}
										>
											<Plus size={15} aria-hidden="true" />{m.add_copy()}
										</button>
									{/if}
								</article>
							{:else}
								<p class="text-body-md text-on-surface-variant">{m.no_editions()}</p>
							{/each}
						</div>
					</section>
				</Tabs.Content>
			</Tabs.Root>
		</div>
	</div>
</div>

{#if canEdit()}
	<Modal bind:open={addFile} title={m.file_add()}>
		<FileDrop libraryId={lib.id} workId={w.id} onstart={() => goto(`/l/${lib.id}/files`)} />
	</Modal>
	<WorkEdit bind:open={editWork} libraryId={lib.id} detail={d} onsaved={reload} />
	<EditionEdit
		bind:open={editionDialog.open}
		libraryId={lib.id}
		workId={w.id}
		edition={editionDialog.edition}
		onsaved={reload}
	/>
	<LoanEdit
		bind:open={loanDialog.open}
		libraryId={lib.id}
		itemId={loanDialog.itemId}
		loan={loanDialog.loan}
		direction={loanDialog.direction}
		{people}
		onsaved={async () => {
			await reload();
			people = await getPeople(lib.id);
		}}
	/>
	<ItemEdit
		bind:open={itemDialog.open}
		libraryId={lib.id}
		editionId={itemDialog.editionId}
		digital={itemDialog.digital}
		item={itemDialog.item}
		onsaved={reload}
	/>
	<Confirm
		bind:open={confirmDelete}
		title={m.move_to_trash()}
		text={m.confirm_trash_book({ title: w.title ?? '' })}
		confirmLabel={m.move_to_trash()}
		danger
		onconfirm={deleteWork}
	/>
{/if}

<Modal bind:open={newListOpen} title={m.list_new()}>
	<form id="work-new-list" onsubmit={createList}>
		<label class="flex flex-col gap-1.5">
			<span class="text-label-lg">{m.name()}</span>
			<input class="input" required maxlength="200" bind:value={newListName} />
		</label>
	</form>
	{#snippet footer()}
		<button class="btn-ghost" onclick={() => (newListOpen = false)}>{m.cancel()}</button>
		<button class="btn-primary" form="work-new-list" disabled={!newListName.trim()}>
			{m.save()}
		</button>
	{/snippet}
</Modal>
