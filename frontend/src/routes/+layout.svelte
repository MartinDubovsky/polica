<script lang="ts">
	import '../app.css';
	import { getLocale } from '#lib/paraglide/runtime.js';
	import Toaster from '#lib/components/Toaster.svelte';
	import type { LayoutProps } from './$types';

	let { children }: LayoutProps = $props();

	$effect(() => {
		document.documentElement.lang = getLocale();
	});
</script>

{@render children()}
<Toaster />
