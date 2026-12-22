<script lang="ts">
	import ChevronDown from '@lucide/svelte/icons/chevron-down';
	import { Popover } from 'bits-ui';
	import { formatLabel, FORMATS } from '#lib/i18n.ts';
	import { m } from '#lib/paraglide/messages.js';
	import FormatIcon from './FormatIcon.svelte';

	/** Quick filter by format: a chip with a picker, or the choices themselves (inline). */
	let {
		values,
		inline = false,
		onchange
	}: { values: string[]; inline?: boolean; onchange: (values: string[]) => void } = $props();

	const toggle = (f: string) =>
		onchange(values.includes(f) ? values.filter((x) => x !== f) : [...values, f]);
</script>

{#snippet choices()}
	<div class="flex flex-wrap gap-2" role="group" aria-label={m.filter_field_format()}>
		{#each FORMATS as f (f)}
			<button class="chip" aria-pressed={values.includes(f)} onclick={() => toggle(f)}>
				<FormatIcon format={f} />
				{formatLabel(f)}
			</button>
		{/each}
	</div>
{/snippet}

{#if inline}
	{@render choices()}
{:else}
	<Popover.Root>
		<Popover.Trigger class="chip" aria-pressed={values.length > 0}>
			{m.filter_field_format()}{#if values.length}<span class="tabular-nums">
					({values.length})
				</span>{/if}
			<ChevronDown size={14} aria-hidden="true" />
		</Popover.Trigger>
		<Popover.Portal>
			<Popover.Content
				class="z-50 w-80 max-w-[calc(100vw-2rem)] rounded-md border border-outline-variant bg-surface p-3 shadow-pop"
				sideOffset={6}
				align="start"
			>
				{@render choices()}
			</Popover.Content>
		</Popover.Portal>
	</Popover.Root>
{/if}
