<script lang="ts">
	import X from '@lucide/svelte/icons/x';
	import { Dialog } from 'bits-ui';
	import type { Snippet } from 'svelte';
	import { m } from '#lib/paraglide/messages.js';

	let {
		open = $bindable(false),
		title,
		description,
		wide = false,
		children,
		footer
	}: {
		open?: boolean;
		title: string;
		description?: string;
		wide?: boolean;
		children: Snippet;
		footer?: Snippet;
	} = $props();
</script>

<Dialog.Root bind:open>
	<Dialog.Portal>
		<Dialog.Overlay class="fixed inset-0 z-40 bg-on-surface/30 backdrop-blur-[2px] animate-enter" />
		<Dialog.Content
			class="fixed inset-x-0 bottom-0 z-50 max-h-[92dvh] overflow-y-auto rounded-t-xl border border-outline-variant bg-surface p-5 shadow-pop animate-enter sm:inset-auto sm:top-1/2 sm:left-1/2 sm:w-[calc(100%-2rem)] sm:-translate-x-1/2 sm:-translate-y-1/2 sm:rounded-lg {wide
				? 'sm:max-w-2xl'
				: 'sm:max-w-md'}"
		>
			<div class="mb-4 flex items-start justify-between gap-4">
				<div>
					<Dialog.Title class="font-headline text-headline-md text-on-surface">
						{title}
					</Dialog.Title>
					{#if description}
						<Dialog.Description class="mt-1 text-body-md text-on-surface-variant">
							{description}
						</Dialog.Description>
					{/if}
				</div>
				<Dialog.Close class="btn-icon -my-2 -mr-2 shrink-0" aria-label={m.close()}>
					<X size={20} />
				</Dialog.Close>
			</div>
			{@render children()}
			{#if footer}
				<div class="mt-6 flex flex-wrap justify-end gap-2">{@render footer()}</div>
			{/if}
		</Dialog.Content>
	</Dialog.Portal>
</Dialog.Root>
