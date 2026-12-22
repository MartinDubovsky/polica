<script lang="ts">
	import ChevronDown from '@lucide/svelte/icons/chevron-down';
	import Lock from '@lucide/svelte/icons/lock';
	import { DropdownMenu } from 'bits-ui';
	import { untrack } from 'svelte';
	import { api, client, type Schemas } from '#lib/api/client.ts';
	import { treeKey, type Group } from '#lib/filters.ts';
	import { errorMessage } from '#lib/i18n.ts';
	import { canEdit } from '#lib/library.svelte.ts';
	import { m } from '#lib/paraglide/messages.js';
	import { toast } from '#lib/toasts.svelte.ts';
	import Confirm from './Confirm.svelte';
	import Modal from './Modal.svelte';

	type View = Schemas['ViewOut'];
	type Sort = View['sort'];
	export type ViewState = {
		filter: Group;
		sort: Sort;
		descending: boolean;
		mode: 'grid' | 'table';
		columns: string[];
	};

	/**
	 * Saved views as pills above the library: apply, update, delete. Without any
	 * view nothing is shown; `saveCurrent()` opens the dialog for saving one.
	 */
	let {
		libraryId,
		initial,
		current,
		onapply
	}: {
		libraryId: string;
		/** the views loaded with the page, so the row does not appear later */
		initial: View[];
		current: ViewState;
		onapply: (v: View) => void;
	} = $props();

	const sorted = (v: View[]) =>
		[...v].sort((a, b) => a.position - b.position || a.name.localeCompare(b.name));
	let views = $state<View[]>(untrack(() => sorted(initial)));
	$effect(() => {
		views = sorted(initial);
	});

	export function saveCurrent() {
		name = '';
		personal = true;
		saveOpen = true;
	}

	const matches = (v: View) =>
		treeKey(v.filter as Group | null) === treeKey(current.filter) &&
		v.sort === current.sort &&
		v.descending === current.descending &&
		v.mode === current.mode;
	const activeId = $derived(views.find(matches)?.id ?? null);
	const mayChange = (v: View) => v.personal || canEdit();

	const body = () => ({
		filter: current.filter.items.length ? current.filter : null,
		sort: current.sort,
		descending: current.descending,
		mode: current.mode,
		columns: current.columns
	});

	// ---- save
	let saveOpen = $state(false);
	let name = $state('');
	let personal = $state(true);
	let busy = $state(false);

	async function save(e: SubmitEvent) {
		e.preventDefault();
		busy = true;
		try {
			const v = await api(
				client.POST('/api/v1/libraries/{library_id}/views', {
					params: { path: { library_id: libraryId } },
					body: {
						name: name.trim(),
						personal: personal || !canEdit(),
						position: views.length,
						...body()
					}
				})
			);
			views = [...views, v];
			saveOpen = false;
			toast(m.view_saved({ name: v.name }));
		} catch (err) {
			toast(errorMessage(err), { tone: 'error' });
		} finally {
			busy = false;
		}
	}

	async function update(v: View) {
		try {
			const updated = await api(
				client.PATCH('/api/v1/libraries/{library_id}/views/{entity_id}', {
					params: { path: { library_id: libraryId, entity_id: v.id } },
					body: { version: v.version, ...body() }
				})
			);
			views = views.map((x) => (x.id === v.id ? updated : x));
			toast(m.view_updated({ name: v.name }));
		} catch (err) {
			toast(errorMessage(err), { tone: 'error' });
		}
	}

	let toDelete = $state<View | null>(null);
	async function remove() {
		const v = toDelete!;
		try {
			await api(
				client.DELETE('/api/v1/libraries/{library_id}/views/{entity_id}', {
					params: {
						path: { library_id: libraryId, entity_id: v.id },
						query: { version: v.version }
					}
				})
			);
			views = views.filter((x) => x.id !== v.id);
		} catch (err) {
			toast(errorMessage(err), { tone: 'error' });
		}
	}
</script>

{#if views.length}
	<div class="chip-row mb-3" role="group" aria-label={m.views()}>
		{#each views as v (v.id)}
			<div
				class="inline-flex items-stretch min-h-9 overflow-hidden rounded-full border text-label-lg pointer-coarse:min-h-10 transition-colors duration-150 {activeId ===
				v.id
					? 'border-primary-deep bg-primary-deep text-on-primary-deep'
					: 'border-outline-variant bg-surface text-on-surface hover:bg-surface-container-low'}"
			>
				<button
					class="flex items-center gap-1.5 py-1.5 pl-3.5 {mayChange(v) ? 'pr-1.5' : 'pr-3.5'}"
					aria-pressed={activeId === v.id}
					title={v.personal ? m.personal() : undefined}
					onclick={() => onapply(v)}
				>
					{#if v.personal}<Lock size={13} aria-hidden="true" />{/if}
					{v.name}
				</button>
				{#if mayChange(v)}
					<DropdownMenu.Root>
						<DropdownMenu.Trigger
							class="flex items-center pr-2.5 pl-1 opacity-70 hover:opacity-100"
							aria-label={m.view_options({ name: v.name })}
						>
							<ChevronDown size={15} />
						</DropdownMenu.Trigger>
						<DropdownMenu.Portal>
							<DropdownMenu.Content class="menu" sideOffset={6} align="start">
								<DropdownMenu.Item
									class="cursor-pointer rounded-inset px-3 py-2 text-body-md data-highlighted:bg-surface-container-low"
									onSelect={() => update(v)}
								>
									{m.view_update()}
								</DropdownMenu.Item>
								<DropdownMenu.Item
									class="cursor-pointer rounded-inset px-3 py-2 text-body-md text-error data-highlighted:bg-surface-container-low"
									onSelect={() => (toDelete = v)}
								>
									{m.delete()}
								</DropdownMenu.Item>
							</DropdownMenu.Content>
						</DropdownMenu.Portal>
					</DropdownMenu.Root>
				{/if}
			</div>
		{/each}
	</div>
{/if}

<Modal bind:open={saveOpen} title={m.view_save()} description={m.view_save_text()}>
	<form id="view-save" class="flex flex-col gap-4" onsubmit={save}>
		<label class="flex flex-col gap-1.5">
			<span class="text-label-lg">{m.name()}</span>
			<input class="input" required maxlength="200" bind:value={name} />
		</label>
		{#if canEdit()}
			<label class="flex items-center gap-2 text-body-md">
				<input type="checkbox" class="size-4 accent-primary-deep" bind:checked={personal} />
				{m.view_personal()}
			</label>
		{/if}
	</form>
	{#snippet footer()}
		<button class="btn-ghost" onclick={() => (saveOpen = false)}>{m.cancel()}</button>
		<button class="btn-primary" form="view-save" disabled={busy || !name.trim()}>{m.save()}</button>
	{/snippet}
</Modal>

<Confirm
	bind:open={() => toDelete !== null, (o) => !o && (toDelete = null)}
	title={m.view_delete()}
	text={toDelete ? m.view_delete_text({ name: toDelete.name }) : ''}
	confirmLabel={m.delete()}
	danger
	onconfirm={remove}
/>
