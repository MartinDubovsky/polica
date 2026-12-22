<script lang="ts">
	import ALargeSmall from '@lucide/svelte/icons/a-large-small';
	import ArrowLeft from '@lucide/svelte/icons/arrow-left';
	import Bookmark from '@lucide/svelte/icons/bookmark';
	import BookmarkCheck from '@lucide/svelte/icons/bookmark-check';
	import ChevronLeft from '@lucide/svelte/icons/chevron-left';
	import ChevronRight from '@lucide/svelte/icons/chevron-right';
	import Copy from '@lucide/svelte/icons/copy';
	import MessageSquareText from '@lucide/svelte/icons/message-square-text';
	import List from '@lucide/svelte/icons/list';
	import Search from '@lucide/svelte/icons/search';
	import Trash from '@lucide/svelte/icons/trash';
	import Undo2 from '@lucide/svelte/icons/undo-2';
	import X from '@lucide/svelte/icons/x';
	import { onMount, tick, untrack } from 'svelte';
	import { afterNavigate, beforeNavigate } from '$app/navigation';
	import { page } from '$app/state';
	import { api, client, type Schemas } from '#lib/api/client.ts';
	import Alert from '#lib/components/Alert.svelte';
	import Modal from '#lib/components/Modal.svelte';
	import Rating from '#lib/components/Rating.svelte';
	import ReaderPanel from '#lib/components/reader/ReaderPanel.svelte';
	import ReaderSettings from '#lib/components/reader/ReaderSettings.svelte';
	import Segmented from '#lib/components/Segmented.svelte';
	import Spinner from '#lib/components/Spinner.svelte';
	import { today } from '#lib/dates.ts';
	import { fileUrl } from '#lib/files.ts';
	import { errorMessage } from '#lib/i18n.ts';
	import { canEdit } from '#lib/library.svelte.ts';
	import { m } from '#lib/paraglide/messages.js';
	import type { Engine, Hit, Place, Selected, Zone } from '#lib/reader/engine.ts';
	import { PlaceKeeper } from '#lib/reader/progress.ts';
	import { reader } from '#lib/reader/settings.svelte.ts';
	import { applyTheme, session, type Theme } from '#lib/session.svelte.ts';
	import { toast } from '#lib/toasts.svelte.ts';
	import type { PageProps } from './$types';

	type Note = Schemas['NoteOut'];
	type Color = 'yellow' | 'blue' | 'green' | 'violet';
	const COLORS: { value: Color; class: string; label: () => string }[] = [
		{ value: 'yellow', class: 'bg-mark-yellow', label: m.reader_color_yellow },
		{ value: 'blue', class: 'bg-mark-blue', label: m.reader_color_blue },
		{ value: 'green', class: 'bg-mark-green', label: m.reader_color_green },
		{ value: 'violet', class: 'bg-mark-violet', label: m.reader_color_violet }
	];

	let { data }: PageProps = $props();
	// one page = one book: another file is another visit
	const { library, book } = untrack(() => data);
	const lib = { library_id: library.id };
	const file = book.file;
	const pdf = file.format === 'pdf';
	const keeper = new PlaceKeeper(library.id, book.position);

	let host = $state<HTMLDivElement>();
	let engine = $state.raw<Engine | null>(null);
	let failed = $state('');
	let place = $state.raw<Place | null>(null);
	let bars = $state(true);
	let panel = $state<'contents' | 'search' | 'settings' | null>(null);
	let tab = $state<'contents' | 'bookmarks' | 'marks'>('contents');
	let bookmarks = $state(book.bookmarks);
	let notes = $state<Note[]>(book.highlights);
	let selected = $state.raw<Selected | null>(null);
	let activeId = $state<string | null>(null);
	let color = $state<Color>('yellow');
	/** where a jump (contents, search, a link) came from */
	let origin = $state.raw<Place | null>(null);
	let reading = $state.raw(book.reading);
	let finishing = $state(false);
	let finishAsked = false;

	type Anchor = { file_id: string; locator: string; fraction: number; color: Color };
	const anchorOf = (n: Note) => n.anchor as Anchor | null;
	const active = $derived(notes.find((n) => n.id === activeId) ?? null);
	const mayEdit = (n: Note) => Boolean(n.personal) || canEdit();
	const percent = (f: number) => `${Math.round(f * 100)} %`;
	const here = $derived(place ? bookmarks.find((b) => b.locator === place!.locator) : undefined);
	const contentsNow = $derived.by(() => {
		if (!engine || !place) return -1;
		return engine.contents.findLastIndex((c) => c.label === place!.chapter);
	});

	// ---- the paper: the colours of the whole page change, so the bars match
	$effect(() => {
		const root = document.documentElement;
		if (reader.paper === 'auto') applyTheme((session.user?.theme as Theme) ?? 'system');
		else root.dataset.theme = reader.paper;
		const settings = { ...reader };
		untrack(() => engine)?.apply(settings);
	});
	$effect(() => () => applyTheme((session.user?.theme as Theme) ?? 'system'));

	// ---- opening
	onMount(() => {
		let gone = false;
		open().catch((e) => {
			console.error(e);
			if (!gone) failed = m.reader_failed();
		});

		async function open() {
			const at = page.url.searchParams.get('at');
			const start = at ?? book.position?.locator ?? null;
			const on = {
				onplace,
				onselect,
				onmark: (id: string) => {
					selected = null;
					activeId = id;
				},
				ontap,
				onjump: remember,
				onkey
			};
			let made: Engine;
			if (pdf) {
				const { openPdf } = await import('#lib/reader/pdf.ts');
				made = await openPdf(host!, fileUrl(library.id, file.id), start, { ...reader }, on, (n) =>
					m.note_page_short({ page: n })
				);
			} else {
				const [{ openEpub }, response] = await Promise.all([
					import('#lib/reader/epub.ts'),
					fetch(fileUrl(library.id, file.id))
				]);
				if (!response.ok) throw new Error(String(response.status));
				made = await openEpub(host!, await response.blob(), start, { ...reader }, on);
			}
			if (gone) return made.destroy();
			engine = made;
			// a phone gets the whole screen for the book, once the user has seen the bars
			if (window.matchMedia('(max-width: 639px)').matches) setTimeout(() => hideBars(), 2500);
		}

		return () => {
			gone = true;
			engine?.destroy();
		};
	});

	$effect(() => {
		engine?.mark(
			notes.flatMap((n) => {
				const a = anchorOf(n);
				return a ? [{ id: n.id, locator: a.locator, color: a.color }] : [];
			})
		);
	});

	// ---- the place
	let touched = false;
	function hideBars() {
		if (!touched && !panel) bars = false;
	}

	function onplace(p: Place) {
		place = p;
		keeper.put({ file: file.id, locator: p.locator, fraction: p.fraction });
		if (p.fraction >= 0.999 && engine && !finishAsked) void askFinished();
		else if (p.fraction < 0.99) finishing = false;
	}

	/** At the end of the book: offer to write down that it is read. */
	async function askFinished() {
		finishAsked = true;
		await keeper.flush();
		const now = await api(
			client.GET('/api/v1/libraries/{library_id}/files/{file_id}/open', {
				params: { path: { ...lib, file_id: file.id } }
			})
		).catch(() => null);
		reading = now?.reading ?? null;
		if (reading && canEdit()) finishing = true;
	}

	async function finish() {
		if (!reading) return;
		try {
			await api(
				client.PATCH('/api/v1/libraries/{library_id}/readings/{entity_id}', {
					params: { path: { ...lib, entity_id: reading.id } },
					body: {
						status: 'finished',
						finished_on: today(),
						rating: reading.rating,
						version: reading.version
					}
				})
			);
			finishing = false;
			toast(m.reader_finished_done());
		} catch (e) {
			toast(errorMessage(e), { tone: 'error' });
		}
	}

	async function checkElsewhere() {
		const now = await keeper.elsewhere(file.id);
		if (!now || !engine) return;
		toast(m.reader_elsewhere({ percent: percent(now.fraction) }), {
			ms: 15_000,
			action: {
				label: m.reader_elsewhere_go(),
				run: () => {
					remember();
					return engine?.goTo(now.locator);
				}
			}
		});
	}
	function onvisibility() {
		if (document.visibilityState === 'hidden') void keeper.flush();
		else {
			void checkElsewhere();
			void stayAwake();
		}
	}
	beforeNavigate(() => keeper.stop());

	// ---- the screen stays on while somebody turns pages
	let awake: WakeLockSentinel | null = null;
	let awakeTimer = 0;
	async function stayAwake() {
		clearTimeout(awakeTimer);
		awakeTimer = window.setTimeout(() => void awake?.release(), 10 * 60_000);
		if (awake && !awake.released) return;
		awake = (await navigator.wakeLock?.request('screen').catch(() => null)) ?? null;
	}
	$effect(() => {
		if (place) void stayAwake();
	});
	$effect(() => () => {
		clearTimeout(awakeTimer);
		void awake?.release();
	});

	// ---- moving
	let inside = false;
	afterNavigate(({ from }) => (inside = !!from));
	const workHref = `/l/${library.id}/works/${book.work.id}`;
	function leave(e: MouseEvent) {
		// back to where the book was opened from, not one more page in the history
		if (!inside || e.ctrlKey || e.metaKey || e.shiftKey) return;
		e.preventDefault();
		history.back();
	}

	function remember() {
		if (place) origin = place;
	}
	async function jump(target: string) {
		remember();
		panel = null;
		await engine?.goTo(target);
	}
	function back() {
		const to = origin;
		origin = null;
		if (to) void engine?.goTo(to.locator);
	}

	function ontap(zone: Zone) {
		touched = true;
		if (activeId || selected) {
			activeId = selected = null;
			return;
		}
		if (zone === 'left') engine?.left();
		else if (zone === 'right') engine?.right();
		else bars = !bars;
	}

	function onkey(e: KeyboardEvent) {
		touched = true;
		if (e.defaultPrevented || e.altKey || panel || finishing || commenting) return;
		if (e.ctrlKey || e.metaKey) {
			if (e.key.toLowerCase() === 'f') {
				e.preventDefault();
				panel = 'search';
			}
			return;
		}
		const t = e.target as HTMLElement | null;
		if (t?.closest?.('input, textarea, select, [role="menu"]')) return;
		if (e.key === ' ' && t?.closest?.('button, a')) return;
		const run: Record<string, (() => void) | undefined> = {
			ArrowLeft: () => engine?.left(),
			ArrowRight: () => engine?.right(),
			PageUp: () => engine?.prev(),
			PageDown: () => engine?.next(),
			' ': () => (e.shiftKey ? engine?.prev() : engine?.next()),
			b: () => void toggleBookmark(),
			c: () => (panel = 'contents'),
			'+': () => engine?.zoom?.(1),
			'-': () => engine?.zoom?.(-1),
			Escape: () => {
				if (activeId || selected) {
					activeId = selected = null;
					engine?.deselect();
				} else bars = !bars;
			}
		};
		if (e.key === 'Tab') bars = true; // so there is something to move to
		const act = run[e.key];
		if (!act) return;
		e.preventDefault();
		act();
	}

	// ---- bookmarks
	async function toggleBookmark() {
		if (!place) return;
		try {
			if (here) return void (await removeBookmark(here.id));
			const label = place.chapter ?? (place.page ? m.note_page_short({ page: place.page }) : '');
			const made = await api(
				client.POST('/api/v1/libraries/{library_id}/files/{file_id}/bookmarks', {
					params: { path: { ...lib, file_id: file.id } },
					body: { locator: place.locator, fraction: place.fraction, label: label.slice(0, 300) }
				})
			);
			bookmarks = [...bookmarks, made].sort((a, b) => a.fraction - b.fraction);
		} catch (e) {
			toast(errorMessage(e), { tone: 'error' });
		}
	}
	async function removeBookmark(id: string) {
		await api(
			client.DELETE('/api/v1/libraries/{library_id}/bookmarks/{bookmark_id}', {
				params: { path: { ...lib, bookmark_id: id } }
			})
		);
		bookmarks = bookmarks.filter((b) => b.id !== id);
	}

	// ---- highlights: notes of the kind "highlight" with a place in the file
	function onselect(s: Selected | null) {
		selected = s;
		if (s) activeId = null;
	}
	async function highlight(c: Color): Promise<Note | null> {
		const s = selected;
		if (!s || !place) return null;
		color = c;
		try {
			const made = await api(
				client.POST('/api/v1/libraries/{library_id}/notes', {
					params: { path: lib },
					body: {
						work_id: book.work.id,
						edition_id: book.edition_id,
						person_id: book.person_id,
						kind: 'highlight',
						text: s.text.slice(0, 20_000),
						page: s.page,
						anchor: { file_id: file.id, locator: s.locator, fraction: place.fraction, color: c },
						personal: true
					}
				})
			);
			notes = [...notes, made];
			selected = null;
			engine?.deselect();
			return made;
		} catch (e) {
			toast(errorMessage(e), { tone: 'error' });
			return null;
		}
	}
	async function change(
		n: Note,
		body: { comment?: string | null; personal?: boolean; anchor?: Anchor }
	) {
		try {
			const saved = await api(
				client.PATCH('/api/v1/libraries/{library_id}/notes/{entity_id}', {
					params: { path: { ...lib, entity_id: n.id } },
					body: { ...body, version: n.version }
				})
			);
			notes = notes.map((x) => (x.id === n.id ? saved : x));
			return true;
		} catch (e) {
			toast(errorMessage(e), { tone: 'error' });
			return false;
		}
	}
	async function removeNote(n: Note) {
		const path = { ...lib, entity_id: n.id };
		try {
			await api(
				client.DELETE('/api/v1/libraries/{library_id}/notes/{entity_id}', { params: { path } })
			);
			notes = notes.filter((x) => x.id !== n.id);
			activeId = null;
			toast(m.reader_mark_removed(), {
				action: {
					label: m.undo(),
					run: async () => {
						const again = await api(
							client.POST('/api/v1/libraries/{library_id}/notes/{entity_id}/restore', {
								params: { path }
							})
						);
						notes = [...notes, again];
					}
				}
			});
		} catch (e) {
			toast(errorMessage(e), { tone: 'error' });
		}
	}
	async function copy(text: string) {
		try {
			await navigator.clipboard.writeText(text);
			toast(m.copied());
		} catch {
			toast(m.copy_failed(), { tone: 'error' });
		}
	}

	let commenting = $state(false);
	let comment = $state('');
	let shared = $state(false);
	async function startComment() {
		const n = active ?? (await highlight(color));
		if (!n) return;
		activeId = n.id;
		comment = n.comment ?? '';
		shared = !n.personal;
		commenting = true;
	}
	async function saveComment(e: SubmitEvent) {
		e.preventDefault();
		if (!active) return;
		const ok = await change(active, {
			comment: comment.trim() || null,
			...(canEdit() ? { personal: !shared } : {})
		});
		if (ok) {
			commenting = false;
			activeId = null;
		}
	}

	const sortedNotes = $derived(
		[...notes].sort((a, b) => (anchorOf(a)?.fraction ?? 0) - (anchorOf(b)?.fraction ?? 0))
	);

	// ---- search
	let query = $state('');
	let hits = $state.raw<Hit[]>([]);
	let searched = $state('');
	let progress = $state<number | null>(null);
	let run = 0;
	async function search(e: SubmitEvent) {
		e.preventDefault();
		const q = query.trim();
		if (!engine || q.length < 2) return;
		const mine = ++run;
		hits = [];
		searched = q;
		progress = 0;
		const found: Hit[] = [];
		for await (const r of engine.search(q)) {
			if (mine !== run) return;
			if ('progress' in r) {
				progress = r.progress;
				if (found.length !== hits.length) hits = [...found];
			} else if (found.length < 500) found.push(r);
		}
		hits = found;
		progress = null;
	}
	function clearSearch() {
		run++;
		query = searched = '';
		hits = [];
		progress = null;
		engine?.clearSearch();
	}

	// the chapter being read is in view when the contents open
	$effect(() => {
		if (panel === 'contents' && tab === 'contents')
			void tick().then(() =>
				document.querySelector('[data-now="true"]')?.scrollIntoView({ block: 'center' })
			);
	});

	let sliding = $state<number | null>(null);
	function slid() {
		if (sliding === null) return;
		remember();
		void engine?.goToFraction(sliding);
		sliding = null;
	}
	const status = $derived(
		!place
			? ''
			: place.page
				? m.reader_page_of({ page: place.page, pages: place.pages ?? 0 })
				: place.minutes && place.chapter
					? m.reader_minutes_left({ minutes: place.minutes })
					: ''
	);
</script>

<svelte:head><title>{book.work.title} · Polica</title></svelte:head>
<svelte:window
	onkeydown={onkey}
	onpointerdown={() => (touched = true)}
	onpagehide={() => void keeper.flush()}
/>
<svelte:document onvisibilitychange={onvisibility} />

<main
	class="reader fixed inset-0 flex flex-col overflow-hidden bg-surface pt-[env(safe-area-inset-top)] text-on-surface"
	data-pdf={pdf}
>
	<!-- the bars lie over these two lines, so the book never moves -->
	<div
		class="flex h-9 shrink-0 items-center justify-center px-16 text-body-sm text-on-surface-variant sm:h-14"
		aria-hidden="true"
	>
		<span class="truncate">{place?.chapter ?? book.work.title}</span>
	</div>
	<div class="relative min-h-0 flex-1">
		<div bind:this={host} class="absolute inset-0" data-testid="book"></div>
		{#if failed}
			<div class="absolute inset-0 flex items-center justify-center p-6">
				<div class="max-w-md"><Alert>{failed}</Alert></div>
			</div>
		{:else if !engine}
			<div class="absolute inset-0 flex items-center justify-center bg-surface"><Spinner /></div>
		{/if}
	</div>
	<div
		class="flex h-9 shrink-0 items-center justify-between gap-3 px-5 pb-[env(safe-area-inset-bottom)] text-body-sm text-on-surface-variant tabular-nums"
	>
		<span class="truncate">{status}</span>
		<span>{place ? percent(place.fraction) : ''}</span>
	</div>

	{#if bars}
		<header
			class="absolute inset-x-0 top-0 z-10 border-b border-outline-variant bg-surface pt-[env(safe-area-inset-top)] animate-fade"
		>
			<div class="flex h-14 items-center gap-0.5 px-1.5 sm:px-3">
				<a class="btn-icon" href={workHref} onclick={leave} aria-label={m.reader_close()}>
					<ArrowLeft size={20} />
				</a>
				<h1 class="min-w-0 flex-1 truncate px-1 font-headline text-title-md">{book.work.title}</h1>
				<button
					class="btn-icon"
					aria-label={m.search()}
					title={m.search()}
					onclick={() => (panel = 'search')}
				>
					<Search size={20} />
				</button>
				<button
					class="btn-icon {here ? 'text-primary-deep' : ''}"
					aria-pressed={!!here}
					aria-label={m.reader_bookmark()}
					title="{m.reader_bookmark()} (B)"
					onclick={toggleBookmark}
				>
					{#if here}<BookmarkCheck size={20} />{:else}<Bookmark size={20} />{/if}
				</button>
				<button
					class="btn-icon"
					aria-label={m.reader_contents()}
					title="{m.reader_contents()} (C)"
					onclick={() => (panel = 'contents')}
				>
					<List size={20} />
				</button>
				<button
					class="btn-icon"
					aria-label={m.reader_look()}
					title={m.reader_look()}
					onclick={() => (panel = 'settings')}
				>
					<ALargeSmall size={22} />
				</button>
			</div>
		</header>
	{/if}

	{#if selected || active}
		<!-- what to do with the marked text -->
		<div
			class="absolute inset-x-0 bottom-4 z-20 mx-auto flex w-fit max-w-[calc(100%-1rem)] items-center gap-0.5 rounded-xl border border-outline-variant bg-surface p-1.5 pb-1.5 shadow-pop animate-rise"
			role="toolbar"
			aria-label={m.note_kind_highlight()}
		>
			{#if selected || (active && mayEdit(active))}
				{#each COLORS as c (c.value)}
					{@const on = active ? anchorOf(active)?.color === c.value : false}
					<button
						class="inline-flex size-10 items-center justify-center rounded-md"
						aria-label={c.label()}
						title={c.label()}
						aria-pressed={active ? on : undefined}
						onclick={() =>
							active
								? change(active, { anchor: { ...anchorOf(active)!, color: c.value } })
								: highlight(c.value)}
					>
						<span
							class="size-6 rounded-full {c.class} {on
								? 'ring-2 ring-primary-deep ring-offset-2 ring-offset-surface'
								: ''}"
						></span>
					</button>
				{/each}
				<span class="mx-1 h-6 w-px bg-outline-variant"></span>
				<button
					class="btn-icon"
					aria-label={m.reader_comment()}
					title={m.reader_comment()}
					onclick={startComment}
				>
					<MessageSquareText size={20} />
				</button>
			{/if}
			<button
				class="btn-icon"
				aria-label={m.copy()}
				title={m.copy()}
				onclick={() => copy(selected?.text ?? active?.text ?? '')}
			>
				<Copy size={18} />
			</button>
			{#if active && mayEdit(active)}
				<button
					class="btn-icon"
					aria-label={m.reader_mark_remove()}
					title={m.reader_mark_remove()}
					onclick={() => removeNote(active)}
				>
					<Trash size={18} />
				</button>
			{/if}
			{#if active?.comment}
				<p class="max-w-64 truncate px-2 text-body-md max-sm:hidden">{active.comment}</p>
			{/if}
		</div>
	{:else if finishing && reading}
		<div
			class="absolute inset-x-0 bottom-4 z-20 mx-auto flex w-[min(26rem,calc(100%-1.5rem))] flex-col gap-3 rounded-xl border border-outline-variant bg-surface p-4 shadow-pop animate-rise"
			role="region"
			aria-label={m.reader_finished_title()}
		>
			<div class="flex items-center gap-2">
				<h2 class="flex-1 text-headline-md">{m.reader_finished_title()}</h2>
				<button
					class="btn-icon -my-2 -mr-2"
					aria-label={m.close()}
					onclick={() => (finishing = false)}
				>
					<X size={20} />
				</button>
			</div>
			<div class="flex flex-wrap items-center justify-between gap-3">
				<Rating
					size={26}
					value={reading.rating}
					onchange={(rating) => (reading = { ...reading!, rating })}
				/>
				<button class="btn-primary" onclick={finish}>{m.reader_finished_save()}</button>
			</div>
		</div>
	{:else if bars && engine}
		<footer
			class="absolute inset-x-0 bottom-0 z-10 border-t border-outline-variant bg-surface pb-[env(safe-area-inset-bottom)] animate-fade"
		>
			<div class="flex h-14 items-center gap-2 px-1.5 sm:px-3">
				<button class="btn-icon" aria-label={m.reader_prev()} onclick={() => engine?.left()}>
					<ChevronLeft size={20} />
				</button>
				<input
					type="range"
					class="h-10 min-w-0 flex-1 accent-primary-deep"
					min="0"
					max="1"
					step="0.001"
					value={sliding ?? place?.fraction ?? 0}
					aria-label={m.reader_place()}
					aria-valuetext={percent(sliding ?? place?.fraction ?? 0)}
					oninput={(e) => (sliding = e.currentTarget.valueAsNumber)}
					onchange={slid}
				/>
				<span class="w-12 text-right text-body-md text-on-surface-variant tabular-nums">
					{percent(sliding ?? place?.fraction ?? 0)}
				</span>
				<button class="btn-icon" aria-label={m.reader_next()} onclick={() => engine?.right()}>
					<ChevronRight size={20} />
				</button>
			</div>
		</footer>
	{/if}

	{#if origin && !selected && !active && !finishing}
		<div
			class="absolute left-1/2 z-10 flex -translate-x-1/2 items-center rounded-full border border-outline-variant bg-surface shadow-pop {bars
				? 'bottom-[calc(4.25rem+env(safe-area-inset-bottom))]'
				: 'bottom-[calc(2.5rem+env(safe-area-inset-bottom))]'}"
		>
			<button
				class="flex min-h-10 items-center gap-2 pr-1 pl-4 text-label-lg whitespace-nowrap"
				onclick={back}
			>
				<Undo2 size={16} aria-hidden="true" />{m.reader_back_to({
					percent: percent(origin.fraction)
				})}
			</button>
			<button class="btn-icon rounded-full" aria-label={m.close()} onclick={() => (origin = null)}>
				<X size={16} />
			</button>
		</div>
	{/if}
</main>

<ReaderPanel
	bind:open={() => panel === 'contents', (o) => (panel = o ? 'contents' : null)}
	title={m.reader_contents()}
	tall
>
	{#snippet head()}
		<Segmented
			tabs
			label={m.reader_contents()}
			value={tab}
			options={[
				{ value: 'contents', label: m.reader_tab_contents() },
				{ value: 'bookmarks', label: m.reader_tab_bookmarks() },
				{ value: 'marks', label: m.reader_tab_marks() }
			]}
			onchange={(v) => (tab = v)}
		/>
	{/snippet}
	{#if tab === 'contents'}
		<ol class="px-2 pb-4">
			{#each engine?.contents ?? [] as c, i (c.id)}
				<li>
					<button
						class="flex min-h-11 w-full items-center rounded-md py-1.5 pr-3 text-left text-body-lg hover:bg-surface-container-low {i ===
						contentsNow
							? 'bg-primary-tint font-semibold text-on-primary-tint'
							: ''}"
						style:padding-left="{0.75 + Math.min(c.level, 4)}rem"
						aria-current={i === contentsNow ? 'true' : undefined}
						data-now={i === contentsNow}
						onclick={() => jump(c.target)}
					>
						{c.label}
					</button>
				</li>
			{:else}
				<li class="px-3 py-6 text-body-md text-on-surface-variant">{m.reader_no_contents()}</li>
			{/each}
		</ol>
	{:else if tab === 'bookmarks'}
		<ul class="px-2 pb-4">
			{#each bookmarks as b (b.id)}
				<li class="flex items-center">
					<button
						class="flex min-h-11 min-w-0 flex-1 items-center gap-3 rounded-md px-3 py-1.5 text-left text-body-lg hover:bg-surface-container-low"
						onclick={() => jump(b.locator)}
					>
						<Bookmark size={16} class="shrink-0 text-primary-deep" aria-hidden="true" />
						<span class="min-w-0 flex-1 truncate">{b.label || m.reader_bookmark()}</span>
						<span class="text-body-sm text-on-surface-variant tabular-nums">
							{percent(b.fraction)}
						</span>
					</button>
					<button
						class="btn-icon"
						aria-label="{m.delete()}: {b.label}"
						onclick={() =>
							removeBookmark(b.id).catch((e) => toast(errorMessage(e), { tone: 'error' }))}
					>
						<Trash size={16} />
					</button>
				</li>
			{:else}
				<li class="px-3 py-6 text-body-md text-on-surface-variant">{m.reader_no_bookmarks()}</li>
			{/each}
		</ul>
	{:else}
		<ul class="px-2 pb-4">
			{#each sortedNotes as n (n.id)}
				{@const a = anchorOf(n)}
				<li>
					<button
						class="flex w-full gap-3 rounded-md px-3 py-2.5 text-left hover:bg-surface-container-low"
						onclick={() => a && jump(a.locator)}
					>
						<span
							class="w-1 shrink-0 rounded-full {COLORS.find((c) => c.value === a?.color)?.class}"
						></span>
						<span class="min-w-0 flex-1">
							<span class="line-clamp-4 font-headline text-body-lg">{n.text}</span>
							{#if n.comment}<span class="mt-1 line-clamp-3 block text-body-md">
									{n.comment}
								</span>{/if}
							<span class="mt-0.5 block text-body-sm text-on-surface-variant tabular-nums">
								{n.page ? m.note_page_short({ page: n.page }) : percent(a?.fraction ?? 0)}
							</span>
						</span>
					</button>
				</li>
			{:else}
				<li class="px-3 py-6 text-body-md text-on-surface-variant">{m.reader_no_marks()}</li>
			{/each}
		</ul>
	{/if}
</ReaderPanel>

<ReaderPanel
	bind:open={() => panel === 'search', (o) => (panel = o ? 'search' : null)}
	title={m.reader_search()}
	tall
>
	{#snippet head()}
		<form class="flex gap-2" onsubmit={search} role="search">
			<input
				class="input"
				type="search"
				enterkeyhint="search"
				minlength="2"
				maxlength="100"
				aria-label={m.reader_search()}
				placeholder={m.reader_search_placeholder()}
				bind:value={query}
			/>
			<button class="btn-primary shrink-0" disabled={query.trim().length < 2}>{m.search()}</button>
		</form>
		<p
			class="mt-2 flex min-h-5 justify-between text-body-sm text-on-surface-variant"
			aria-live="polite"
		>
			{#if searched}
				<span>
					{progress !== null
						? m.reader_searching({ percent: percent(progress) })
						: m.reader_found({ count: hits.length })}
				</span>
				<button class="text-primary-deep hover:underline" onclick={clearSearch}>
					{m.reader_search_clear()}
				</button>
			{/if}
		</p>
	{/snippet}
	<ul class="px-2 pb-4">
		{#each hits as h, i (i)}
			<li>
				<button
					class="w-full rounded-md px-3 py-2 text-left hover:bg-surface-container-low"
					onclick={() => jump(h.target)}
				>
					{#if h.where && h.where !== hits[i - 1]?.where}
						<span class="block text-label-md text-on-surface-variant">{h.where}</span>
					{/if}
					<span class="text-body-md">
						{h.pre}<mark class="rounded-sm bg-accent px-0.5 text-on-accent">{h.match}</mark>{h.post}
					</span>
				</button>
			</li>
		{/each}
	</ul>
</ReaderPanel>

<ReaderPanel
	bind:open={() => panel === 'settings', (o) => (panel = o ? 'settings' : null)}
	title={m.reader_look()}
>
	<ReaderSettings
		fixed={engine?.fixed ?? pdf}
		{pdf}
		onzoom={engine?.zoom ? (s) => engine?.zoom?.(s) : undefined}
	/>
</ReaderPanel>

<Modal bind:open={commenting} title={m.reader_comment()}>
	<form id="comment-form" class="flex flex-col gap-4" onsubmit={saveComment}>
		<blockquote class="line-clamp-4 border-l-2 border-accent pl-3 font-headline text-body-lg">
			{active?.text}
		</blockquote>
		<textarea
			class="input min-h-28"
			maxlength="20000"
			aria-label={m.reader_comment()}
			placeholder={m.reader_comment_placeholder()}
			bind:value={comment}></textarea>
		{#if canEdit()}
			<label class="flex items-start gap-2 text-body-lg">
				<input type="checkbox" class="mt-1 size-4 accent-primary-deep" bind:checked={shared} />
				<span>{m.reader_comment_share()}</span>
			</label>
		{/if}
	</form>
	{#snippet footer()}
		<button class="btn-ghost" onclick={() => (commenting = false)}>{m.cancel()}</button>
		<button class="btn-primary" form="comment-form">{m.save()}</button>
	{/snippet}
</Modal>
