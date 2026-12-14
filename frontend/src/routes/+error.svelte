<script lang="ts">
	import { page } from '$app/state';
	import { m } from '#lib/paraglide/messages.js';
	import EmptyState from '#lib/components/EmptyState.svelte';
</script>

<main class="page">
	<EmptyState
		title={page.status === 404 ? m.error_page_not_found() : m.error_page_title()}
		text={page.status === 404 ? m.error_page_not_found_text() : page.error?.message}
	>
		<a class="btn-primary" href="/">{m.go_home()}</a>
	</EmptyState>
</main>
