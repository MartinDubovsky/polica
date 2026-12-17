<script lang="ts">
	import type { Schemas } from '#lib/api/client.ts';
	import Cover from '#lib/components/Cover.svelte';
	import { m } from '#lib/paraglide/messages.js';

	/** A row of book covers that scrolls sideways: more by the author, more in the series. */
	let {
		libraryId,
		title,
		href,
		books,
		label
	}: {
		libraryId: string;
		title: string;
		/** the whole list in the library */
		href: string;
		books: Schemas['WorkCard'][];
		label?: (b: Schemas['WorkCard']) => string | null;
	} = $props();
</script>

<section class="mt-8 min-w-0">
	<div class="mb-3 flex items-baseline justify-between gap-4">
		<h2 class="text-headline-md">{title}</h2>
		<a class="text-label-lg text-primary-deep hover:underline" {href}>
			{m.show_all({ count: books.length })}
		</a>
	</div>
	<ul class="-mx-1 flex snap-x gap-4 overflow-x-auto px-1 pb-2 [scrollbar-width:thin]">
		{#each books as b (b.id)}
			<li class="w-28 shrink-0 snap-start sm:w-32">
				<a href="/l/{libraryId}/works/{b.id}" class="group block">
					<Cover {libraryId} coverId={b.cover_id} title={b.title} size="200" />
					<p class="mt-2 line-clamp-2 text-label-md text-on-surface group-hover:underline">
						{b.title}
					</p>
					{#if label?.(b)}<p class="text-body-sm text-on-surface-variant">{label(b)}</p>{/if}
				</a>
			</li>
		{/each}
	</ul>
</section>
