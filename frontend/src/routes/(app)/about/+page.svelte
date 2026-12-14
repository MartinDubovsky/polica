<script lang="ts">
	import { untrack } from 'svelte';
	import { api, client } from '#lib/api/client.ts';
	import Alert from '#lib/components/Alert.svelte';
	import Flower from '#lib/components/Flower.svelte';
	import Spinner from '#lib/components/Spinner.svelte';
	import { errorMessage } from '#lib/i18n.ts';
	import { parseMarkdown, type Block } from '#lib/markdown.ts';
	import { m } from '#lib/paraglide/messages.js';
	import { getLocale } from '#lib/paraglide/runtime.js';

	let version = $state('');
	let blocks = $state<Block[] | null>(null);
	let error = $state('');

	$effect(() => {
		untrack(async () => {
			try {
				const [v, c] = await Promise.all([
					api(client.GET('/api/v1/version')),
					api(client.GET('/api/v1/changelog', { params: { query: { lang: getLocale() } } }))
				]);
				version = v.version;
				// The first heading is the document title; the page has its own.
				blocks = parseMarkdown(c.markdown).filter(
					(b, i) => !(i === 0 && b.kind === 'heading' && b.level === 1)
				);
			} catch (e) {
				error = errorMessage(e);
			}
		});
	});
</script>

<svelte:head><title>{m.nav_about()} · Polica</title></svelte:head>

<div class="page max-w-3xl">
	<div class="mb-8 flex items-center gap-4">
		<Flower size={56} />
		<div>
			<h1 class="text-display-sm text-on-surface md:text-display-lg">Polica</h1>
			<p class="text-body-lg text-on-surface-variant">{m.about_tagline()}</p>
			{#if version}<p class="mt-1 text-label-lg text-on-surface-variant">
					{m.about_version({ version })}
				</p>{/if}
		</div>
	</div>

	<h2 class="mb-3 font-headline text-headline-lg">{m.changelog()}</h2>
	{#if error}
		<Alert>{error}</Alert>
	{:else if blocks === null}
		<Spinner />
	{:else}
		<article class="card p-5 text-body-lg text-on-surface">
			{#each blocks as b, i (i)}
				{#if b.kind === 'heading' && b.level <= 2}
					<h3 class="mt-6 mb-2 font-headline text-headline-md first:mt-0">{b.text}</h3>
				{:else if b.kind === 'heading'}
					<h4 class="mt-4 mb-1 text-label-lg tracking-wide text-on-surface-variant uppercase">
						{b.text}
					</h4>
				{:else if b.kind === 'list'}
					<ul class="ml-5 list-disc space-y-1 marker:text-primary">
						{#each b.items as item, j (j)}<li>{item}</li>{/each}
					</ul>
				{:else}
					<p class="my-2 text-on-surface-variant">{b.text}</p>
				{/if}
			{/each}
		</article>
	{/if}
</div>
