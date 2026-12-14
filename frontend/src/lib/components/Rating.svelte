<script lang="ts">
	import { m } from '#lib/paraglide/messages.js';
	import Flower from './Flower.svelte';

	/** Rating 1–5 shown as forget-me-nots; editable when `onchange` is given. */
	let {
		value = null,
		size = 18,
		onchange
	}: { value?: number | null; size?: number; onchange?: (v: number | null) => void } = $props();
	let hover = $state<number | null>(null);
	const shown = $derived(hover ?? value ?? 0);
</script>

{#if onchange}
	<div
		class="inline-flex items-center gap-0.5"
		role="group"
		aria-label={m.rating()}
		onmouseleave={() => (hover = null)}
	>
		{#each [1, 2, 3, 4, 5] as n (n)}
			<button
				type="button"
				aria-pressed={value === n}
				aria-label={m.rating_n({ n })}
				class="rounded-full p-0.5 transition-transform duration-150 hover:scale-110"
				onmouseenter={() => (hover = n)}
				onclick={() => onchange(value === n ? null : n)}
			>
				<Flower {size} tone={n <= shown ? 'petal' : 'muted'} />
			</button>
		{/each}
	</div>
{:else if value}
	<span class="inline-flex items-center gap-0.5" role="img" aria-label={m.rating_n({ n: value })}>
		{#each [1, 2, 3, 4, 5] as n (n)}<Flower {size} tone={n <= value ? 'petal' : 'muted'} />{/each}
	</span>
{/if}
