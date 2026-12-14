<script lang="ts">
	import type { Snippet } from 'svelte';
	import Flower from './Flower.svelte';
	let { title, text, children }: { title: string; text?: string; children?: Snippet } = $props();
</script>

<div class="flex flex-col items-center gap-3 px-6 py-14 text-center animate-enter">
	<div class="flex items-end gap-1" aria-hidden="true">
		<Flower size={22} tone="soft" />
		<Flower size={34} />
		<Flower size={18} tone="soft" />
	</div>
	<h2 class="text-headline-md text-on-surface">{title}</h2>
	{#if text}<p class="max-w-md text-body-md text-on-surface-variant">{text}</p>{/if}
	{#if children}<div class="mt-2 flex flex-wrap justify-center gap-2">
			{@render children()}
		</div>{/if}
</div>
