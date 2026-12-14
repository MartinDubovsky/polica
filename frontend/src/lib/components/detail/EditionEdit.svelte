<script lang="ts">
	import Upload from '@lucide/svelte/icons/upload';
	import { untrack } from 'svelte';
	import { api, client, mediaUrl, type Schemas } from '#lib/api/client.ts';
	import { errorMessage, FORMATS, formatLabel } from '#lib/i18n.ts';
	import { m } from '#lib/paraglide/messages.js';
	import Alert from '../Alert.svelte';
	import Modal from '../Modal.svelte';

	type Edition = Schemas['EditionOut'];

	let {
		open = $bindable(false),
		libraryId,
		workId,
		edition,
		onsaved
	}: {
		open?: boolean;
		libraryId: string;
		workId: string;
		edition: Edition | null; // null = new edition
		onsaved: () => void;
	} = $props();

	let format = $state<(typeof FORMATS)[number]>('print_book');
	let isbn = $state('');
	let publisher = $state('');
	let year = $state('');
	let language = $state('');
	let pages = $state('');
	let binding = $state('');
	let statement = $state('');
	let coverId = $state<string | null>(null);
	let uploading = $state(false);
	let error = $state('');
	let busy = $state(false);

	$effect(() => {
		if (open) untrack(init);
	});

	function init() {
		const e = edition;
		format = (e?.format as (typeof FORMATS)[number]) ?? 'print_book';
		isbn = e?.isbn13 ?? '';
		publisher = e?.publisher ?? '';
		year = e?.published_year?.toString() ?? '';
		language = e?.language ?? '';
		pages = e?.page_count?.toString() ?? '';
		binding = e?.binding ?? '';
		statement = e?.edition_statement ?? '';
		coverId = e?.cover_id ?? null;
		error = '';
	}

	async function upload(e: Event) {
		const file = (e.currentTarget as HTMLInputElement).files?.[0];
		if (!file) return;
		uploading = true;
		error = '';
		try {
			const form = new FormData();
			form.append('file', file);
			const media = await api(
				client.POST('/api/v1/libraries/{library_id}/media', {
					params: { path: { library_id: libraryId }, query: { kind: 'cover' } },
					body: form as never,
					bodySerializer: (b) => b as unknown as FormData
				})
			);
			coverId = media.id;
		} catch (err) {
			error = errorMessage(err);
		} finally {
			uploading = false;
		}
	}

	async function save(e: SubmitEvent) {
		e.preventDefault();
		busy = true;
		error = '';
		const fields = {
			format,
			isbn13: isbn.trim() || null,
			isbn10: null,
			publisher: publisher.trim() || null,
			published_year: year ? Number(year) : null,
			language: language.trim() || null,
			page_count: pages ? Number(pages) : null,
			binding: binding.trim() || null,
			edition_statement: statement.trim() || null,
			cover_id: coverId
		};
		try {
			if (edition) {
				await api(
					client.PATCH('/api/v1/libraries/{library_id}/editions/{entity_id}', {
						params: { path: { library_id: libraryId, entity_id: edition.id } },
						body: { ...fields, version: edition.version }
					})
				);
			} else {
				await api(
					client.POST('/api/v1/libraries/{library_id}/editions', {
						params: { path: { library_id: libraryId } },
						body: { ...fields, work_ids: [workId] }
					})
				);
			}
			open = false;
			onsaved();
		} catch (err) {
			error = errorMessage(err);
		} finally {
			busy = false;
		}
	}
</script>

<Modal bind:open title={edition ? m.edit_edition() : m.add_edition()} wide>
	<form id="edition-edit" class="grid gap-4 sm:grid-cols-[120px_1fr]" onsubmit={save}>
		{#if error}<div class="sm:col-span-2"><Alert>{error}</Alert></div>{/if}
		<div>
			<span class="label">{m.field_cover()}</span>
			{#if coverId}
				<img
					src={mediaUrl(libraryId, coverId, '200')}
					alt=""
					class="aspect-[2/3] w-full rounded-cover object-cover shadow-cover"
				/>
			{:else}
				<div class="aspect-[2/3] w-full rounded-cover bg-primary-tint"></div>
			{/if}
			<label class="btn-outline mt-2 w-full cursor-pointer px-2 text-label-md">
				<Upload size={16} aria-hidden="true" />{uploading ? m.loading() : m.upload()}
				<input type="file" accept="image/*" class="sr-only" onchange={upload} />
			</label>
			{#if coverId}
				<button
					type="button"
					class="btn-ghost mt-1 w-full text-label-md"
					onclick={() => (coverId = null)}
				>
					{m.remove()}
				</button>
			{/if}
		</div>
		<div class="grid gap-4 sm:grid-cols-2">
			<div>
				<label class="label" for="e-format">{m.field_format()}</label>
				<select id="e-format" class="input" bind:value={format}>
					{#each FORMATS as f (f)}<option value={f}>{formatLabel(f)}</option>{/each}
				</select>
			</div>
			<div>
				<label class="label" for="e-isbn">ISBN</label>
				<input id="e-isbn" class="input" inputmode="numeric" maxlength="20" bind:value={isbn} />
			</div>
			<div>
				<label class="label" for="e-pub">{m.field_publisher()}</label>
				<input id="e-pub" class="input" maxlength="300" bind:value={publisher} />
			</div>
			<div>
				<label class="label" for="e-year">{m.field_published_year()}</label>
				<input id="e-year" class="input" type="number" min="-3000" max="2100" bind:value={year} />
			</div>
			<div>
				<label class="label" for="e-lang">{m.field_language()}</label>
				<input id="e-lang" class="input" maxlength="10" bind:value={language} />
			</div>
			<div>
				<label class="label" for="e-pages">{m.field_pages()}</label>
				<input id="e-pages" class="input" type="number" min="1" bind:value={pages} />
			</div>
			<div>
				<label class="label" for="e-binding">{m.field_binding()}</label>
				<input id="e-binding" class="input" maxlength="50" bind:value={binding} />
			</div>
			<div>
				<label class="label" for="e-stmt">{m.field_edition_statement()}</label>
				<input id="e-stmt" class="input" maxlength="200" bind:value={statement} />
			</div>
		</div>
	</form>
	{#snippet footer()}
		<button class="btn-ghost" onclick={() => (open = false)}>{m.cancel()}</button>
		<button class="btn-primary" type="submit" form="edition-edit" disabled={busy || uploading}>
			{m.save()}
		</button>
	{/snippet}
</Modal>
