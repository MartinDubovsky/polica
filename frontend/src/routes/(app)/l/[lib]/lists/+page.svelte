<script lang="ts">
	import Ellipsis from '@lucide/svelte/icons/ellipsis';
	import ListIcon from '@lucide/svelte/icons/list';
	import Lock from '@lucide/svelte/icons/lock';
	import Plus from '@lucide/svelte/icons/plus';
	import { DropdownMenu } from 'bits-ui';
	import { untrack } from 'svelte';
	import { api, client } from '#lib/api/client.ts';
	import Alert from '#lib/components/Alert.svelte';
	import Confirm from '#lib/components/Confirm.svelte';
	import EmptyState from '#lib/components/EmptyState.svelte';
	import Modal from '#lib/components/Modal.svelte';
	import Spinner from '#lib/components/Spinner.svelte';
	import { books, errorMessage } from '#lib/i18n.ts';
	import { canEdit } from '#lib/library.svelte.ts';
	import { getLists, type WorkList } from '#lib/lists.ts';
	import { m } from '#lib/paraglide/messages.js';
	import { toast } from '#lib/toasts.svelte.ts';
	import type { PageProps } from './$types';

	let { data }: PageProps = $props();
	const lib = $derived(data.library);

	let lists = $state<WorkList[] | null>(null);
	let error = $state('');
	async function load() {
		try {
			lists = await getLists(lib.id);
		} catch (e) {
			error = errorMessage(e);
		}
	}
	$effect(() => {
		void lib.id;
		untrack(load);
	});

	const mayChange = (l: WorkList) => l.personal || canEdit();

	// ---- create / edit
	let editOpen = $state(false);
	let editing = $state<WorkList | null>(null);
	let name = $state('');
	let description = $state('');
	let personal = $state(false);
	let busy = $state(false);

	function openEdit(l: WorkList | null) {
		editing = l;
		name = l?.name ?? '';
		description = l?.description ?? '';
		personal = l ? l.personal : !canEdit();
		editOpen = true;
	}

	async function save(e: SubmitEvent) {
		e.preventDefault();
		busy = true;
		const body = {
			name: name.trim(),
			description: description.trim() || null,
			personal: personal || !canEdit()
		};
		try {
			if (editing) {
				await api(
					client.PATCH('/api/v1/libraries/{library_id}/lists/{entity_id}', {
						params: { path: { library_id: lib.id, entity_id: editing.id } },
						body: { ...body, version: editing.version }
					})
				);
			} else {
				const l = await api(
					client.POST('/api/v1/libraries/{library_id}/lists', {
						params: { path: { library_id: lib.id } },
						body
					})
				);
				toast(m.list_created({ name: l.name }));
			}
			editOpen = false;
			await load();
		} catch (err) {
			toast(errorMessage(err), { tone: 'error' });
		} finally {
			busy = false;
		}
	}

	// ---- delete
	let toDelete = $state<WorkList | null>(null);
	async function remove() {
		const l = toDelete!;
		const path = { library_id: lib.id, entity_id: l.id };
		try {
			await api(
				client.DELETE('/api/v1/libraries/{library_id}/lists/{entity_id}', {
					params: { path, query: { version: l.version } }
				})
			);
			await load();
			toast(m.list_deleted({ name: l.name }), {
				action: {
					label: m.undo(),
					run: async () => {
						await api(
							client.POST('/api/v1/libraries/{library_id}/lists/{entity_id}/restore', {
								params: { path }
							})
						).catch((e) => toast(errorMessage(e), { tone: 'error' }));
						await load();
					}
				}
			});
		} catch (err) {
			toast(errorMessage(err), { tone: 'error' });
		}
	}
</script>

<svelte:head><title>{m.nav_lists()} · {lib.name} · Polica</title></svelte:head>

<div class="page">
	<div class="mb-6 flex flex-wrap items-end justify-between gap-4">
		<div>
			<h1 class="text-display-sm text-on-surface md:text-display-lg">{m.nav_lists()}</h1>
			<p class="mt-1 max-w-prose text-body-md text-on-surface-variant">{m.lists_intro()}</p>
		</div>
		<button class="btn-primary" onclick={() => openEdit(null)}>
			<Plus size={18} aria-hidden="true" />{m.list_new()}
		</button>
	</div>

	{#if error}
		<Alert tone="error">{error}</Alert>
	{:else if lists === null}
		<Spinner />
	{:else if lists.length === 0}
		<EmptyState title={m.lists_empty()} text={m.lists_empty_text()}>
			<button class="btn-outline" onclick={() => openEdit(null)}>{m.list_new()}</button>
		</EmptyState>
	{:else}
		<ul class="grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
			{#each lists as l (l.id)}
				<li
					class="group relative flex items-start gap-3 rounded-lg border border-outline-variant bg-surface p-4 transition-colors duration-150 hover:bg-surface-container-low"
				>
					<span
						class="flex size-10 shrink-0 items-center justify-center rounded-md bg-primary-tint text-on-primary-tint"
						aria-hidden="true"
					>
						<ListIcon size={20} />
					</span>
					<div class="min-w-0 flex-1">
						<a
							href="/l/{lib.id}?list={l.id}&sort=list"
							class="flex items-center gap-1.5 font-headline text-title-lg text-on-surface after:absolute after:inset-0"
						>
							<span class="truncate">{l.name}</span>
							{#if l.personal}<Lock size={14} class="shrink-0" aria-label={m.personal()} />{/if}
						</a>
						<p class="text-body-sm text-on-surface-variant tabular-nums">
							{books(l.work_ids.length)}
						</p>
						{#if l.description}
							<p class="mt-1 line-clamp-2 text-body-md text-on-surface-variant">
								{l.description}
							</p>
						{/if}
					</div>
					{#if mayChange(l)}
						<DropdownMenu.Root>
							<DropdownMenu.Trigger
								class="btn-icon relative z-10 -mt-1 -mr-1"
								aria-label={m.list_options({ name: l.name })}
							>
								<Ellipsis size={20} />
							</DropdownMenu.Trigger>
							<DropdownMenu.Portal>
								<DropdownMenu.Content
									class="z-50 min-w-48 rounded-md border border-outline-variant bg-surface p-1 shadow-pop"
									sideOffset={6}
									align="end"
								>
									<DropdownMenu.Item
										class="cursor-pointer rounded-sm px-3 py-2 text-body-md data-highlighted:bg-surface-container-low"
										onSelect={() => openEdit(l)}
									>
										{m.edit()}
									</DropdownMenu.Item>
									<DropdownMenu.Item
										class="cursor-pointer rounded-sm px-3 py-2 text-body-md text-error data-highlighted:bg-surface-container-low"
										onSelect={() => (toDelete = l)}
									>
										{m.delete()}
									</DropdownMenu.Item>
								</DropdownMenu.Content>
							</DropdownMenu.Portal>
						</DropdownMenu.Root>
					{/if}
				</li>
			{/each}
		</ul>
	{/if}
</div>

<Modal bind:open={editOpen} title={editing ? m.list_edit() : m.list_new()}>
	<form id="list-form" class="flex flex-col gap-4" onsubmit={save}>
		<label class="flex flex-col gap-1.5">
			<span class="text-label-lg">{m.name()}</span>
			<input class="input" required maxlength="200" bind:value={name} />
		</label>
		<label class="flex flex-col gap-1.5">
			<span class="text-label-lg">{m.description()}</span>
			<textarea class="input min-h-20" maxlength="2000" bind:value={description}></textarea>
		</label>
		{#if canEdit()}
			<label class="flex items-start gap-2 text-body-md">
				<input type="checkbox" class="mt-1 size-4 accent-primary-deep" bind:checked={personal} />
				<span>
					{m.list_personal()}
					<span class="block text-body-sm text-on-surface-variant">{m.list_personal_hint()}</span>
				</span>
			</label>
		{/if}
	</form>
	{#snippet footer()}
		<button class="btn-ghost" onclick={() => (editOpen = false)}>{m.cancel()}</button>
		<button class="btn-primary" form="list-form" disabled={busy || !name.trim()}>{m.save()}</button>
	{/snippet}
</Modal>

<Confirm
	bind:open={() => toDelete !== null, (o) => !o && (toDelete = null)}
	title={m.list_delete()}
	text={toDelete ? m.list_delete_text({ name: toDelete.name }) : ''}
	confirmLabel={m.delete()}
	danger
	onconfirm={remove}
/>
