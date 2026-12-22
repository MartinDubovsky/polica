<script lang="ts">
	import ArrowLeft from '@lucide/svelte/icons/arrow-left';
	import type { Snippet } from 'svelte';

	/**
	 * The head of a page in one row: title, a short fact beside it (a count) and
	 * the actions at the right. Content starts right below it, so explanations
	 * belong to the empty state, and rare actions into a `MoreMenu`.
	 * Actions with text use `btn-head` with the text in `<span class="btn-head-text">`:
	 * on a phone only the icon is left.
	 */
	let {
		title,
		meta,
		back,
		eyebrow,
		children
	}: {
		title: string;
		/** a short fact next to the title */
		meta?: string | Snippet;
		back?: { href: string; label: string };
		/** a small line above the title, e.g. the room of a bookcase */
		eyebrow?: string;
		children?: Snippet;
	} = $props();
</script>

<div class="mb-2 flex min-h-11 items-center gap-2 md:mb-3">
	{#if back}
		<a class="btn-icon -ml-2 shrink-0" href={back.href} aria-label={back.label} title={back.label}>
			<ArrowLeft size={20} />
		</a>
	{/if}
	<div class="min-w-0 flex-1">
		{#if eyebrow}<p class="truncate text-body-sm text-on-surface-variant">{eyebrow}</p>{/if}
		<div class="flex flex-wrap items-baseline gap-x-3">
			<h1 class="line-clamp-2 text-headline-lg text-on-surface md:text-display-sm">{title}</h1>
			{#if meta}
				<div class="text-body-md text-on-surface-variant tabular-nums" aria-live="polite">
					{#if typeof meta === 'string'}{meta}{:else}{@render meta()}{/if}
				</div>
			{/if}
		</div>
	</div>
	{#if children}
		<div class="flex shrink-0 items-center gap-1 sm:gap-2 print:hidden">{@render children()}</div>
	{/if}
</div>
