<script lang="ts">
	import X from '@lucide/svelte/icons/x';
	import { Dialog } from 'bits-ui';
	import type { Snippet } from 'svelte';
	import { m } from '#lib/paraglide/messages.js';

	/**
	 * A panel over the book: a sheet from the bottom on a phone, a column on the
	 * right elsewhere. The book stays visible, so a change of its look shows at once.
	 */
	let {
		open = $bindable(false),
		title,
		tall = false,
		head,
		children
	}: {
		open?: boolean;
		title: string;
		/** use the height there is (lists), not just what the content needs */
		tall?: boolean;
		head?: Snippet;
		children: Snippet;
	} = $props();
</script>

<Dialog.Root bind:open>
	<Dialog.Portal>
		<Dialog.Overlay class="fixed inset-0 z-40" />
		<Dialog.Content
			class="fixed inset-x-0 bottom-0 z-50 flex flex-col rounded-t-xl border border-outline-variant bg-surface text-on-surface shadow-pop animate-rise sm:inset-y-0 sm:right-0 sm:left-auto sm:max-h-none sm:w-96 sm:rounded-none sm:border-y-0 sm:border-r-0 sm:animate-fade {tall
				? 'h-[75dvh] sm:h-auto'
				: 'max-h-[75dvh]'}"
		>
			<div class="flex min-h-14 shrink-0 items-center gap-2 pr-2 pl-5">
				<Dialog.Title class="min-w-0 flex-1 truncate font-headline text-headline-md">
					{title}
				</Dialog.Title>
				<Dialog.Close class="btn-icon" aria-label={m.close()}><X size={20} /></Dialog.Close>
			</div>
			{#if head}<div class="shrink-0 px-5 pb-3">{@render head()}</div>{/if}
			<div class="min-h-0 flex-1 overflow-y-auto pb-[env(safe-area-inset-bottom)]">
				{@render children()}
			</div>
		</Dialog.Content>
	</Dialog.Portal>
</Dialog.Root>
