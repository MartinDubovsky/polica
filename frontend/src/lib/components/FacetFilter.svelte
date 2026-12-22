<script lang="ts">
	import ChevronDown from '@lucide/svelte/icons/chevron-down';
	import { Popover } from 'bits-ui';
	import { m } from '#lib/paraglide/messages.js';
	import ValuePicker from './ValuePicker.svelte';

	/** A quick filter chip that opens a picker of authors, subjects… */
	let {
		libraryId,
		facet,
		label,
		values,
		onchange
	}: {
		libraryId: string;
		facet: 'creator' | 'genre' | 'subject' | 'series' | 'language';
		label: string;
		values: string[];
		onchange: (values: string[]) => void;
	} = $props();
</script>

<Popover.Root>
	<Popover.Trigger class="chip" aria-pressed={values.length > 0}>
		{label}{#if values.length}<span class="tabular-nums">({values.length})</span>{/if}
		<ChevronDown size={14} aria-hidden="true" />
	</Popover.Trigger>
	<Popover.Portal>
		<Popover.Content
			class="z-50 w-80 max-w-[calc(100vw-2rem)] rounded-md border border-outline-variant bg-surface p-3 shadow-pop"
			sideOffset={6}
			align="start"
		>
			<ValuePicker {libraryId} {facet} {label} bind:values={() => values, (v) => onchange(v)} />
			{#if values.length > 1}
				<p class="mt-2 text-body-sm text-on-surface-variant">{m.filter_any_of_these()}</p>
			{/if}
		</Popover.Content>
	</Popover.Portal>
</Popover.Root>
