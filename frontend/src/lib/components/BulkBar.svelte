<script lang="ts">
	import FolderInput from '@lucide/svelte/icons/folder-input';
	import ListMinus from '@lucide/svelte/icons/list-minus';
	import ListPlus from '@lucide/svelte/icons/list-plus';
	import PenLine from '@lucide/svelte/icons/pen-line';
	import Trash from '@lucide/svelte/icons/trash';
	import { DropdownMenu } from 'bits-ui';
	import { api, client, type Schemas } from '#lib/api/client.ts';
	import { AUDIENCES, audienceLabel, errorMessage } from '#lib/i18n.ts';
	import type { WorkList } from '#lib/lists.ts';
	import { m } from '#lib/paraglide/messages.js';
	import { toast } from '#lib/toasts.svelte.ts';
	import Confirm from './Confirm.svelte';
	import Modal from './Modal.svelte';
	import ShelfSelect from './ShelfSelect.svelte';

	type Request = Omit<Schemas['BulkRequest'], 'work_ids'>;

	/** Actions for the selected works; each one can be undone from the toast. */
	let {
		libraryId,
		selected,
		lists,
		currentList,
		onclear,
		ondone,
		onnewlist
	}: {
		libraryId: string;
		selected: string[];
		lists: WorkList[];
		currentList: WorkList | null;
		onclear: () => void;
		ondone: () => void;
		onnewlist: (name: string) => Promise<WorkList>;
	} = $props();

	let busy = $state(false);

	async function run(req: Request, message: (n: number) => string) {
		busy = true;
		try {
			const res = await api(
				client.POST('/api/v1/libraries/{library_id}/bulk', {
					params: { path: { library_id: libraryId } },
					body: { work_ids: selected, ...req }
				})
			);
			onclear();
			ondone();
			toast(message(res.changed), {
				action: {
					label: m.undo(),
					run: async () => {
						try {
							await api(
								client.POST('/api/v1/libraries/{library_id}/history/{group_id}/revert', {
									params: { path: { library_id: libraryId, group_id: res.group_id } }
								})
							);
							ondone();
							toast(m.undone());
						} catch (e) {
							toast(errorMessage(e), { tone: 'error' });
						}
					}
				}
			});
			return true;
		} catch (e) {
			toast(errorMessage(e), { tone: 'error' });
			return false;
		} finally {
			busy = false;
		}
	}

	// ---- move
	let moveOpen = $state(false);
	let shelf = $state<string | null>(null);

	// ---- lists
	let newListOpen = $state(false);
	let newListName = $state('');
	async function addToNewList(e: SubmitEvent) {
		e.preventDefault();
		try {
			const l = await onnewlist(newListName.trim());
			newListOpen = false;
			await run({ action: 'add_to_list', list_id: l.id }, (n) =>
				m.bulk_added_to_list({ count: n, name: l.name })
			);
		} catch (err) {
			toast(errorMessage(err), { tone: 'error' });
		}
	}

	// ---- fields
	let fieldsOpen = $state(false);
	let audience = $state('keep');
	let seriesChoice = $state('keep');
	let addSubjects = $state('');
	let removeSubjects = $state('');
	let series = $state<Schemas['SeriesOut'][]>([]);

	async function openFields() {
		audience = 'keep';
		seriesChoice = 'keep';
		addSubjects = '';
		removeSubjects = '';
		fieldsOpen = true;
		const page = await api(
			client.GET('/api/v1/libraries/{library_id}/series', {
				params: { path: { library_id: libraryId }, query: { limit: 500 } }
			})
		).catch(() => null);
		series = (page?.items ?? []).sort((a, b) => a.name.localeCompare(b.name));
	}

	const split = (s: string) =>
		s
			.split(',')
			.map((x) => x.trim())
			.filter(Boolean);

	async function saveFields(e: SubmitEvent) {
		e.preventDefault();
		const fields: Schemas['WorkFields'] = {
			add_subjects: split(addSubjects),
			remove_subjects: split(removeSubjects)
		};
		if (audience !== 'keep')
			fields.audience = audience === 'none' ? null : (audience as (typeof AUDIENCES)[number]);
		if (seriesChoice !== 'keep') fields.series_id = seriesChoice === 'none' ? null : seriesChoice;
		if (await run({ action: 'set', fields }, (n) => m.bulk_changed({ count: n })))
			fieldsOpen = false;
	}

	let confirmTrash = $state(false);
	const count = $derived(selected.length);
	const itemClass =
		'flex cursor-pointer items-center gap-2 rounded-sm px-3 py-2 text-body-md data-highlighted:bg-surface-container-low';
</script>

<div
	class="sticky top-[72px] z-20 mb-4 flex flex-wrap items-center gap-2 rounded-md border border-primary bg-primary-tint px-3 py-2 text-on-primary-tint animate-enter"
	role="toolbar"
	aria-label={m.bulk_actions()}
>
	<span class="px-1 text-label-lg tabular-nums">{m.selected_count({ count })}</span>
	<button class="btn-ghost min-h-8 px-2" onclick={onclear}>{m.clear_selection()}</button>
	<div class="ml-auto flex flex-wrap items-center gap-1">
		<button
			class="btn-ghost min-h-8 px-2"
			disabled={busy}
			onclick={() => {
				shelf = null;
				moveOpen = true;
			}}
		>
			<FolderInput size={16} aria-hidden="true" />{m.bulk_move()}
		</button>
		<DropdownMenu.Root>
			<DropdownMenu.Trigger class="btn-ghost min-h-8 px-2" disabled={busy}>
				<ListPlus size={16} aria-hidden="true" />{m.bulk_add_to_list()}
			</DropdownMenu.Trigger>
			<DropdownMenu.Portal>
				<DropdownMenu.Content
					class="z-50 max-h-80 min-w-56 overflow-y-auto rounded-md border border-outline-variant bg-surface p-1 shadow-pop"
					sideOffset={6}
					align="end"
				>
					{#each lists as l (l.id)}
						<DropdownMenu.Item
							class={itemClass}
							onSelect={() =>
								run({ action: 'add_to_list', list_id: l.id }, (n) =>
									m.bulk_added_to_list({ count: n, name: l.name })
								)}
						>
							{l.name}
						</DropdownMenu.Item>
					{/each}
					{#if lists.length}<DropdownMenu.Separator class="my-1 h-px bg-outline-variant" />{/if}
					<DropdownMenu.Item
						class={itemClass}
						onSelect={() => {
							newListName = '';
							newListOpen = true;
						}}
					>
						{m.list_new()}…
					</DropdownMenu.Item>
				</DropdownMenu.Content>
			</DropdownMenu.Portal>
		</DropdownMenu.Root>
		{#if currentList}
			<button
				class="btn-ghost min-h-8 px-2"
				disabled={busy}
				onclick={() =>
					run({ action: 'remove_from_list', list_id: currentList.id }, (n) =>
						m.bulk_removed_from_list({ count: n, name: currentList.name })
					)}
			>
				<ListMinus size={16} aria-hidden="true" />{m.bulk_remove_from_list()}
			</button>
		{/if}
		<button class="btn-ghost min-h-8 px-2" disabled={busy} onclick={openFields}>
			<PenLine size={16} aria-hidden="true" />{m.bulk_edit_fields()}
		</button>
		<button class="btn-danger min-h-8" disabled={busy} onclick={() => (confirmTrash = true)}>
			<Trash size={16} aria-hidden="true" />{m.move_to_trash()}
		</button>
	</div>
</div>

<Modal bind:open={moveOpen} title={m.bulk_move()} description={m.bulk_move_text({ count })}>
	<label class="flex flex-col gap-1.5">
		<span class="text-label-lg">{m.shelf()}</span>
		<ShelfSelect {libraryId} id="bulk-shelf" bind:value={shelf} />
	</label>
	{#snippet footer()}
		<button class="btn-ghost" onclick={() => (moveOpen = false)}>{m.cancel()}</button>
		<button
			class="btn-primary"
			disabled={busy}
			onclick={async () => {
				if (await run({ action: 'move', shelf_id: shelf }, (n) => m.bulk_moved({ count: n })))
					moveOpen = false;
			}}
		>
			{m.bulk_move()}
		</button>
	{/snippet}
</Modal>

<Modal bind:open={newListOpen} title={m.list_new()}>
	<form id="bulk-new-list" onsubmit={addToNewList}>
		<label class="flex flex-col gap-1.5">
			<span class="text-label-lg">{m.name()}</span>
			<input class="input" required maxlength="200" bind:value={newListName} />
		</label>
	</form>
	{#snippet footer()}
		<button class="btn-ghost" onclick={() => (newListOpen = false)}>{m.cancel()}</button>
		<button class="btn-primary" form="bulk-new-list" disabled={!newListName.trim()}>
			{m.bulk_add_to_list()}
		</button>
	{/snippet}
</Modal>

<Modal
	bind:open={fieldsOpen}
	title={m.bulk_edit_fields()}
	description={m.bulk_fields_text({ count })}
>
	<form id="bulk-fields" class="flex flex-col gap-4" onsubmit={saveFields}>
		<label class="flex flex-col gap-1.5">
			<span class="text-label-lg">{m.col_audience()}</span>
			<select class="input" bind:value={audience}>
				<option value="keep">{m.bulk_keep()}</option>
				<option value="none">{m.bulk_clear()}</option>
				{#each AUDIENCES as a (a)}<option value={a}>{audienceLabel(a)}</option>{/each}
			</select>
		</label>
		<label class="flex flex-col gap-1.5">
			<span class="text-label-lg">{m.col_series()}</span>
			<select class="input" bind:value={seriesChoice}>
				<option value="keep">{m.bulk_keep()}</option>
				<option value="none">{m.bulk_clear()}</option>
				{#each series as s (s.id)}<option value={s.id}>{s.name}</option>{/each}
			</select>
		</label>
		<label class="flex flex-col gap-1.5">
			<span class="text-label-lg">{m.bulk_add_subjects()}</span>
			<input class="input" bind:value={addSubjects} placeholder={m.bulk_subjects_hint()} />
		</label>
		<label class="flex flex-col gap-1.5">
			<span class="text-label-lg">{m.bulk_remove_subjects()}</span>
			<input class="input" bind:value={removeSubjects} placeholder={m.bulk_subjects_hint()} />
		</label>
	</form>
	{#snippet footer()}
		<button class="btn-ghost" onclick={() => (fieldsOpen = false)}>{m.cancel()}</button>
		<button class="btn-primary" form="bulk-fields" disabled={busy}>{m.save()}</button>
	{/snippet}
</Modal>

<Confirm
	bind:open={confirmTrash}
	title={m.move_to_trash()}
	text={m.confirm_bulk_trash({ count })}
	confirmLabel={m.move_to_trash()}
	danger
	onconfirm={async () => {
		await run({ action: 'trash' }, (n) => m.moved_to_trash({ count: n }));
	}}
/>
