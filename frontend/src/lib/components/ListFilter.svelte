<script lang="ts">
	import ChevronDown from '@lucide/svelte/icons/chevron-down';
	import Lock from '@lucide/svelte/icons/lock';
	import { Popover } from 'bits-ui';
	import type { WorkList } from '#lib/lists.ts';
	import { m } from '#lib/paraglide/messages.js';
	import Segmented from './Segmented.svelte';

	/**
	 * Filter by lists: works on all chosen lists (AND) or any of them (OR),
	 * and not on the excluded lists (NOT).
	 */
	let {
		lists,
		include,
		exclude,
		any,
		manageHref,
		onchange
	}: {
		lists: WorkList[];
		include: string[];
		exclude: string[];
		any: boolean;
		manageHref: string;
		onchange: (v: { include: string[]; exclude: string[]; any: boolean }) => void;
	} = $props();

	const count = $derived(include.length + exclude.length);
	const label = $derived(
		count === 1
			? (lists.find((l) => l.id === (include[0] ?? exclude[0]))?.name ?? m.filter_lists())
			: m.filter_lists()
	);

	function set(id: string, state: 'in' | 'out' | null) {
		onchange({
			include:
				state === 'in' ? [...include.filter((x) => x !== id), id] : include.filter((x) => x !== id),
			exclude:
				state === 'out'
					? [...exclude.filter((x) => x !== id), id]
					: exclude.filter((x) => x !== id),
			any
		});
	}
</script>

<Popover.Root>
	<Popover.Trigger class="chip" aria-pressed={count > 0}>
		{#if count === 1 && exclude.length}{m.filter_not()}&nbsp;{/if}{label}
		{#if count > 1}<span class="tabular-nums">({count})</span>{/if}
		<ChevronDown size={14} aria-hidden="true" />
	</Popover.Trigger>
	<Popover.Portal>
		<Popover.Content
			class="z-50 w-80 max-w-[calc(100vw-2rem)] rounded-md border border-outline-variant bg-surface p-3 shadow-pop"
			sideOffset={6}
			align="start"
		>
			{#if lists.length === 0}
				<p class="px-1 py-2 text-body-md text-on-surface-variant">{m.lists_empty_text()}</p>
			{:else}
				{#if include.length > 1}
					<Segmented
						class="mb-3"
						size="sm"
						label={m.filter_lists_mode()}
						options={[
							{ value: 'all', label: m.filter_lists_all() },
							{ value: 'any', label: m.filter_lists_any() }
						]}
						value={any ? 'any' : 'all'}
						onchange={(v) => onchange({ include, exclude, any: v === 'any' })}
					/>
				{/if}
				<ul class="flex max-h-72 flex-col gap-0.5 overflow-y-auto">
					{#each lists as l (l.id)}
						{@const state = include.includes(l.id) ? 'in' : exclude.includes(l.id) ? 'out' : null}
						<li class="flex items-center gap-2 rounded-sm px-1 py-1">
							<span class="flex min-w-0 flex-1 items-center gap-1.5 text-body-md">
								{#if l.personal}<Lock size={13} class="shrink-0" aria-label={m.personal()} />{/if}
								<span class="truncate">{l.name}</span>
							</span>
							<div class="flex shrink-0 gap-1" role="group" aria-label={l.name}>
								<button
									class="chip min-h-7 px-2 text-label-sm"
									aria-pressed={state === 'in'}
									onclick={() => set(l.id, state === 'in' ? null : 'in')}
								>
									{m.filter_on_list()}
								</button>
								<button
									class="chip min-h-7 px-2 text-label-sm"
									aria-pressed={state === 'out'}
									onclick={() => set(l.id, state === 'out' ? null : 'out')}
								>
									{m.filter_not()}
								</button>
							</div>
						</li>
					{/each}
				</ul>
			{/if}
			<a class="mt-2 block px-1 text-label-md text-primary-deep hover:underline" href={manageHref}>
				{m.lists_manage()}
			</a>
		</Popover.Content>
	</Popover.Portal>
</Popover.Root>
