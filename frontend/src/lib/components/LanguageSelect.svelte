<script lang="ts">
	import Languages from '@lucide/svelte/icons/languages';
	import { m } from '#lib/paraglide/messages.js';
	import { getLocale, locales, setLocale } from '#lib/paraglide/runtime.js';

	let { onchange }: { onchange?: (locale: string) => void | Promise<void> } = $props();
	const names: Record<string, string> = {
		sk: 'Slovenčina',
		en: 'English',
		de: 'Deutsch',
		es: 'Español'
	};
</script>

<label class="inline-flex items-center gap-2 text-label-md text-on-surface-variant">
	<Languages size={18} aria-hidden="true" />
	<span class="sr-only">{m.language()}</span>
	<select
		class="rounded-md border border-outline-variant bg-surface px-2 py-1.5 text-body-md text-on-surface"
		value={getLocale()}
		onchange={async (e) => {
			const value = e.currentTarget.value as (typeof locales)[number];
			await onchange?.(value);
			void setLocale(value);
		}}
	>
		{#each locales as l (l)}
			<option value={l}>{names[l]}</option>
		{/each}
	</select>
</label>
