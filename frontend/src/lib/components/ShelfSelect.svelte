<script lang="ts">
	import { getLocations, shelfOptions } from '#lib/locations.ts';
	import { m } from '#lib/paraglide/messages.js';

	let {
		libraryId,
		value = $bindable(null),
		id = 'shelf'
	}: { libraryId: string; value?: string | null; id?: string } = $props();

	let options = $state<ReturnType<typeof shelfOptions>>([]);
	$effect(() => {
		getLocations(libraryId)
			.then((t) => (options = shelfOptions(t)))
			.catch(() => (options = []));
	});
	const groups = $derived(
		options.reduce<Record<string, typeof options>>((acc, o) => {
			(acc[o.group] ??= []).push(o);
			return acc;
		}, {})
	);
</script>

<select
	{id}
	class="input"
	value={value ?? ''}
	onchange={(e) => (value = e.currentTarget.value || null)}
>
	<option value="">{m.shelf_none()}</option>
	{#each Object.entries(groups) as [group, shelves] (group)}
		<optgroup label={group}>
			{#each shelves as s (s.id)}<option value={s.id}>{s.label}</option>{/each}
		</optgroup>
	{/each}
</select>
{#if options.length === 0}
	<p class="mt-1 text-body-sm text-on-surface-variant">{m.shelf_none_hint()}</p>
{/if}
