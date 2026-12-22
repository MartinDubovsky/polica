<script lang="ts">
	import Download from '@lucide/svelte/icons/download';
	import Printer from '@lucide/svelte/icons/printer';
	import Modal from '#lib/components/Modal.svelte';
	import { m } from '#lib/paraglide/messages.js';
	import { getLocale } from '#lib/paraglide/runtime.js';

	/**
	 * Export the works the library shows (same filter and order): a CSV table with
	 * chosen columns, or a page to print or save as PDF.
	 */
	let {
		open = $bindable(false),
		libraryId,
		filter,
		filterQuery,
		sort,
		desc,
		listId
	}: {
		open?: boolean;
		libraryId: string;
		filter: string | undefined; // the filter tree as JSON (for the API)
		filterQuery: string; // the same filter as the library's URL parameters, "" or "?…"
		sort: string;
		desc: boolean;
		listId: string | null;
	} = $props();

	const COLUMNS = [
		['title', m.export_col_title],
		['subtitle', m.export_col_subtitle],
		['authors', m.export_col_authors],
		['series', m.export_col_series],
		['series_position', m.export_col_series_position],
		['year', m.export_col_year],
		['audience', m.export_col_audience],
		['genres', m.export_col_genres],
		['subjects', m.export_col_subjects],
		['formats', m.export_col_formats],
		['isbn', m.export_col_isbn],
		['publisher', m.export_col_publisher],
		['language', m.export_col_language],
		['pages', m.export_col_pages],
		['copies', m.export_col_copies],
		['location', m.export_col_location],
		['added', m.export_col_added],
		['read_by', m.export_col_read_by],
		['last_read', m.export_col_last_read],
		['rating', m.export_col_rating],
		['community_rating', m.col_community_rating],
		['id', m.export_col_id]
	] as const;
	type Column = (typeof COLUMNS)[number][0];
	const DEFAULT: Column[] = [
		'title',
		'authors',
		'series',
		'series_position',
		'year',
		'formats',
		'isbn',
		'publisher',
		'copies',
		'location',
		'read_by'
	];

	let kind = $state<'csv' | 'print'>('csv');
	let columns = $state<Column[]>([...DEFAULT]);
	// spreadsheets in English expect commas; in Slovak, German and Spanish semicolons
	let delimiter = $state<'comma' | 'semicolon'>(getLocale() === 'en' ? 'comma' : 'semicolon');
	let layout = $state<'list' | 'catalog'>('list');

	/** API parameters: the filter tree and the library's order. */
	function apiParams(extra: [string, string][]): string {
		const q = new URLSearchParams();
		if (filter) q.set('filter', filter);
		if (sort !== 'title') q.set('sort', sort);
		if (desc) q.set('desc', 'true');
		if (sort === 'list' && listId) q.set('list', listId);
		for (const [k, v] of extra) q.append(k, v);
		return q.toString();
	}

	/** The print page reads the filter like the library page does. */
	function pageParams(extra: [string, string][]): string {
		const q = new URLSearchParams(filterQuery.replace(/^\?/, ''));
		if (sort !== 'title') q.set('sort', sort);
		if (desc) q.set('desc', '1');
		for (const [k, v] of extra) q.append(k, v);
		return q.toString();
	}

	const csvHref = $derived(
		`/api/v1/libraries/${libraryId}/export/works.csv?${apiParams([
			...COLUMNS.filter(([c]) => columns.includes(c)).map(([c]): [string, string] => [
				'columns',
				c
			]),
			['lang', getLocale()],
			['delimiter', delimiter]
		])}`
	);
	const printHref = $derived(`/print/${libraryId}?${pageParams([['layout', layout]])}`);

	function toggle(c: Column) {
		columns = columns.includes(c) ? columns.filter((x) => x !== c) : [...columns, c];
	}
</script>

<Modal bind:open title={m.export_title()} description={m.export_intro()}>
	<div class="space-y-5">
		<fieldset>
			<legend class="label mb-2">{m.export_kind()}</legend>
			<div class="flex flex-wrap gap-2">
				<label
					class="chip cursor-pointer has-checked:border-primary has-checked:bg-primary-tint has-checked:text-on-primary-tint has-focus-visible:outline-2 has-focus-visible:outline-offset-2 has-focus-visible:outline-primary-deep"
				>
					<input type="radio" class="sr-only" bind:group={kind} value="csv" />
					<Download size={16} aria-hidden="true" />{m.export_csv()}
				</label>
				<label
					class="chip cursor-pointer has-checked:border-primary has-checked:bg-primary-tint has-checked:text-on-primary-tint has-focus-visible:outline-2 has-focus-visible:outline-offset-2 has-focus-visible:outline-primary-deep"
				>
					<input type="radio" class="sr-only" bind:group={kind} value="print" />
					<Printer size={16} aria-hidden="true" />{m.export_print()}
				</label>
			</div>
		</fieldset>

		{#if kind === 'csv'}
			<fieldset>
				<legend class="label mb-2">{m.export_columns()}</legend>
				<div class="grid grid-cols-2 gap-x-4 gap-y-1.5 sm:grid-cols-3">
					{#each COLUMNS as [c, label] (c)}
						<label class="flex items-center gap-2 text-body-md">
							<input
								type="checkbox"
								class="size-4 accent-primary-deep"
								checked={columns.includes(c)}
								onchange={() => toggle(c)}
							/>
							{label()}
						</label>
					{/each}
				</div>
			</fieldset>
			<label class="block">
				<span class="label">{m.export_delimiter()}</span>
				<select class="input mt-1" bind:value={delimiter}>
					<option value="semicolon">{m.export_delimiter_semicolon()}</option>
					<option value="comma">{m.export_delimiter_comma()}</option>
				</select>
			</label>
		{:else}
			<fieldset>
				<legend class="label mb-2">{m.export_layout()}</legend>
				<div class="space-y-2">
					<label class="flex items-start gap-2 text-body-md">
						<input type="radio" class="mt-1 accent-primary-deep" bind:group={layout} value="list" />
						<span>
							<span class="block text-on-surface">{m.export_layout_list()}</span>
							<span class="block text-body-sm text-on-surface-variant">
								{m.export_layout_list_hint()}
							</span>
						</span>
					</label>
					<label class="flex items-start gap-2 text-body-md">
						<input
							type="radio"
							class="mt-1 accent-primary-deep"
							bind:group={layout}
							value="catalog"
						/>
						<span>
							<span class="block text-on-surface">{m.export_layout_catalog()}</span>
							<span class="block text-body-sm text-on-surface-variant">
								{m.export_layout_catalog_hint()}
							</span>
						</span>
					</label>
				</div>
			</fieldset>
		{/if}
	</div>

	{#snippet footer()}
		<button class="btn-ghost" onclick={() => (open = false)}>{m.cancel()}</button>
		{#if kind === 'csv'}
			<a
				class="btn-primary {columns.length ? '' : 'pointer-events-none opacity-50'}"
				href={csvHref}
				download
				aria-disabled={!columns.length}
				onclick={() => (open = false)}
			>
				<Download size={18} aria-hidden="true" />{m.export_download()}
			</a>
		{:else}
			<a
				class="btn-primary"
				href={printHref}
				target="_blank"
				rel="noopener"
				onclick={() => (open = false)}
			>
				<Printer size={18} aria-hidden="true" />{m.export_open_print()}
			</a>
		{/if}
	{/snippet}
</Modal>
