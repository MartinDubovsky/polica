<script lang="ts">
	import { m } from '#lib/paraglide/messages.js';
	let { label = m.loading() }: { label?: string } = $props();
</script>

<div class="flex items-center justify-center gap-2 py-10 text-on-surface-variant" role="status">
	<span
		class="size-5 animate-spin rounded-full border-2 border-secondary border-t-primary-deep motion-reduce:animate-none"
	></span>
	<span class="text-body-md">{label}</span>
</div>
