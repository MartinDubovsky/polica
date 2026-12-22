<script lang="ts">
	import FolderPlus from '@lucide/svelte/icons/folder-plus';
	import Plus from '@lucide/svelte/icons/plus';
	import X from '@lucide/svelte/icons/x';
	import FilterRows from './FilterRows.svelte';
	import ValuePicker from './ValuePicker.svelte';
	import {
		emptyGroup,
		enumOptions,
		fieldKind,
		FIELDS,
		isGroup,
		newCondition,
		type Condition,
		type Field,
		type Group
	} from '#lib/filters.ts';
	import type { WorkList } from '#lib/lists.ts';
	import type { LocationTree } from '#lib/locations.ts';
	import type { Person } from '#lib/people.ts';
	import { m } from '#lib/paraglide/messages.js';

	/** Rows of one filter group; groups can hold one more level of groups. */
	let {
		group,
		libraryId,
		lists,
		locations,
		people = [],
		depth = 0
	}: {
		group: Group;
		libraryId: string;
		lists: WorkList[];
		locations: LocationTree | null;
		people?: Person[];
		depth?: number;
	} = $props();

	type Option = { value: string; label: string; detail?: string };

	const listOptions = $derived<Option[]>(lists.map((l) => ({ value: l.id, label: l.name })));
	const personOptions = $derived<Option[]>(people.map((p) => ({ value: p.id, label: p.name })));
	const locationOptions = $derived<Record<string, Option[]>>({
		room: (locations?.rooms ?? []).map((r) => ({ value: r.id, label: r.name })),
		bookcase: (locations?.rooms ?? []).flatMap((r) =>
			r.bookcases.map((b) => ({ value: b.id, label: b.name, detail: r.name }))
		),
		shelf: (locations?.rooms ?? []).flatMap((r) =>
			r.bookcases.flatMap((b) =>
				b.shelves.map((s) => ({ value: s.id, label: s.name, detail: `${r.name} › ${b.name}` }))
			)
		)
	});

	function setField(c: Condition, field: Field) {
		c.field = field;
		c.values = [];
	}

	function toggleValue(c: Condition, v: string) {
		const vals = (c.values ?? []) as string[];
		c.values = vals.includes(v) ? vals.filter((x) => x !== v) : [...vals, v];
	}

	function setRange(c: Condition, i: 0 | 1, raw: string, numeric: boolean) {
		const vals = [...(c.values ?? [null, null])];
		while (vals.length < 2) vals.push(null);
		vals[i] = raw === '' ? null : numeric ? Number(raw) : raw;
		c.values = vals;
	}

	const strings = (c: Condition) => (c.values ?? []).map(String);
</script>

<div class="flex flex-col gap-3">
	{#each group.items as node, i (node)}
		{#if isGroup(node)}
			<div class="rounded-md border border-outline-variant bg-surface-container-low/60 p-3">
				<div class="mb-3 flex flex-wrap items-center gap-2 text-body-md">
					<select
						class="input min-h-9 w-auto py-1"
						aria-label={m.filter_group_negate()}
						value={node.negate ? 'not' : ''}
						onchange={(e) => (node.negate = e.currentTarget.value === 'not')}
					>
						<option value="">{m.filter_group_is()}</option>
						<option value="not">{m.filter_group_is_not()}</option>
					</select>
					<select
						class="input min-h-9 w-auto py-1"
						aria-label={m.filter_match()}
						bind:value={node.op}
					>
						<option value="and">{m.filter_all()}</option>
						<option value="or">{m.filter_any()}</option>
					</select>
					<button
						type="button"
						class="btn-icon ml-auto size-8"
						aria-label={m.filter_remove_group()}
						title={m.filter_remove_group()}
						onclick={() => group.items.splice(i, 1)}
					>
						<X size={18} />
					</button>
				</div>
				<FilterRows group={node} {libraryId} {lists} {locations} {people} depth={depth + 1} />
			</div>
		{:else}
			{@const kind = fieldKind(node.field)}
			<div
				class="grid grid-cols-[minmax(0,1fr)_auto_auto] items-start gap-2 sm:grid-cols-[11rem_8rem_minmax(0,1fr)_auto]"
			>
				<select
					class="input min-h-11"
					aria-label={m.filter_field()}
					value={node.field}
					onchange={(e) => setField(node, e.currentTarget.value as Field)}
				>
					{#each FIELDS as f (f.field)}<option value={f.field}>{f.label()}</option>{/each}
				</select>
				<select
					class="input min-h-11"
					aria-label={m.filter_negate()}
					value={node.negate ? 'not' : ''}
					onchange={(e) => (node.negate = e.currentTarget.value === 'not')}
				>
					<option value="">{kind === 'flag' ? m.filter_yes() : m.filter_is()}</option>
					<option value="not">{kind === 'flag' ? m.filter_no() : m.filter_is_not()}</option>
				</select>
				<button
					type="button"
					class="btn-icon sm:order-last"
					aria-label={m.filter_remove_condition()}
					title={m.filter_remove_condition()}
					onclick={() => group.items.splice(i, 1)}
				>
					<X size={18} />
				</button>
				<div class="col-span-3 sm:col-span-1">
					{#if kind === 'text'}
						<input
							class="input"
							aria-label={m.filter_field_text()}
							value={strings(node)[0] ?? ''}
							oninput={(e) => (node.values = [e.currentTarget.value])}
						/>
					{:else if kind === 'enum'}
						<div class="flex flex-wrap gap-1.5 py-1">
							{#each enumOptions(node.field) as o (o.value)}
								<button
									type="button"
									class="chip"
									aria-pressed={strings(node).includes(o.value)}
									onclick={() => toggleValue(node, o.value)}
								>
									{o.label}
								</button>
							{/each}
						</div>
					{:else if kind === 'facet'}
						<ValuePicker
							{libraryId}
							facet={node.field as 'creator' | 'series' | 'genre' | 'subject' | 'language'}
							label={m.filter_values()}
							bind:values={() => strings(node), (v) => (node.values = v)}
						/>
					{:else if kind === 'list'}
						<ValuePicker
							{libraryId}
							options={listOptions}
							label={m.filter_values()}
							bind:values={() => strings(node), (v) => (node.values = v)}
						/>
					{:else if kind === 'person'}
						<ValuePicker
							{libraryId}
							options={personOptions}
							label={m.filter_values()}
							bind:values={() => strings(node), (v) => (node.values = v)}
						/>
					{:else if kind === 'location'}
						<ValuePicker
							{libraryId}
							options={locationOptions[node.field] ?? []}
							label={m.filter_values()}
							bind:values={() => strings(node), (v) => (node.values = v)}
						/>
					{:else if kind === 'range' || kind === 'dates'}
						<div class="flex items-center gap-2">
							{#each [0, 1] as const as end (end)}
								<input
									class="input"
									type={kind === 'range' ? 'number' : 'date'}
									aria-label={end === 0 ? m.filter_from() : m.filter_to()}
									placeholder={end === 0 ? m.filter_from() : m.filter_to()}
									value={node.values?.[end] ?? ''}
									oninput={(e) => setRange(node, end, e.currentTarget.value, kind === 'range')}
								/>
								{#if end === 0}<span aria-hidden="true">–</span>{/if}
							{/each}
						</div>
					{/if}
				</div>
			</div>
		{/if}
	{/each}

	<div class="flex flex-wrap gap-2">
		<button
			type="button"
			class="btn-ghost min-h-9 px-2"
			onclick={() => group.items.push(newCondition('creator'))}
		>
			<Plus size={16} aria-hidden="true" />{m.filter_add_condition()}
		</button>
		{#if depth === 0}
			<button
				type="button"
				class="btn-ghost min-h-9 px-2"
				onclick={() => {
					const g = emptyGroup();
					g.op = 'or';
					g.items.push(newCondition('creator'));
					group.items.push(g);
				}}
			>
				<FolderPlus size={16} aria-hidden="true" />{m.filter_add_group()}
			</button>
		{/if}
	</div>
</div>
