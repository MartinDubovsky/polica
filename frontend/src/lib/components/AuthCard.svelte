<script lang="ts">
	import type { Snippet } from 'svelte';
	import Flower from './Flower.svelte';
	import LanguageSelect from './LanguageSelect.svelte';

	let { title, subtitle, children }: { title: string; subtitle?: string; children: Snippet } =
		$props();
</script>

<main class="relative flex min-h-dvh items-center justify-center overflow-hidden px-4 py-10">
	<div class="pointer-events-none absolute -top-6 -left-6 opacity-60" aria-hidden="true">
		<Flower size={120} tone="soft" />
	</div>
	<div class="pointer-events-none absolute right-6 bottom-8 opacity-50" aria-hidden="true">
		<Flower size={64} tone="soft" />
	</div>
	<div class="absolute top-4 right-4"><LanguageSelect /></div>
	<div class="card relative w-full max-w-md p-6 animate-enter sm:p-8">
		<div class="mb-6 flex items-center gap-3">
			<span
				class="inline-flex size-11 items-center justify-center rounded-md border border-outline-variant bg-primary-tint"
			>
				<Flower size={28} />
			</span>
			<div>
				<h1 class="text-headline-lg text-on-surface">{title}</h1>
				{#if subtitle}<p class="text-body-md text-on-surface-variant">{subtitle}</p>{/if}
			</div>
		</div>
		{@render children()}
	</div>
</main>
