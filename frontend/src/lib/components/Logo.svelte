<script lang="ts">
	import Flower from './Flower.svelte';
	let { href = '/' }: { href?: string } = $props();
</script>

<a {href} class="flex items-center gap-2.5 rounded-md">
	<span
		class="inline-flex size-9 items-center justify-center rounded-md border border-outline-variant bg-primary-tint"
	>
		<Flower size={22} />
	</span>
	<span class="font-headline text-headline-md text-on-surface">Polica</span>
</a>
