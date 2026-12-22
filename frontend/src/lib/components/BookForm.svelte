<script lang="ts">
	import { onMount, untrack } from 'svelte';
	import { api, client, mediaUrl, type Schemas } from '#lib/api/client.ts';
	import {
		AUDIENCES,
		audienceLabel,
		errorMessage,
		FORMATS,
		formatLabel,
		type Genre,
		genreLabel,
		genreOptions,
		OWNERSHIP,
		ownershipLabel
	} from '#lib/i18n.ts';
	import { m } from '#lib/paraglide/messages.js';
	import PenLine from '@lucide/svelte/icons/pen-line';
	import Alert from './Alert.svelte';
	import Cover from './Cover.svelte';
	import CoverInput from './CoverInput.svelte';
	import ShelfSelect from './ShelfSelect.svelte';
	import ValuePicker from './ValuePicker.svelte';

	type Meta = Schemas['BookMetadata'];
	type Work = Schemas['WorkOut'];

	let {
		libraryId,
		meta,
		photo = null,
		quick = false,
		shelfId = $bindable(null),
		oncancel,
		onadded
	}: {
		libraryId: string;
		meta: Meta | null;
		/** a cover photo already taken (adding a book by its cover) */
		photo?: string | null;
		/** scanning one book after another: only the cover, the basics and two buttons */
		quick?: boolean;
		/** the chosen shelf; kept by the parent, so the next scanned book goes there too */
		shelfId?: string | null;
		oncancel?: () => void;
		onadded: (added: Schemas['AddedBook'], title: string) => void;
	} = $props();

	const list = (s: string) =>
		s
			.split(/[,;\n]/)
			.map((x) => x.trim())
			.filter(Boolean);

	// form state, initialised once from the metadata (the parent re-creates the form for new data)
	const initial = untrack(() => meta);
	let title = $state(initial?.title ?? '');
	let subtitle = $state(initial?.subtitle ?? '');
	let authors = $state((initial?.authors ?? []).join(', '));
	let seriesName = $state('');
	let seriesPosition = $state('');
	let audience = $state('');
	let genres = $state<string[]>(initial?.genres ?? []);
	let subjects = $state((initial?.subjects ?? []).slice(0, 8).join(', '));
	let description = $state(initial?.description ?? '');
	let format = $state<(typeof FORMATS)[number]>('print_book');
	let isbn = $state(initial?.isbn13 ?? '');
	let publisher = $state(initial?.publisher ?? '');
	let year = $state(initial?.published_year ? String(initial.published_year) : '');
	let language = $state(initial?.language ?? '');
	let pages = $state(initial?.page_count ? String(initial.page_count) : '');
	// our own cover (photo, image) wins over one from a book database
	let coverId = $state<string | null>(untrack(() => photo));
	let coverUrl = $state<string | null>(initial?.cover_urls?.[0] ?? null);
	let haveIt = $state(true);
	let ownership = $state<(typeof OWNERSHIP)[number]>('owned');
	let note = $state('');

	// a book the catalogues do not know has to be filled in
	let summary = $state(untrack(() => quick) && !!initial?.title);
	let submitButton = $state<HTMLButtonElement>();
	onMount(() => {
		if (quick) (summary ? submitButton : document.getElementById('title'))?.focus();
	});
	/** This cover cannot be downloaded: try the next one. */
	function coverFailed() {
		const urls = initial?.cover_urls ?? [];
		coverUrl = urls[urls.indexOf(coverUrl ?? '') + 1] ?? null;
	}

	let error = $state('');
	let busy = $state(false);
	let duplicates = $state<Work[] | null>(null);

	// number inputs bind numbers (or null when empty), text inputs bind strings
	const num = (v: string | number | null | undefined) =>
		v === null || v === undefined || String(v).trim() === '' ? undefined : Number(v);
	const opt = (s: string) => s.trim() || undefined;

	async function checkDuplicates(): Promise<boolean> {
		if (duplicates !== null) return false; // already shown once: "add anyway"
		const found = await api(
			client.GET('/api/v1/libraries/{library_id}/duplicates', {
				params: {
					path: { library_id: libraryId },
					query: { title, author: list(authors), isbn: opt(isbn) }
				}
			})
		);
		duplicates = found;
		return found.length > 0;
	}

	async function submit(e: SubmitEvent) {
		e.preventDefault();
		error = '';
		busy = true;
		try {
			if (await checkDuplicates()) return;
			const digital = format === 'ebook' || format === 'audiobook';
			const added = await api(
				client.POST('/api/v1/libraries/{library_id}/books', {
					params: { path: { library_id: libraryId } },
					body: {
						work: {
							title,
							subtitle: opt(subtitle),
							authors: list(authors),
							series_name: opt(seriesName),
							series_position: num(seriesPosition),
							audience: (opt(audience) as Schemas['NewWork']['audience']) ?? null,
							genres: genres as Genre[],
							subjects: list(subjects),
							description: opt(description),
							external_links: meta?.links ?? []
						},
						edition: {
							format,
							isbn: opt(isbn),
							publisher: opt(publisher),
							published_year: num(year),
							language: opt(language),
							page_count: num(pages),
							description: opt(description),
							metadata_source: meta?.source,
							community_rating: meta?.community_rating ?? null,
							community_rating_count: meta?.community_rating_count ?? null,
							community_rating_source: meta?.community_rating != null ? 'obalky_knih' : null,
							toc_text: meta?.toc_text ?? null,
							toc_url: meta?.toc_url ?? null
						},
						cover_id: coverId,
						cover_url: coverId ? null : coverUrl,
						item: haveIt
							? {
									kind: digital ? 'digital' : 'physical',
									ownership,
									shelf_id: digital ? null : shelfId,
									note: opt(note)
								}
							: null
					}
				})
			);
			onadded(added, title);
		} catch (err) {
			error = errorMessage(err);
		} finally {
			busy = false;
		}
	}

	const coverPreview = (url: string) =>
		`/api/v1/libraries/${libraryId}/metadata/cover?url=${encodeURIComponent(url)}`;
</script>

<form class="flex flex-col gap-6" onsubmit={submit}>
	{#if error}<Alert>{error}</Alert>{/if}

	{#if summary}
		<div class="flex gap-4">
			<div class="w-28 shrink-0 sm:w-36">
				{#if coverUrl}
					<div class="aspect-[2/3] overflow-hidden rounded-cover bg-primary-tint shadow-cover">
						<img
							src={coverPreview(coverUrl)}
							alt={m.field_cover()}
							class="size-full object-cover"
							onerror={coverFailed}
						/>
					</div>
				{:else}
					<Cover {libraryId} coverId={null} {title} />
				{/if}
			</div>
			<div class="min-w-0 flex-1">
				<h2 class="line-clamp-4 font-headline text-headline-md break-words">{title}</h2>
				{#if subtitle}<p class="line-clamp-2 text-body-md">{subtitle}</p>{/if}
				{#if authors}<p class="mt-1 text-body-lg">{authors}</p>{/if}
				<p class="mt-1 text-body-sm text-on-surface-variant">
					{[publisher, year].filter(Boolean).join(' · ')}
				</p>
				{#if genres.length}
					<p class="mt-1 text-body-sm text-on-surface-variant">
						{genres.map((g) => genreLabel(g)).join(', ')}
					</p>
				{/if}
				<button type="button" class="btn-ghost mt-1 -ml-3" onclick={() => (summary = false)}>
					<PenLine size={16} aria-hidden="true" />{m.scan_edit()}
				</button>
			</div>
		</div>
		<div>
			<label class="label" for="shelf">{m.field_shelf()}</label>
			<ShelfSelect {libraryId} bind:value={shelfId} />
		</div>
	{:else}
		{@render fields()}
	{/if}

	{#if duplicates && duplicates.length > 0}
		<Alert tone="warning">
			<p class="mb-2 text-label-lg">{m.duplicates_found()}</p>
			<ul class="list-disc pl-5">
				{#each duplicates as d (d.id)}
					<li><a class="underline" href="/l/{libraryId}/works/{d.id}">{d.title}</a></li>
				{/each}
			</ul>
		</Alert>
	{/if}

	<div class="flex flex-wrap justify-end gap-2">
		{#if oncancel}
			<button class="btn-outline" type="button" onclick={oncancel}>{m.cancel()}</button>
		{/if}
		<button
			bind:this={submitButton}
			class="btn-primary {quick ? 'flex-1 sm:flex-none' : ''}"
			type="submit"
			disabled={busy}
		>
			{duplicates && duplicates.length > 0
				? m.add_anyway()
				: quick
					? m.scan_add_next()
					: m.add_to_library()}
		</button>
	</div>
</form>

{#snippet fields()}
	<div class="grid gap-6 md:grid-cols-[180px_1fr]">
		<!-- cover choice -->
		<div>
			<span class="label">{m.field_cover()}</span>
			<CoverInput {libraryId} bind:coverId fallback={coverUrl ? coverPreview(coverUrl) : null} />
			{#if (meta?.cover_urls?.length ?? 0) > 0 || coverId}
				<div class="mt-2 flex flex-wrap gap-2" role="radiogroup" aria-label={m.field_cover()}>
					{#if coverId}
						<button
							type="button"
							role="radio"
							aria-checked="true"
							aria-label={m.cover_yours()}
							title={m.cover_yours()}
							class="w-10 overflow-hidden rounded-sm border-2 border-primary-deep"
						>
							<img
								src={mediaUrl(libraryId, coverId, '200')}
								alt=""
								class="aspect-[2/3] w-full object-cover"
							/>
						</button>
					{/if}
					{#each meta?.cover_urls ?? [] as url, i (url)}
						<button
							type="button"
							role="radio"
							aria-checked={!coverId && coverUrl === url}
							aria-label={m.cover_option({ n: i + 1 })}
							class="w-10 overflow-hidden rounded-sm border-2 {!coverId && coverUrl === url
								? 'border-primary-deep'
								: 'border-transparent'}"
							onclick={() => ((coverUrl = url), (coverId = null))}
						>
							<img src={coverPreview(url)} alt="" class="aspect-[2/3] w-full object-cover" />
						</button>
					{/each}
					<button
						type="button"
						role="radio"
						aria-checked={!coverId && coverUrl === null}
						class="chip min-h-0 px-2 py-1 text-label-sm whitespace-nowrap"
						onclick={() => ((coverUrl = null), (coverId = null))}
					>
						{m.cover_none()}
					</button>
				</div>
			{/if}
		</div>

		<div class="grid gap-4 sm:grid-cols-2">
			<div class="sm:col-span-2">
				<label class="label" for="title">{m.field_title()}</label>
				<input id="title" class="input" required maxlength="500" bind:value={title} />
			</div>
			<div class="sm:col-span-2">
				<label class="label" for="subtitle">{m.field_subtitle()}</label>
				<input id="subtitle" class="input" maxlength="500" bind:value={subtitle} />
			</div>
			<div class="sm:col-span-2">
				<label class="label" for="authors">{m.field_authors()}</label>
				<input id="authors" class="input" bind:value={authors} />
				<p class="mt-1 text-body-sm text-on-surface-variant">{m.field_authors_hint()}</p>
			</div>
			<div>
				<label class="label" for="series">{m.field_series()}</label>
				<input id="series" class="input" maxlength="300" bind:value={seriesName} />
			</div>
			<div>
				<label class="label" for="series-pos">{m.field_series_position()}</label>
				<input
					id="series-pos"
					class="input"
					type="number"
					min="0"
					step="any"
					bind:value={seriesPosition}
				/>
			</div>
		</div>
	</div>

	<fieldset class="grid gap-4 rounded-lg border border-outline-variant p-4 sm:grid-cols-3">
		<legend class="px-1 text-label-lg text-on-surface">{m.section_edition()}</legend>
		<div>
			<label class="label" for="format">{m.field_format()}</label>
			<select id="format" class="input" bind:value={format}>
				{#each FORMATS as f (f)}<option value={f}>{formatLabel(f)}</option>{/each}
			</select>
		</div>
		<div>
			<label class="label" for="isbn">ISBN</label>
			<input id="isbn" class="input" inputmode="numeric" maxlength="20" bind:value={isbn} />
		</div>
		<div>
			<label class="label" for="publisher">{m.field_publisher()}</label>
			<input id="publisher" class="input" maxlength="300" bind:value={publisher} />
		</div>
		<div>
			<label class="label" for="year">{m.field_published_year()}</label>
			<input id="year" class="input" type="number" min="-3000" max="2100" bind:value={year} />
		</div>
		<div>
			<label class="label" for="language">{m.field_language()}</label>
			<input id="language" class="input" maxlength="10" placeholder="sk" bind:value={language} />
		</div>
		<div>
			<label class="label" for="pages">{m.field_pages()}</label>
			<input id="pages" class="input" type="number" min="1" bind:value={pages} />
		</div>
	</fieldset>

	<details class="rounded-lg border border-outline-variant p-4">
		<summary class="cursor-pointer text-label-lg text-on-surface">{m.section_more()}</summary>
		<div class="mt-4 grid gap-4 sm:grid-cols-2">
			<div>
				<label class="label" for="audience">{m.field_audience()}</label>
				<select id="audience" class="input" bind:value={audience}>
					<option value="">—</option>
					{#each AUDIENCES as a (a)}<option value={a}>{audienceLabel(a)}</option>{/each}
				</select>
			</div>
			<div>
				<label class="label" for="genres">{m.field_genres()}</label>
				<ValuePicker
					id="genres"
					{libraryId}
					options={genreOptions()}
					label={m.field_genres()}
					bind:values={genres}
				/>
			</div>
			<div>
				<label class="label" for="subjects">{m.field_subjects()}</label>
				<input id="subjects" class="input" bind:value={subjects} />
			</div>
			<div class="sm:col-span-2">
				<label class="label" for="description">{m.field_description()}</label>
				<textarea id="description" class="input min-h-28" maxlength="20000" bind:value={description}
				></textarea>
			</div>
		</div>
	</details>

	<fieldset class="flex flex-col gap-4 rounded-lg border border-outline-variant p-4">
		<legend class="px-1 text-label-lg text-on-surface">{m.section_copy()}</legend>
		<label class="flex items-center gap-2 text-body-md">
			<input type="checkbox" class="size-4 accent-primary-deep" bind:checked={haveIt} />
			{m.have_copy()}
		</label>
		{#if haveIt}
			<div class="grid gap-4 sm:grid-cols-2">
				<div>
					<label class="label" for="ownership">{m.field_ownership()}</label>
					<select id="ownership" class="input" bind:value={ownership}>
						{#each OWNERSHIP as o (o)}<option value={o}>{ownershipLabel(o)}</option>{/each}
					</select>
				</div>
				{#if format !== 'ebook' && format !== 'audiobook'}
					<div>
						<label class="label" for="shelf">{m.field_shelf()}</label>
						<ShelfSelect {libraryId} bind:value={shelfId} />
					</div>
				{/if}
				<div class="sm:col-span-2">
					<label class="label" for="note">{m.field_note()}</label>
					<input id="note" class="input" bind:value={note} />
				</div>
			</div>
		{/if}
	</fieldset>
{/snippet}
