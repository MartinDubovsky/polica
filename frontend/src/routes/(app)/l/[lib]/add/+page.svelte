<script lang="ts">
	import Camera from '@lucide/svelte/icons/camera';
	import Check from '@lucide/svelte/icons/check';
	import FileSpreadsheet from '@lucide/svelte/icons/file-spreadsheet';
	import MapPin from '@lucide/svelte/icons/map-pin';
	import PenLine from '@lucide/svelte/icons/pen-line';
	import ChevronRight from '@lucide/svelte/icons/chevron-right';
	import { onMount, tick, untrack } from 'svelte';
	import { goto } from '$app/navigation';
	import { page } from '$app/state';
	import { addModeOf, addModes, type AddMode } from '#lib/addModes.ts';
	import { api, client, mediaUrl, type Schemas } from '#lib/api/client.ts';
	import Alert from '#lib/components/Alert.svelte';
	import BookForm from '#lib/components/BookForm.svelte';
	import CoverInput from '#lib/components/CoverInput.svelte';
	import FileDrop from '#lib/components/FileDrop.svelte';
	import EmptyState from '#lib/components/EmptyState.svelte';
	import IsbnScanner from '#lib/components/IsbnScanner.svelte';
	import MoreMenu from '#lib/components/MoreMenu.svelte';
	import PageHead from '#lib/components/PageHead.svelte';
	import { primeSound } from '#lib/beep.ts';
	import Spinner from '#lib/components/Spinner.svelte';
	import { books, copies, errorMessage } from '#lib/i18n.ts';
	import { canEdit } from '#lib/library.svelte.ts';
	import { bookcaseOf, getLocations, type LocationTree } from '#lib/locations.ts';
	import { bookcaseHref } from '#lib/photos.ts';
	import { m } from '#lib/paraglide/messages.js';
	import { toast } from '#lib/toasts.svelte.ts';
	import type { PageProps } from './$types';

	let { data }: PageProps = $props();
	const lib = $derived(data.library);

	// ?mode= opens one way of adding; ?scan=1 is the older address of the scanner
	const wanted = $derived(
		addModeOf(page.url.searchParams.get('mode')) ??
			(page.url.searchParams.get('scan') ? 'scan' : null)
	);
	let mode = $state<AddMode>(untrack(() => wanted) ?? 'search');
	// the add sheet can be used on this page too
	$effect(() => {
		if (wanted && wanted !== untrack(() => mode)) setMode(wanted);
	});
	onMount(() => {
		if (mode === 'manual' || mode === 'shelf') setMode(mode);
	});

	// the book being added: metadata (or an empty form) + "do we have it?" result
	let candidate = $state<{ meta: Schemas['BookMetadata'] | null; key: number } | null>(null);
	let holdings = $state<Schemas['HoldingOut'][]>([]);
	let looking = $state(false);
	let error = $state('');
	// where the copies we already have stand
	let tree = $state<LocationTree | null>(null);
	$effect(() => {
		if (holdings.some((h) => h.items.some((i) => i.shelf_id)) && !tree) {
			void loadTree();
		}
	});
	const loadTree = () =>
		getLocations(lib.id)
			.then((t) => (tree = t))
			.catch((e) => (error = errorMessage(e)));
	const placesOf = (h: Schemas['HoldingOut']) =>
		tree
			? h.items.flatMap((i) => {
					const at = bookcaseOf(tree!, i.shelf_id);
					const shelf = at?.bookcase.shelves.find((s) => s.id === i.shelf_id);
					return at && shelf
						? [
								{
									id: i.id,
									href: bookcaseHref(lib.id, at.bookcase.id, i.id),
									label: `${at.room.name} › ${at.bookcase.name} › ${shelf.name}`
								}
							]
						: [];
				})
			: [];
	let isbnInput = $state('');
	let lastAdded = $state<{ workId: string; title: string } | null>(null);
	let key = 0;

	// scanning: the camera gives way to the book just read, until it is added or cancelled
	let scanned = $state('');
	let scanShelf = $state<string | null>(null);
	let typed = false; // the ISBN came from the field, not from the camera
	let isbnField = $state<HTMLInputElement>();
	const reviewing = $derived(mode === 'scan' && (looking || candidate !== null));
	async function scanNext() {
		lookups++; // an answer still on its way is no longer wanted
		looking = false;
		candidate = null;
		holdings = [];
		error = '';
		isbnInput = '';
		await tick();
		if (typed) isbnField?.focus();
	}
	let lookups = 0;

	async function lookupIsbn(isbn: string) {
		const id = ++lookups;
		scanned = isbn;
		lastAdded = null;
		error = '';
		looking = true;
		candidate = null;
		holdings = [];
		try {
			const path = { library_id: lib.id, isbn };
			const [have, meta] = await Promise.all([
				api(
					client.GET('/api/v1/libraries/{library_id}/holdings/isbn/{isbn}', { params: { path } })
				),
				api(
					client.GET('/api/v1/libraries/{library_id}/metadata/isbn/{isbn}', { params: { path } })
				).catch(() => null)
			]);
			if (id !== lookups) return;
			holdings = have;
			candidate = { meta: meta ?? emptyMeta(isbn), key: ++key };
			if (!meta) error = m.isbn_not_found();
		} catch (e) {
			if (id === lookups) error = errorMessage(e);
		} finally {
			if (id === lookups) looking = false;
		}
	}

	/** Blank metadata for a book entered by hand. */
	function emptyMeta(isbn13: string | null = null): Schemas['BookMetadata'] {
		return {
			source: 'manual',
			isbn13,
			isbn10: null,
			title: null,
			subtitle: null,
			authors: [],
			publisher: null,
			published_year: null,
			language: null,
			page_count: null,
			description: null,
			genres: [],
			subjects: [],
			cover_urls: [],
			external_ids: {},
			links: [],
			community_rating: null,
			community_rating_count: null,
			toc_text: null,
			toc_url: null
		};
	}

	// search by title / author in external sources
	let q = $state('');
	let results = $state<Schemas['BookMetadata'][] | null>(null);
	async function searchMeta(e?: SubmitEvent) {
		e?.preventDefault();
		if (q.trim().length < 2) return;
		// one field for both: digits of an ISBN go straight to that edition
		const isbn = q.replace(/[\s-]/g, '');
		if (mode === 'search' && /^(\d{9}[\dXx]|97[89]\d{10})$/.test(isbn)) return lookupIsbn(isbn);
		error = '';
		looking = true;
		results = null;
		try {
			results = await api(
				client.GET('/api/v1/libraries/{library_id}/metadata/search', {
					params: { path: { library_id: lib.id }, query: { q: q.trim() } }
				})
			);
		} catch (err) {
			error = errorMessage(err);
		} finally {
			looking = false;
		}
	}

	async function pick(meta: Schemas['BookMetadata']) {
		if (meta.isbn13) {
			const have = await api(
				client.GET('/api/v1/libraries/{library_id}/holdings/isbn/{isbn}', {
					params: { path: { library_id: lib.id, isbn: meta.isbn13 } }
				})
			).catch(() => []);
			holdings = have;
		} else holdings = [];
		candidate = { meta, key: ++key };
	}

	function added(result: Schemas['AddedBook'], title: string) {
		const undo = async () => {
			try {
				await api(
					client.POST('/api/v1/libraries/{library_id}/history/{group_id}/revert', {
						params: { path: { library_id: lib.id, group_id: result.group_id } }
					})
				);
				toast(m.undone());
				lastAdded = null;
			} catch (e) {
				toast(errorMessage(e), { tone: 'error' });
			}
		};
		toast(m.book_added({ title }), { action: { label: m.undo(), run: undo } });
		if (mode === 'scan') {
			// keep scanning: the next book follows
			lastAdded = { workId: result.work_id, title };
			void scanNext();
		} else {
			void goto(`/l/${lib.id}/works/${result.work_id}`);
		}
	}

	// adding a book by a photo of its cover: read the text on it, then search
	let photo = $state<string | null>(null);
	let reading = $state(false);
	async function coverTaken(mediaId: string) {
		photo = mediaId;
		error = '';
		results = null;
		reading = true;
		q = '';
		try {
			const info = await api(
				client.GET('/api/v1/libraries/{library_id}/ocr', {
					params: { path: { library_id: lib.id } }
				})
			);
			const langs = (['sk', 'cs', 'en', 'de'] as const).filter((l) => info.languages.includes(l));
			if (langs.length) {
				const out = await api(
					client.POST('/api/v1/libraries/{library_id}/ocr', {
						params: { path: { library_id: lib.id } },
						body: { media_id: mediaId, languages: langs.slice(0, 3) }
					})
				);
				q = coverQuery(out.text);
			}
		} catch {
			/* no text: the search stays empty */
		} finally {
			reading = false;
		}
		if (q) await searchMeta();
		else error = m.cover_no_text();
	}

	/** The words worth searching for: OCR of a cover is noisy (decorations, logos). */
	function coverQuery(text: string): string {
		return text
			.split(/\s+/)
			.map((w) => w.replace(/[^\p{L}\p{N}'’-]/gu, ''))
			.filter((w) => /\p{L}{2,}/u.test(w))
			.slice(0, 8)
			.join(' ');
	}

	function setMode(next: AddMode) {
		lookups++;
		looking = false;
		mode = next;
		error = '';
		results = null;
		holdings = [];
		photo = null;
		candidate = next === 'manual' ? { meta: null, key: ++key } : null;
		if (next === 'shelf' && !tree) void loadTree();
	}

	const cases = $derived(
		(tree?.rooms ?? []).flatMap((r) => r.bookcases.map((b) => ({ ...b, room: r.name })))
	);

	// the chosen way is in view even when the row of tabs is longer than a phone
	let tabRow = $state<HTMLElement>();
	$effect(() => {
		void mode;
		const on = tabRow?.querySelector<HTMLElement>('[aria-selected="true"]');
		if (tabRow && on) tabRow.scrollLeft = on.offsetLeft - (tabRow.clientWidth - on.offsetWidth) / 2;
	});
</script>

<svelte:head><title>{m.add_book()} · Polica</title></svelte:head>

<div class="page max-w-4xl">
	<PageHead title={m.add_book()}>
		{#if canEdit()}
			<MoreMenu
				items={[{ label: m.add_import_csv(), icon: FileSpreadsheet, href: `/l/${lib.id}/add/csv` }]}
			/>
		{/if}
	</PageHead>

	{#if !canEdit()}
		<Alert>{m.error_forbidden()}</Alert>
	{:else}
		<div bind:this={tabRow} class="chip-row mb-4" role="tablist" aria-label={m.add_book()}>
			{#each addModes as t (t.mode)}
				{@const Icon = t.icon}
				<button
					role="tab"
					aria-selected={mode === t.mode}
					class="chip min-h-10 px-4 text-label-lg"
					data-state={mode === t.mode ? 'on' : 'off'}
					onclick={() => {
						if (t.mode === 'scan') primeSound();
						setMode(t.mode);
					}}
				>
					<Icon size={18} aria-hidden="true" />{t.label()}
				</button>
			{/each}
		</div>

		{#if mode === 'scan'}
			<!-- out of sight, but the camera stays on: the next book is scanned without a wait -->
			<div class={reviewing ? 'sr-only' : 'mb-4 grid gap-4 md:grid-cols-2'} inert={reviewing}>
				<IsbnScanner
					paused={reviewing}
					ondetect={(isbn) => {
						typed = false;
						void lookupIsbn(isbn);
					}}
				/>
				<div class="flex flex-col gap-3">
					<form
						class="flex gap-2"
						onsubmit={(e) => {
							e.preventDefault();
							typed = true;
							if (isbnInput.trim()) void lookupIsbn(isbnInput.trim());
						}}
					>
						<label class="sr-only" for="isbn-input">ISBN</label>
						<input
							id="isbn-input"
							bind:this={isbnField}
							class="input"
							inputmode="numeric"
							placeholder={m.isbn_placeholder()}
							bind:value={isbnInput}
						/>
						<button class="btn-primary" type="submit">{m.look_up()}</button>
					</form>
					<p class="text-body-sm text-on-surface-variant">{m.scan_explain()}</p>
					{#if lastAdded}
						<div
							class="flex items-center gap-2 rounded-md bg-success-container px-3 py-2 text-body-md text-on-success-container"
						>
							<Check size={18} aria-hidden="true" />
							<span class="min-w-0 flex-1 truncate">
								{m.book_added({ title: lastAdded.title })}
							</span>
							<a class="underline" href="/l/{lib.id}/works/{lastAdded.workId}">{m.open()}</a>
						</div>
					{/if}
				</div>
			</div>
		{:else if mode === 'cover' && !photo}
			<div class="mb-6 grid items-start gap-6 sm:grid-cols-[minmax(0,14rem)_1fr]">
				<div class="mx-auto w-48 sm:w-full">
					<CoverInput libraryId={lib.id} big onchange={coverTaken} />
				</div>
				<p class="max-w-prose text-body-lg text-on-surface-variant">{m.cover_mode_intro()}</p>
			</div>
		{:else if mode === 'cover' && photo && !candidate}
			<div class="mb-6 flex items-start gap-4">
				<img
					src={mediaUrl(lib.id, photo, '200')}
					alt={m.cover_yours()}
					class="aspect-[2/3] w-16 shrink-0 rounded-sm object-cover shadow-cover animate-fade"
				/>
				<div class="flex min-w-0 flex-1 flex-col gap-2">
					<form
						class="flex gap-2"
						role="search"
						aria-label={m.add_mode_search()}
						onsubmit={searchMeta}
					>
						<label class="sr-only" for="cover-q">{m.add_mode_search()}</label>
						<input
							id="cover-q"
							class="input"
							placeholder={reading ? m.cover_reading() : m.meta_search_placeholder()}
							disabled={reading}
							bind:value={q}
						/>
						<button class="btn-primary" type="submit" disabled={reading}>{m.search()}</button>
					</form>
					<p class="text-body-sm text-on-surface-variant">{m.cover_text_hint()}</p>
					<div class="flex flex-wrap gap-2">
						<button class="btn-ghost -ml-3 min-h-9" onclick={() => setMode('cover')}>
							<Camera size={16} aria-hidden="true" />{m.cover_another()}
						</button>
						<button
							class="btn-ghost min-h-9"
							onclick={() => (candidate = { meta: null, key: ++key })}
						>
							<PenLine size={16} aria-hidden="true" />{m.add_mode_manual()}
						</button>
					</div>
				</div>
			</div>
		{:else if mode === 'search' && !candidate}
			<form
				class="mb-4 flex gap-2"
				role="search"
				aria-label={m.add_opt_search()}
				onsubmit={searchMeta}
			>
				<label class="sr-only" for="meta-q">{m.add_opt_search()}</label>
				<input id="meta-q" class="input" placeholder={m.add_opt_search()} bind:value={q} />
				<button class="btn-primary" type="submit">{m.search()}</button>
			</form>
		{:else if mode === 'file'}
			<FileDrop libraryId={lib.id} onstart={() => goto(`/l/${lib.id}/files`)} />
		{:else if mode === 'shelf'}
			<p class="mb-3 max-w-prose text-body-md text-on-surface-variant">{m.add_opt_shelf_text()}</p>
			{#if tree && cases.length === 0}
				<EmptyState title={m.map_empty()} text={m.add_shelf_none()}>
					<a class="btn-primary" href="/l/{lib.id}/map">{m.map_title()}</a>
				</EmptyState>
			{:else if tree}
				<h2 class="mb-2 text-title-md">{m.add_shelf_pick()}</h2>
				<ul class="card divide-y divide-outline-variant">
					{#each cases as b (b.id)}
						<li>
							<a
								class="flex min-h-14 items-center gap-3 px-4 py-2 transition-colors duration-120 hover:bg-surface-container-low"
								href="/l/{lib.id}/map/{b.id}?photo=1"
							>
								<span class="min-w-0 flex-1">
									<span class="block truncate text-title-md">{b.name}</span>
									<span class="block truncate text-body-sm text-on-surface-variant">
										{b.room} · {books(b.shelves.reduce((n, x) => n + x.item_count, 0))}
									</span>
								</span>
								<ChevronRight size={20} class="text-on-surface-variant" aria-hidden="true" />
							</a>
						</li>
					{/each}
				</ul>
			{:else if !error}
				<Spinner />
			{/if}
		{/if}

		{#if error}<div class="mb-4"><Alert tone="warning">{error}</Alert></div>{/if}

		{#if (looking && !reviewing) || reading}
			<Spinner />
		{:else if (mode === 'search' || mode === 'cover') && !candidate && results}
			{#if results.length === 0}
				<EmptyState title={m.no_results()} text={m.meta_no_results()}>
					<button
						class="btn-outline"
						onclick={() =>
							mode === 'cover' ? (candidate = { meta: null, key: ++key }) : setMode('manual')}
					>
						{m.add_mode_manual()}
					</button>
				</EmptyState>
			{:else}
				<ul class="flex flex-col gap-2">
					{#each results as r, i (i)}
						<li>
							<button
								class="card flex w-full items-center gap-4 p-3 text-left transition-colors duration-120 hover:bg-surface-container-low"
								onclick={() => pick(r)}
							>
								{#if r.cover_urls[0]}
									<img
										src="/api/v1/libraries/{lib.id}/metadata/cover?url={encodeURIComponent(
											r.cover_urls[0]
										)}"
										alt=""
										loading="lazy"
										class="aspect-[2/3] w-12 rounded-sm object-cover"
									/>
								{:else}
									<div class="aspect-[2/3] w-12 rounded-sm bg-primary-tint"></div>
								{/if}
								<div class="min-w-0">
									<div class="truncate font-headline text-title-md">{r.title}</div>
									<div class="truncate text-body-sm text-on-surface-variant">
										{[r.authors.join(', '), r.publisher, r.published_year]
											.filter(Boolean)
											.join(' · ')}
									</div>
									{#if r.isbn13}<div class="text-body-sm text-on-surface-variant tabular-nums">
											ISBN {r.isbn13}
										</div>{/if}
								</div>
							</button>
						</li>
					{/each}
				</ul>
			{/if}
		{/if}

		{#if holdings.length > 0}
			<div class="mb-6">
				<Alert tone="info">
					<p class="text-label-lg">{m.already_have()}</p>
					<ul class="mt-1">
						{#each holdings as h (h.work.id)}
							<li>
								<a class="underline" href="/l/{lib.id}/works/{h.work.id}">{h.work.title}</a>
								· {copies(h.items.length)}
								{#each placesOf(h) as p (p.id)}
									<a class="ml-1 inline-flex items-center gap-1 underline" href={p.href}>
										<MapPin size={14} aria-hidden="true" />{p.label}
									</a>
								{/each}
							</li>
						{/each}
					</ul>
					<p class="mt-1 text-body-sm">{m.already_have_hint()}</p>
				</Alert>
			</div>
		{/if}

		{#if reviewing}
			<section class="card flex max-w-xl flex-col gap-4 p-4 animate-enter md:p-5">
				<p
					class="flex items-center gap-2 text-label-lg text-on-success-container"
					role="status"
					aria-live="polite"
				>
					<span
						class="flex size-7 animate-pop items-center justify-center rounded-full bg-success text-surface"
					>
						<Check size={18} strokeWidth={3} aria-hidden="true" />
					</span>
					<span class="tabular-nums">{m.scan_read({ isbn: scanned })}</span>
				</p>
				{#if candidate}
					{#key candidate.key}
						<BookForm
							libraryId={lib.id}
							meta={candidate.meta}
							quick
							bind:shelfId={scanShelf}
							oncancel={scanNext}
							onadded={added}
						/>
					{/key}
				{:else}
					<div class="flex gap-4">
						<div
							class="aspect-[2/3] w-28 shrink-0 animate-pulse rounded-cover bg-primary-tint sm:w-36"
						></div>
						<p class="text-body-lg text-on-surface-variant">{m.scan_looking()}</p>
					</div>
					<div class="flex justify-end gap-2">
						<button class="btn-outline" type="button" onclick={scanNext}>{m.cancel()}</button>
						<button class="btn-primary flex-1 sm:flex-none" type="button" disabled>
							{m.scan_add_next()}
						</button>
					</div>
				{/if}
			</section>
		{:else if candidate}
			{#key candidate.key}
				<div class="card p-4 animate-enter md:p-5">
					<div class="mb-4 flex items-center justify-between gap-2">
						<h2 class="text-headline-md">{m.check_and_add()}</h2>
						{#if mode !== 'manual'}
							<button class="btn-ghost" onclick={() => ((candidate = null), (holdings = []))}>
								{m.cancel()}
							</button>
						{/if}
					</div>
					<BookForm libraryId={lib.id} meta={candidate.meta} {photo} onadded={added} />
				</div>
			{/key}
		{/if}
	{/if}
</div>
