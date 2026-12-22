<script lang="ts">
	let { href = '/' }: { href?: string } = $props();
</script>

<a {href} class="flex items-center gap-2.5 rounded-md">
	<img src="/favicon.svg" alt="" width="36" height="36" class="size-9" />
	<span class="font-headline text-headline-md text-on-surface">Polica</span>
</a>
