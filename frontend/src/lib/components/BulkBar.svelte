<script lang="ts">
	import CheckCheck from '@lucide/svelte/icons/check-check';
	import CloudDownload from '@lucide/svelte/icons/cloud-download';
	import FolderInput from '@lucide/svelte/icons/folder-input';
	import ListMinus from '@lucide/svelte/icons/list-minus';
	import ListPlus from '@lucide/svelte/icons/list-plus';
	import PenLine from '@lucide/svelte/icons/pen-line';
	import Tags from '@lucide/svelte/icons/tags';
	import Trash from '@lucide/svelte/icons/trash';
	import X from '@lucide/svelte/icons/x';
	import { DropdownMenu } from 'bits-ui';
	import { api, client, type Schemas } from '#lib/api/client.ts';
	import { AUDIENCES, audienceLabel, errorMessage, type Genre, genreOptions } from '#lib/i18n.ts';
	import type { WorkList } from '#lib/lists.ts';
	import { rise } from '#lib/motion.ts';
	import { m } from '#lib/paraglide/messages.js';
	import { docked, toast } from '#lib/toasts.svelte.ts';
	import Confirm from './Confirm.svelte';
	import EnrichDialog from './EnrichDialog.svelte';
	import Modal from './Modal.svelte';
	import ShelfSelect from './ShelfSelect.svelte';
	import ValuePicker from './ValuePicker.svelte';

	type Request = Omit<Schemas['BulkRequest'], 'work_ids'>;

	/** Actions for the selected works; each one can be undone from the toast. */
	let {
		libraryId,
		selected,
		lists,
		currentList,
		total,
		onselectall,
		onclear,
		ondone,
		onnewlist
	}: {
		libraryId: string;
		selected: string[];
		lists: WorkList[];
		currentList: WorkList | null;
		/** books matching the filter; "select all" is offered while fewer are selected */
		total: number;
		onselectall: () => void;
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
	let addGenres = $state<string[]>([]);
	let removeGenres = $state<string[]>([]);
	let addSubjects = $state('');
	let removeSubjects = $state('');
	let series = $state<Schemas['SeriesOut'][]>([]);

	async function openFields() {
		audience = 'keep';
		seriesChoice = 'keep';
		addGenres = [];
		removeGenres = [];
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
			add_genres: addGenres as Genre[],
			remove_genres: removeGenres as Genre[],
			add_subjects: split(addSubjects),
			remove_subjects: split(removeSubjects)
		};
		if (audience !== 'keep')
			fields.audience = audience === 'none' ? null : (audience as (typeof AUDIENCES)[number]);
		if (seriesChoice !== 'keep') fields.series_id = seriesChoice === 'none' ? null : seriesChoice;
		if (await run({ action: 'set', fields }, (n) => m.bulk_changed({ count: n })))
			fieldsOpen = false;
	}

	// ---- fill in from Obálky knih (only offered when the server has it set up)
	let enrichEnabled = $state(false);
	let enrichOpen = $state(false);
	let genresOpen = $state(false);
	let enrichIds = $state<string[]>([]);
	$effect(() => {
		api(
			client.GET('/api/v1/libraries/{library_id}/enrich/obalky-knih', {
				params: { path: { library_id: libraryId } }
			})
		)
			.then((s) => (enrichEnabled = s.enabled))
			.catch(() => (enrichEnabled = false));
	});

	let confirmTrash = $state(false);
	const count = $derived(selected.length);
	// pill buttons inside the pill bar: the radii stay concentric
	const action = 'btn-ghost min-h-9 shrink-0 rounded-full px-3 max-sm:min-w-10 max-sm:px-0';
</script>

<!-- Floats above the books (and above the mobile bottom bar), so selecting never moves the page. -->
<div
	class="pointer-events-none fixed inset-x-0 bottom-[calc(5rem+env(safe-area-inset-bottom)+var(--player-h))] z-40 flex justify-center px-3 lg:bottom-[calc(1.5rem+var(--player-h))] lg:left-60 print:hidden"
	transition:rise|global
>
	<div
		use:docked
		class="pointer-events-auto flex max-w-full items-center gap-1 overflow-x-auto rounded-full border border-outline-variant bg-surface p-1.5 shadow-pop [scrollbar-width:none]"
		role="toolbar"
		aria-label={m.bulk_actions()}
	>
		<span
			class="flex min-h-9 shrink-0 items-center rounded-full bg-primary-deep px-3.5 text-label-lg text-on-primary-deep tabular-nums"
			aria-live="polite"
		>
			{m.selected_count({ count })}
		</span>
		{#if total > count}
			<button class={action} disabled={busy} title="Ctrl+A" onclick={onselectall}>
				<CheckCheck size={16} aria-hidden="true" /><span class="max-sm:sr-only">
					{m.select_all()}
				</span>
			</button>
		{/if}
		<button class={action} title="Esc" onclick={onclear}>
			<X size={16} aria-hidden="true" /><span class="max-sm:sr-only">{m.clear_selection()}</span>
		</button>
		<span class="mx-0.5 h-5 w-px shrink-0 bg-outline-variant" aria-hidden="true"></span>
		<button
			class={action}
			disabled={busy}
			onclick={() => {
				shelf = null;
				moveOpen = true;
			}}
		>
			<FolderInput size={16} aria-hidden="true" /><span class="max-sm:sr-only">
				{m.bulk_move()}
			</span>
		</button>
		<DropdownMenu.Root>
			<DropdownMenu.Trigger class={action} disabled={busy}>
				<ListPlus size={16} aria-hidden="true" /><span class="max-sm:sr-only">
					{m.bulk_add_to_list()}
				</span>
			</DropdownMenu.Trigger>
			<DropdownMenu.Portal>
				<DropdownMenu.Content
					class="menu max-h-[min(20rem,var(--bits-floating-available-height,20rem))] overflow-y-auto"
					sideOffset={8}
					side="top"
				>
					{#each lists as l (l.id)}
						<DropdownMenu.Item
							class="menu-item"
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
						class="menu-item"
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
				class={action}
				disabled={busy}
				onclick={() =>
					run({ action: 'remove_from_list', list_id: currentList.id }, (n) =>
						m.bulk_removed_from_list({ count: n, name: currentList.name })
					)}
			>
				<ListMinus size={16} aria-hidden="true" /><span class="max-sm:sr-only">
					{m.bulk_remove_from_list()}
				</span>
			</button>
		{/if}
		<button class={action} disabled={busy} onclick={openFields}>
			<PenLine size={16} aria-hidden="true" /><span class="max-sm:sr-only">
				{m.bulk_edit_fields()}
			</span>
		</button>
		{#if enrichEnabled}
			<button
				class={action}
				disabled={busy}
				onclick={() => {
					enrichIds = [...selected];
					enrichOpen = true;
				}}
			>
				<CloudDownload size={16} aria-hidden="true" /><span class="max-sm:sr-only">
					{m.enrich_obalky()}
				</span>
			</button>
		{/if}
		<button
			class={action}
			disabled={busy}
			onclick={() => {
				enrichIds = [...selected];
				genresOpen = true;
			}}
		>
			<Tags size={16} aria-hidden="true" /><span class="max-sm:sr-only">
				{m.genres_fill()}
			</span>
		</button>
		<button
			class="{action} text-error hover:bg-error-container hover:text-on-error-container"
			disabled={busy}
			onclick={() => (confirmTrash = true)}
		>
			<Trash size={16} aria-hidden="true" /><span class="max-sm:sr-only">{m.move_to_trash()}</span>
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
		{#snippet genrePicker(id: string, label: string, add: boolean)}
			<div class="flex flex-col gap-1.5">
				<label class="text-label-lg" for={id}>{label}</label>
				{#if add}
					<ValuePicker {id} {libraryId} {label} options={genreOptions()} bind:values={addGenres} />
				{:else}
					<ValuePicker
						{id}
						{libraryId}
						{label}
						options={genreOptions()}
						bind:values={removeGenres}
					/>
				{/if}
			</div>
		{/snippet}
		{@render genrePicker('bulk-add-genres', m.bulk_add_genres(), true)}
		{@render genrePicker('bulk-remove-genres', m.bulk_remove_genres(), false)}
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

<EnrichDialog bind:open={enrichOpen} {libraryId} workIds={enrichIds} {ondone} />
<EnrichDialog bind:open={genresOpen} kind="genres" {libraryId} workIds={enrichIds} {ondone} />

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
