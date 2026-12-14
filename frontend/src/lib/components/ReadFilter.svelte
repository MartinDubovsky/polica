<script lang="ts">
	import ChevronDown from '@lucide/svelte/icons/chevron-down';
	import { Popover } from 'bits-ui';
	import { m } from '#lib/paraglide/messages.js';
	import type { Person } from '#lib/people.ts';

	type State = '' | 'finished' | 'reading' | 'unread';

	/** Quick filter by reading state, for anyone or one person. */
	let {
		people,
		state,
		person,
		onchange
	}: {
		people: Person[];
		state: State;
		person: string;
		onchange: (state: State, person: string) => void;
	} = $props();

	const STATES: [State, () => string][] = [
		['finished', m.read_state_finished],
		['reading', m.read_state_reading],
		['unread', m.read_state_unread]
	];
	const household = $derived(people.filter((p) => p.kind === 'household'));
	const label = $derived(
		state
			? `${STATES.find(([s]) => s === state)![1]()}${person ? ` · ${people.find((p) => p.id === person)?.name ?? ''}` : ''}`
			: m.read_state()
	);
</script>

<Popover.Root>
	<Popover.Trigger class="chip" aria-pressed={!!state}>
		{label}<ChevronDown size={14} aria-hidden="true" />
	</Popover.Trigger>
	<Popover.Portal>
		<Popover.Content
			class="z-50 w-72 max-w-[calc(100vw-2rem)] rounded-md border border-outline-variant bg-surface p-3 shadow-pop"
			sideOffset={6}
			align="start"
		>
			<div class="flex flex-col gap-3">
				<div class="flex flex-wrap gap-1.5" role="group" aria-label={m.read_state()}>
					{#each STATES as [value, text] (value)}
						<button
							class="chip"
							aria-pressed={state === value}
							onclick={() => onchange(state === value ? '' : value, person)}
						>
							{text()}
						</button>
					{/each}
				</div>
				<label class="flex flex-col gap-1.5">
					<span class="text-label-md">{m.read_state_who()}</span>
					<select
						class="input"
						value={person}
						onchange={(e) => onchange(state || 'finished', e.currentTarget.value)}
					>
						<option value="">{m.read_state_anyone()}</option>
						{#each household as p (p.id)}<option value={p.id}>{p.name}</option>{/each}
					</select>
				</label>
			</div>
		</Popover.Content>
	</Popover.Portal>
</Popover.Root>
