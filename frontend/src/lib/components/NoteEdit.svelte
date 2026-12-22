<script lang="ts">
	import Camera from '@lucide/svelte/icons/camera';
	import LoaderCircle from '@lucide/svelte/icons/loader-circle';
	import ScanText from '@lucide/svelte/icons/scan-text';
	import Trash from '@lucide/svelte/icons/trash';
	import { api, client, mediaUrl, type Schemas } from '#lib/api/client.ts';
	import { errorMessage } from '#lib/i18n.ts';
	import { canEdit } from '#lib/library.svelte.ts';
	import {
		defaultOcrLanguage,
		KINDS,
		kindLabel,
		ocrLanguageLabel,
		ocrLanguages,
		parseTags,
		recognize,
		uploadPage,
		type Attachment,
		type Note,
		type NoteKind,
		type OcrLanguage
	} from '#lib/notes.ts';
	import { m } from '#lib/paraglide/messages.js';
	import type { Person } from '#lib/people.ts';
	import { toast } from '#lib/toasts.svelte.ts';
	import AreaSelect from './AreaSelect.svelte';
	import Modal from './Modal.svelte';

	/**
	 * Add or edit a note, quote or highlight: text, page, who, tags, photos of pages.
	 * A photo of a page can be read with OCR (the marked area or the whole page).
	 */
	let {
		open = $bindable(false),
		libraryId,
		workId,
		note,
		editions = [],
		people = [],
		defaultPerson,
		onsaved
	}: {
		open?: boolean;
		libraryId: string;
		workId: string;
		note: Note | null;
		editions?: Schemas['EditionOut'][];
		people?: Person[];
		defaultPerson?: string | null;
		onsaved: () => void | Promise<void>;
	} = $props();

	let kind = $state<NoteKind>('quote');
	let text = $state('');
	let comment = $state('');
	let page = $state('');
	let personId = $state('');
	let editionId = $state('');
	let tags = $state('');
	let personal = $state(false);
	let attachments = $state<Attachment[]>([]);
	let selected = $state(0);
	let busy = $state(false);
	let uploading = $state(false);
	let reading = $state(false);
	let languages = $state<string[]>([]);
	let language = $state<OcrLanguage | null>(null);
	let fileInput = $state<HTMLInputElement>();

	// only editors write shared notes; everyone may keep personal ones
	const mustBePersonal = $derived(!canEdit());

	$effect(() => {
		if (!open) return;
		const n = note;
		kind = (n?.kind as NoteKind) ?? 'quote';
		text = n?.text ?? '';
		comment = n?.comment ?? '';
		page = n?.page ?? '';
		personId = n?.person_id ?? (n ? '' : (defaultPerson ?? ''));
		editionId = n?.edition_id ?? '';
		tags = (n?.tags ?? []).join(', ');
		personal = n ? Boolean(n.personal) : mustBePersonal;
		attachments = ((n?.attachments ?? []) as Attachment[]).map((a) => ({ ...a }));
		selected = 0;
		ocrLanguages(libraryId).then((l) => {
			languages = l;
			language ??= defaultOcrLanguage(l);
		});
	});

	async function addPhotos(files: FileList | null) {
		if (!files?.length) return;
		uploading = true;
		try {
			for (const file of Array.from(files)) {
				const media = await uploadPage(libraryId, file);
				attachments = [...attachments, { media_id: media.id, crop: null }];
			}
			selected = attachments.length - 1;
		} catch (e) {
			toast(errorMessage(e), { tone: 'error' });
		} finally {
			uploading = false;
			if (fileInput) fileInput.value = '';
		}
	}

	function removePhoto(i: number) {
		attachments = attachments.filter((_, j) => j !== i);
		selected = Math.max(0, Math.min(selected, attachments.length - 1));
	}

	async function readText() {
		const att = attachments[selected];
		if (!att || !language) return;
		reading = true;
		try {
			const found = await recognize(libraryId, att, language);
			if (!found.trim()) toast(m.ocr_nothing(), { tone: 'error' });
			else text = text.trim() ? `${text.trim()}\n\n${found}` : found;
		} catch (e) {
			toast(errorMessage(e), { tone: 'error' });
		} finally {
			reading = false;
		}
	}

	async function save(e: SubmitEvent) {
		e.preventDefault();
		const body = {
			kind,
			text: text.trim(),
			comment: kind === 'note' ? null : comment.trim() || null,
			page: page.trim() || null,
			person_id: personId || null,
			edition_id: editionId || null,
			tags: parseTags(tags),
			attachments,
			personal: mustBePersonal ? true : personal
		};
		busy = true;
		try {
			if (note)
				await api(
					client.PATCH('/api/v1/libraries/{library_id}/notes/{entity_id}', {
						params: { path: { library_id: libraryId, entity_id: note.id } },
						body: { ...body, version: note.version }
					})
				);
			else
				await api(
					client.POST('/api/v1/libraries/{library_id}/notes', {
						params: { path: { library_id: libraryId } },
						body: { ...body, work_id: workId }
					})
				);
			open = false;
			await onsaved();
		} catch (err) {
			toast(errorMessage(err), { tone: 'error' });
		} finally {
			busy = false;
		}
	}

	const editionLabel = (e: Schemas['EditionOut']) =>
		[e.title, e.publisher, e.published_year, e.isbn13].filter(Boolean).join(' · ') ||
		m.entity_edition();
</script>

<Modal bind:open title={note ? m.note_edit() : m.note_add()} wide>
	<form id="note-form" class="flex flex-col gap-5" onsubmit={save}>
		<div class="flex flex-wrap gap-2" role="group" aria-label={m.note_kind()}>
			{#each KINDS as k (k)}
				<button type="button" class="chip" aria-pressed={kind === k} onclick={() => (kind = k)}>
					{kindLabel(k)}
				</button>
			{/each}
		</div>

		<!-- photos of pages -->
		<fieldset class="flex flex-col gap-2">
			<legend class="mb-1 text-label-lg">{m.page_photos()}</legend>
			{#if attachments.length}
				{#if attachments.length > 1}
					<div class="flex flex-wrap gap-2" role="group" aria-label={m.page_photos()}>
						{#each attachments as a, i (a.media_id + i)}
							<button
								type="button"
								class="overflow-hidden rounded-md border-2 {selected === i
									? 'border-primary-deep'
									: 'border-transparent'}"
								aria-pressed={selected === i}
								aria-label={m.page_photo_n({ n: i + 1 })}
								onclick={() => (selected = i)}
							>
								<img src={mediaUrl(libraryId, a.media_id, '400')} alt="" class="h-16 w-auto" />
							</button>
						{/each}
					</div>
				{/if}
				{@const att = attachments[selected]}
				{#if att}
					<AreaSelect {libraryId} mediaId={att.media_id} bind:crop={attachments[selected]!.crop} />
					<div class="flex flex-wrap items-center gap-2">
						{#if languages.length}
							<button
								type="button"
								class="btn-outline min-h-9"
								disabled={reading || !language}
								onclick={readText}
							>
								{#if reading}<LoaderCircle
										size={16}
										class="animate-spin motion-reduce:animate-none"
										aria-hidden="true"
									/>{:else}<ScanText size={16} aria-hidden="true" />{/if}
								{att.crop ? m.ocr_read_area() : m.ocr_read_page()}
							</button>
							<select
								class="input min-h-9 w-auto py-1 text-body-sm"
								aria-label={m.ocr_language()}
								bind:value={language}
							>
								{#each languages as l (l)}<option value={l}>{ocrLanguageLabel(l)}</option>{/each}
							</select>
						{:else}
							<span class="text-body-sm text-on-surface-variant">{m.ocr_unavailable()}</span>
						{/if}
						<button
							type="button"
							class="btn-ghost ml-auto min-h-9 px-2"
							onclick={() => removePhoto(selected)}
						>
							<Trash size={15} aria-hidden="true" />{m.page_photo_remove()}
						</button>
					</div>
				{/if}
			{/if}
			<div>
				<input
					bind:this={fileInput}
					id="page-file"
					type="file"
					accept="image/*"
					capture="environment"
					multiple
					class="sr-only"
					onchange={(e) => addPhotos(e.currentTarget.files)}
				/>
				<label for="page-file" class="btn-ghost min-h-9 cursor-pointer px-2" aria-busy={uploading}>
					{#if uploading}<LoaderCircle
							size={16}
							class="animate-spin motion-reduce:animate-none"
							aria-hidden="true"
						/>{:else}<Camera size={16} aria-hidden="true" />{/if}
					{m.page_photo_add()}
				</label>
			</div>
		</fieldset>

		<label class="flex flex-col gap-1.5">
			<span class="text-label-lg">{m.note_text()}</span>
			<textarea
				class="input min-h-32 {kind === 'note' ? '' : 'font-headline'}"
				maxlength="20000"
				bind:value={text}></textarea>
		</label>
		{#if kind !== 'note'}
			<label class="flex flex-col gap-1.5">
				<span class="text-label-lg">{m.reader_comment()}</span>
				<textarea class="input min-h-16" maxlength="20000" bind:value={comment}></textarea>
			</label>
		{/if}

		<div class="grid gap-4 sm:grid-cols-2">
			<label class="flex flex-col gap-1.5">
				<span class="text-label-lg">{m.note_page()}</span>
				<input class="input" maxlength="20" bind:value={page} />
			</label>
			<label class="flex flex-col gap-1.5">
				<span class="text-label-lg">{m.note_person()}</span>
				<select class="input" bind:value={personId}>
					<option value="">—</option>
					{#each people as p (p.id)}<option value={p.id}>{p.name}</option>{/each}
				</select>
			</label>
			{#if editions.length > 1}
				<label class="flex flex-col gap-1.5 sm:col-span-2">
					<span class="text-label-lg">{m.entity_edition()}</span>
					<select class="input" bind:value={editionId}>
						<option value="">—</option>
						{#each editions as e (e.id)}<option value={e.id}>{editionLabel(e)}</option>{/each}
					</select>
				</label>
			{/if}
			<label class="flex flex-col gap-1.5 sm:col-span-2">
				<span class="text-label-lg">{m.note_tags()}</span>
				<input class="input" bind:value={tags} placeholder={m.note_tags_placeholder()} />
			</label>
		</div>

		<label class="flex items-start gap-2 text-body-lg">
			<input
				type="checkbox"
				class="mt-1 size-4 accent-primary-deep"
				bind:checked={personal}
				disabled={mustBePersonal}
			/>
			<span>
				{m.note_personal()}
				<span class="block text-body-sm text-on-surface-variant">{m.note_personal_hint()}</span>
			</span>
		</label>
	</form>
	{#snippet footer()}
		<button class="btn-ghost" onclick={() => (open = false)}>{m.cancel()}</button>
		<button
			class="btn-primary"
			form="note-form"
			disabled={busy || uploading || (!text.trim() && attachments.length === 0)}
		>
			{m.save()}
		</button>
	{/snippet}
</Modal>
