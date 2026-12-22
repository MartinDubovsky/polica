<script lang="ts">
	import RotateCcw from '@lucide/svelte/icons/rotate-ccw';
	import RotateCw from '@lucide/svelte/icons/rotate-cw';
	import { m } from '#lib/paraglide/messages.js';
	import { player } from '#lib/player.svelte.ts';

	/** Jump by a few seconds; the number stands inside the arrow. */
	let { seconds, large = false }: { seconds: number; large?: boolean } = $props();
	const Icon = $derived(seconds < 0 ? RotateCcw : RotateCw);
	const n = $derived(Math.abs(seconds));
	const label = $derived(
		seconds < 0 ? m.player_back({ seconds: n }) : m.player_forward({ seconds: n })
	);
</script>

<button
	class="btn-icon relative shrink-0 {large ? 'size-14' : ''}"
	aria-label={label}
	title={label}
	onclick={() => player.skip(seconds)}
>
	<Icon size={large ? 38 : 28} strokeWidth={large ? 1.5 : 1.75} aria-hidden="true" />
	<span
		class="absolute inset-0 flex items-center justify-center pt-px {large
			? 'text-label-md'
			: 'text-[0.5625rem] font-bold'}"
	>
		{n}
	</span>
</button>
