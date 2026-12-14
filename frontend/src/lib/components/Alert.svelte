<script lang="ts">
	import type { Snippet } from 'svelte';
	let {
		tone = 'error',
		children
	}: { tone?: 'error' | 'info' | 'success' | 'warning'; children: Snippet } = $props();
	const cls = {
		error: 'bg-error-container text-on-error-container',
		info: 'bg-primary-tint text-on-primary-tint',
		success: 'bg-success-container text-on-success-container',
		warning: 'bg-warning-container text-on-warning-container'
	};
</script>

<div
	class="rounded-md px-4 py-3 text-body-md {cls[tone]}"
	role={tone === 'error' ? 'alert' : 'status'}
>
	{@render children()}
</div>
