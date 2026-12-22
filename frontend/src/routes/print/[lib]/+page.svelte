<script lang="ts">
	import ArrowLeft from '@lucide/svelte/icons/arrow-left';
	import Printer from '@lucide/svelte/icons/printer';
	import { page } from '$app/state';
	import { api, client, type Schemas } from '#lib/api/client.ts';
	import Alert from '#lib/components/Alert.svelte';
	import Cover from '#lib/components/Cover.svelte';
	import Logo from '#lib/components/Logo.svelte';
	import Spinner from '#lib/components/Spinner.svelte';
	import { formatDay, today } from '#lib/dates.ts';
	import { clean, compose, countConditions, readAdvanced, readQuick } from '#lib/filters.ts';
	import { books, errorMessage, formatLabel } from '#lib/i18n.ts';
	import { m } from '#lib/paraglide/messages.js';

	/** The works the library shows, laid out for paper: print it or save it as PDF. */
	const libraryId = $derived(page.params.lib ?? '');
	const params = $derived(page.url.searchParams);
	const layout = $derived(params.get('layout') === 'catalog' ? 'catalog' : 'list');
	const tree = $derived(compose(readQuick(params), readAdvanced(params)));
	const filterCount = $derived(countConditions(clean(tree)));

	let library = $state<Schemas['LibraryOut'] | null>(null);
	let rows = $state<Schemas['PrintRow'][] | null>(null);
	let truncated = $state(false);
	let error = $state('');

	$effect(() => {
		const path = { library_id: libraryId };
		const sort = (params.get('sort') ?? 'title') as 'title' | 'added' | 'year' | 'author' | 'list';
		const query = {
			filter: tree.items.length ? JSON.stringify(tree) : undefined,
			sort,
			desc: params.get('desc') === '1' || undefined,
			list: sort === 'list' ? params.getAll('list').slice(0, 1) : []
		};
		Promise.all([
			api(client.GET('/api/v1/libraries/{library_id}', { params: { path } })),
			api(client.GET('/api/v1/libraries/{library_id}/export/works', { params: { path, query } }))
		])
			.then(([lib, page]) => {
				library = lib;
				rows = page.items;
				truncated = page.truncated;
			})
			.catch((e) => (error = errorMessage(e)));
	});

	// paper is white: show (and print) the light theme while this page is open
	$effect(() => {
		const root = document.documentElement;
		const theme = root.dataset.theme;
		root.dataset.theme = 'light';
		return () => {
			if (theme) root.dataset.theme = theme;
		};
	});

	const join = (xs: (string | null | undefined)[]) => xs.filter(Boolean).join(', ');
</script>

<svelte:head>
	<title>{library ? `${library.name} · ` : ''}{m.export_print()} · Polica</title>
</svelte:head>

<main class="print-page mx-auto max-w-4xl px-6 py-6 text-on-surface">
	<div class="no-print mb-6 flex flex-wrap items-center gap-2">
		<a class="btn-ghost" href="/l/{libraryId}{page.url.search.replace(/[?&]layout=[^&]*/, '')}">
			<ArrowLeft size={18} aria-hidden="true" />{m.back_to_library()}
		</a>
		<button class="btn-primary ml-auto" onclick={() => window.print()} disabled={!rows}>
			<Printer size={18} aria-hidden="true" />{m.export_print_now()}
		</button>
	</div>
	<p class="no-print mb-6 max-w-prose text-body-sm text-on-surface-variant">
		{m.export_print_hint()}
	</p>

	{#if error}
		<Alert>{error}</Alert>
	{:else if !rows || !library}
		<Spinner />
	{:else}
		<header class="mb-6 flex items-end justify-between gap-4 border-b border-outline-variant pb-3">
			<div>
				<h1 class="font-headline text-display-sm">{library.name}</h1>
				<p class="text-body-md text-on-surface-variant">
					{books(rows.length)}{#if filterCount}&nbsp;· {m.export_filtered()}{/if}&nbsp;·
					{formatDay(today())}
				</p>
			</div>
			<Logo />
		</header>
		{#if truncated}
			<Alert tone="info">{m.export_truncated({ count: rows.length })}</Alert>
		{/if}

		{#if layout === 'list'}
			<table class="w-full border-collapse text-left text-body-md">
				<thead class="text-body-sm text-on-surface-variant">
					<tr class="border-b border-outline-variant">
						<th class="py-1.5 pr-3 font-normal">#</th>
						<th class="py-1.5 pr-3 font-normal">{m.export_col_title()}</th>
						<th class="py-1.5 pr-3 font-normal">{m.export_col_authors()}</th>
						<th class="py-1.5 pr-3 font-normal">{m.export_col_year()}</th>
						<th class="py-1.5 font-normal">{m.export_col_location()}</th>
					</tr>
				</thead>
				<tbody>
					{#each rows as r, i (r.card.id)}
						<tr class="break-inside-avoid border-b border-outline-variant/60 align-top">
							<td class="py-1.5 pr-3 text-on-surface-variant tabular-nums">{i + 1}</td>
							<td class="py-1.5 pr-3">
								<span class="font-semibold">{r.card.title}</span>
								{#if r.card.series_name}
									<span class="block text-body-sm text-on-surface-variant">
										{r.card.series_name}{#if r.card.series_position != null}&nbsp;{r.card
												.series_position}{/if}
									</span>
								{/if}
							</td>
							<td class="py-1.5 pr-3">{r.card.authors.join(', ')}</td>
							<td class="py-1.5 pr-3 tabular-nums">{r.card.year ?? ''}</td>
							<td class="py-1.5 text-body-sm">{r.locations.join('; ')}</td>
						</tr>
					{/each}
				</tbody>
			</table>
		{:else}
			<ul class="grid grid-cols-1 gap-x-6 gap-y-4 sm:grid-cols-2 print:grid-cols-2">
				{#each rows as r (r.card.id)}
					<li class="flex break-inside-avoid gap-3">
						<Cover
							{libraryId}
							coverId={r.card.cover_id}
							title={r.card.title}
							size="200"
							eager
							class="w-16 shrink-0 shadow-none"
						/>
						<div class="min-w-0 text-body-sm">
							<p class="font-headline text-title-md leading-snug">{r.card.title}</p>
							{#if r.card.authors.length}<p>{r.card.authors.join(', ')}</p>{/if}
							<p class="text-on-surface-variant">
								{join([
									r.card.series_name &&
										`${r.card.series_name}${r.card.series_position != null ? ` ${r.card.series_position}` : ''}`,
									r.card.year != null ? String(r.card.year) : null,
									...r.card.formats.map(formatLabel),
									...r.publishers
								])}
							</p>
							{#if r.isbns.length}<p class="text-on-surface-variant">
									ISBN {r.isbns.join(', ')}
								</p>{/if}
							{#if r.locations.length}<p>{r.locations.join('; ')}</p>{/if}
							{#if r.read_by.length}
								<p class="text-on-surface-variant">
									{m.export_col_read_by()}: {r.read_by.join(', ')}
								</p>
							{/if}
						</div>
					</li>
				{/each}
			</ul>
		{/if}
	{/if}
</main>

<style>
	@media print {
		:global(html),
		:global(body) {
			background: white !important;
		}
		.no-print {
			display: none !important;
		}
		.print-page {
			max-width: none;
			padding: 0;
		}
	}
	@page {
		margin: 14mm 12mm;
	}
</style>
