<script lang="ts">
	import Plus from '@lucide/svelte/icons/plus';
	import { api, client, type Schemas } from '#lib/api/client.ts';
	import { errorMessage } from '#lib/i18n.ts';
	import type { Note } from '#lib/notes.ts';
	import { m } from '#lib/paraglide/messages.js';
	import type { Person } from '#lib/people.ts';
	import { toast } from '#lib/toasts.svelte.ts';
	import NoteCard from '../NoteCard.svelte';
	import NoteEdit from '../NoteEdit.svelte';

	/** Notes, quotes and highlights of one work. Every member may add personal ones. */
	let {
		libraryId,
		workId,
		notes,
		editions,
		people,
		me,
		onchange
	}: {
		libraryId: string;
		workId: string;
		notes: Note[];
		editions: Schemas['EditionOut'][];
		people: Person[];
		me: Person | null;
		onchange: () => void | Promise<void>;
	} = $props();

	const name = (id: string | null | undefined) =>
		id ? (people.find((p) => p.id === id)?.name ?? null) : null;

	let dialog = $state<{ open: boolean; note: Note | null }>({ open: false, note: null });

	async function remove(n: Note) {
		const path = { library_id: libraryId, entity_id: n.id };
		try {
			await api(
				client.DELETE('/api/v1/libraries/{library_id}/notes/{entity_id}', {
					params: { path, query: { version: n.version } }
				})
			);
			await onchange();
			toast(m.note_deleted(), {
				action: {
					label: m.undo(),
					run: async () => {
						await api(
							client.POST('/api/v1/libraries/{library_id}/notes/{entity_id}/restore', {
								params: { path }
							})
						).catch((e) => toast(errorMessage(e), { tone: 'error' }));
						await onchange();
					}
				}
			});
		} catch (e) {
			toast(errorMessage(e), { tone: 'error' });
		}
	}
</script>

<section class="mt-4" aria-labelledby="notes-h">
	<div class="mb-3 flex min-h-9 flex-wrap items-center justify-end gap-2">
		<!-- the tab names the section -->
		<h2 id="notes-h" class="sr-only">{m.notes()}</h2>
		<button class="btn-ghost min-h-9 px-2" onclick={() => (dialog = { open: true, note: null })}>
			<Plus size={16} aria-hidden="true" />{m.note_add()}
		</button>
	</div>
	{#if notes.length === 0}
		<p class="text-body-md text-on-surface-variant">{m.notes_none()}</p>
	{:else}
		<ul
			class="flex flex-col divide-y divide-outline-variant rounded-lg border border-outline-variant bg-surface"
		>
			{#each notes as n (n.id)}
				<li>
					<NoteCard
						{libraryId}
						note={n}
						personName={name(n.person_id)}
						onedit={() => (dialog = { open: true, note: n })}
						ondelete={() => remove(n)}
					/>
				</li>
			{/each}
		</ul>
	{/if}
</section>

<NoteEdit
	bind:open={dialog.open}
	{libraryId}
	{workId}
	note={dialog.note}
	{editions}
	{people}
	defaultPerson={me?.id}
	onsaved={onchange}
/>
