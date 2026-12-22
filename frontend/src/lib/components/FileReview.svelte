<script lang="ts">
	import Search from '@lucide/svelte/icons/search';
	import { untrack } from 'svelte';
	import { api, client, type Schemas } from '#lib/api/client.ts';
	import { duration, filesLabel, isAudio, reasonLabel, type FileImport } from '#lib/files.ts';
	import { errorMessage } from '#lib/i18n.ts';
	import { m } from '#lib/paraglide/messages.js';
	import Alert from './Alert.svelte';
	import Cover from './Cover.svelte';
	import Modal from './Modal.svelte';

	/** The decision about a waiting file: which book it is, or a new one. */
	let {
		open = $bindable(false),
		libraryId,
		row,
		ondone,
		ondiscard
	}: {
		open?: boolean;
		libraryId: string;
		row: FileImport;
		ondone: (row: FileImport) => void;
		ondiscard: (row: FileImport) => void;
	} = $props();

	type Card = Schemas['WorkCard'];
	// the parent re-creates the dialog for another file
	const first = untrack(() => row);
	const audio = first.files.some(isAudio);
	const f = first.found;
	const text = (l: string[] | undefined) => (l ?? []).join(', ');

	const NEW = 'new';
	// an existing book is chosen when that is the likely answer
	const likely =
		first.candidates[0] &&
		['same_file', 'same_format_exists', 'uncertain_match', 'auto_off'].includes(first.reason ?? '')
			? first.candidates[0].id
			: null;
	let choice = $state<string>(likely ?? NEW);
	let title = $state(f.title ?? '');
	let authors = $state(text(f.authors));
	let narrators = $state(text(f.narrators));
	let publisher = $state(f.publisher ?? '');
	let year = $state<number | null>(f.year ?? null);
	let language = $state(f.language ?? '');
	let isbn = $state(f.isbn ?? '');
	let series = $state(f.series ?? '');
	let position = $state<number | null>(f.series_position ?? null);

	let others = $state<Card[]>([]);
	let q = $state('');
	let searching = $state(false);
	let error = $state('');
	let busy = $state(false);

	const books = $derived([
		...first.candidates,
		...others.filter((o) => !first.candidates.some((c) => c.id === o.id))
	]);

	async function find(e: SubmitEvent) {
		e.preventDefault();
		if (!q.trim()) return;
		searching = true;
		error = '';
		try {
			const r = await api(
				client.GET('/api/v1/libraries/{library_id}/search', {
					params: { path: { library_id: libraryId }, query: { q: q.trim() } }
				})
			);
			others = r.works;
			if (r.works[0]) choice = r.works[0].id;
			else error = m.no_results();
		} catch (err) {
			error = errorMessage(err);
		} finally {
			searching = false;
		}
	}

	const names = (s: string) =>
		s
			.split(/[,;\n]/)
			.map((x) => x.trim())
			.filter(Boolean);

	async function submit(e: SubmitEvent) {
		e.preventDefault();
		busy = true;
		error = '';
		const edition = {
			publisher: publisher.trim() || null,
			year,
			language: language.trim() || null,
			isbn: isbn.trim() || null,
			...(audio ? { narrators: names(narrators) } : {})
		};
		try {
			const done = await api(
				client.POST('/api/v1/libraries/{library_id}/file-imports/{import_id}/accept', {
					params: { path: { library_id: libraryId, import_id: row.id } },
					body:
						choice === NEW
							? {
									title: title.trim(),
									authors: names(authors),
									series: series.trim() || null,
									series_position: series.trim() ? position : null,
									...edition
								}
							: { work_id: choice }
				})
			);
			open = false;
			ondone(done);
		} catch (err) {
			error = errorMessage(err);
		} finally {
			busy = false;
		}
	}
</script>

{#snippet option(value: string, label: string, detail: string, card: Card | null)}
	<label
		class="flex min-h-14 cursor-pointer items-center gap-3 rounded-md border border-outline-variant px-3 py-2 transition-colors duration-120 has-checked:border-primary-deep has-checked:bg-primary-tint/50"
	>
		<input type="radio" name="book" {value} bind:group={choice} class="accent-primary-deep" />
		{#if card}
			<div class="w-8 shrink-0">
				<Cover {libraryId} coverId={card.cover_id} title={card.title} size="200" />
			</div>
		{/if}
		<span class="min-w-0">
			<span class="line-clamp-2 text-body-lg text-on-surface">{label}</span>
			{#if detail}<span class="block truncate text-body-sm text-on-surface-variant">
					{detail}
				</span>{/if}
		</span>
	</label>
{/snippet}

<Modal bind:open title={m.files_which_book()} wide>
	<div class="mb-4 flex gap-4">
		{#if f.cover}
			<img
				src="/api/v1/libraries/{libraryId}/file-imports/{row.id}/cover"
				alt=""
				class="h-24 w-16 shrink-0 rounded-cover object-cover shadow-cover"
			/>
		{/if}
		<div class="min-w-0">
			<p class="text-body-lg break-words text-on-surface">{row.label}</p>
			<p class="text-body-sm text-on-surface-variant tabular-nums">
				{[filesLabel(row.files), duration(f.duration)].filter(Boolean).join(' · ')}
			</p>
			<p class="mt-1 text-body-md text-on-surface">{reasonLabel(row.reason)}</p>
		</div>
	</div>
	{#if error}<div class="mb-3"><Alert>{error}</Alert></div>{/if}

	<fieldset class="flex flex-col gap-2">
		<legend class="sr-only">{m.files_which_book()}</legend>
		{#each books as b (b.id)}
			{@render option(b.id, b.title, [b.authors.join(', '), b.year].filter(Boolean).join(' · '), b)}
		{/each}
		{@render option(NEW, m.files_new_book(), '', null)}
	</fieldset>

	{#if choice === NEW}
		<form id="file-review" class="mt-4 flex flex-col gap-3 animate-fade" onsubmit={submit}>
			<div>
				<label class="label" for="fr-title">{m.field_title()}</label>
				<input id="fr-title" class="input" required maxlength="500" bind:value={title} />
			</div>
			<div>
				<label class="label" for="fr-authors">{m.field_authors()}</label>
				<input id="fr-authors" class="input" bind:value={authors} />
				<p class="mt-1 text-body-sm text-on-surface-variant">{m.field_authors_hint()}</p>
			</div>
			{#if audio}
				<div>
					<label class="label" for="fr-narrators">{m.field_narrators()}</label>
					<input id="fr-narrators" class="input" bind:value={narrators} />
				</div>
			{/if}
			<div class="grid grid-cols-[1fr_6rem] gap-3">
				<div>
					<label class="label" for="fr-series">{m.field_series()}</label>
					<input id="fr-series" class="input" maxlength="300" bind:value={series} />
				</div>
				<div>
					<label class="label" for="fr-position">{m.field_series_position()}</label>
					<input
						id="fr-position"
						class="input"
						type="number"
						step="any"
						min="0"
						bind:value={position}
					/>
				</div>
			</div>
			<div class="grid grid-cols-2 gap-3 sm:grid-cols-4">
				<div class="col-span-2">
					<label class="label" for="fr-publisher">{m.field_publisher()}</label>
					<input id="fr-publisher" class="input" maxlength="300" bind:value={publisher} />
				</div>
				<div>
					<label class="label" for="fr-year">{m.field_published_year()}</label>
					<input id="fr-year" class="input" type="number" bind:value={year} />
				</div>
				<div>
					<label class="label" for="fr-language">{m.field_language()}</label>
					<input id="fr-language" class="input" maxlength="10" bind:value={language} />
				</div>
			</div>
			<div class="sm:w-1/2">
				<label class="label" for="fr-isbn">ISBN</label>
				<input id="fr-isbn" class="input" bind:value={isbn} />
			</div>
		</form>
	{:else}
		<form id="file-review" onsubmit={submit}></form>
	{/if}

	<form class="mt-4 border-t border-outline-variant pt-4" role="search" onsubmit={find}>
		<label class="label" for="fr-q">{m.files_other_book()}</label>
		<div class="flex gap-2">
			<input id="fr-q" class="input" placeholder={m.files_find_book()} bind:value={q} />
			<button class="btn-soft" disabled={searching || !q.trim()} aria-label={m.search()}>
				<Search size={18} aria-hidden="true" />
			</button>
		</div>
	</form>

	{#snippet footer()}
		<button
			class="btn-ghost mr-auto text-error"
			onclick={() => {
				open = false;
				ondiscard(row);
			}}
		>
			{m.files_discard()}
		</button>
		<button class="btn-primary" form="file-review" disabled={busy}>
			{choice === NEW ? m.files_add_as_new() : m.files_add_to_book()}
		</button>
	{/snippet}
</Modal>
