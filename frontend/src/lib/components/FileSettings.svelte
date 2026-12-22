<script lang="ts">
	import { api, client, type Schemas } from '#lib/api/client.ts';
	import { errorMessage } from '#lib/i18n.ts';
	import { canManage } from '#lib/library.svelte.ts';
	import { getLists, type WorkList } from '#lib/lists.ts';
	import { m } from '#lib/paraglide/messages.js';
	import { toast } from '#lib/toasts.svelte.ts';
	import Alert from './Alert.svelte';

	/** How new files are taken in and how they are named on the disk. */
	let { libraryId }: { libraryId: string } = $props();

	let s = $state<Schemas['FileSettingsOut'] | null>(null);
	let lists = $state<WorkList[]>([]);
	let folder = $state('');
	let name = $state('');
	let error = $state('');
	let busy = $state(false);

	const FIELDS = ['author', 'title', 'year', 'series', 'series_position', 'publisher', 'language'];
	const fields = FIELDS.map((f) => `{${f}}`).join(', ');
	const SAMPLE: Record<string, string> = {
		author: 'Eva Lesná',
		title: 'Hvezdár z prístavu',
		year: '2019',
		series: 'Prístav',
		series_position: '1',
		publisher: 'Vlna',
		language: 'sk'
	};
	const filled = (t: string) => t.replace(/\{(\w+)\}/g, (all, f: string) => SAMPLE[f] ?? all);
	const example = $derived(
		[s?.folder, filled(folder), `${filled(name)}.epub`].filter(Boolean).join('/')
	);

	function show(next: Schemas['FileSettingsOut']) {
		s = next;
		folder = next.folder_template;
		name = next.name_template;
	}
	$effect(() => {
		const id = libraryId;
		Promise.all([
			api(
				client.GET('/api/v1/libraries/{library_id}/file-settings', {
					params: { path: { library_id: id } }
				})
			),
			getLists(id)
		])
			.then(([settings, all]) => {
				show(settings);
				lists = all.filter((l) => !l.personal);
			})
			.catch((e) => (error = errorMessage(e)));
	});

	async function save(body: Schemas['FileSettingsUpdate']) {
		busy = true;
		error = '';
		try {
			show(
				await api(
					client.PATCH('/api/v1/libraries/{library_id}/file-settings', {
						params: { path: { library_id: libraryId } },
						body
					})
				)
			);
			toast(m.saved());
		} catch (e) {
			error = errorMessage(e);
		} finally {
			busy = false;
		}
	}
</script>

<section id="files" class="card scroll-mt-20 p-4 md:p-5" aria-labelledby="files-h">
	<h2 id="files-h" class="mb-4 font-headline text-headline-md">{m.nav_files()}</h2>
	{#if error}<div class="mb-4"><Alert>{error}</Alert></div>{/if}
	{#if s}
		{@const locked = busy || !canManage()}
		<div class="flex flex-col gap-5">
			<label class="flex items-start gap-3">
				<input
					type="checkbox"
					class="mt-1 size-4 accent-primary-deep"
					checked={s.auto_add}
					disabled={locked}
					onchange={(e) => save({ auto_add: e.currentTarget.checked })}
				/>
				<span>
					<span class="block text-label-lg text-on-surface">{m.fileset_auto()}</span>
					<span class="block text-body-sm text-on-surface-variant">{m.fileset_auto_hint()}</span>
				</span>
			</label>
			<div>
				<label class="label" for="fs-list">{m.fileset_list()}</label>
				<select
					id="fs-list"
					class="input max-w-sm"
					value={s.list_id ?? ''}
					disabled={locked}
					onchange={(e) => save({ list_id: e.currentTarget.value || null })}
				>
					<option value="">{m.fileset_list_none()}</option>
					{#each lists as l (l.id)}<option value={l.id}>{l.name}</option>{/each}
				</select>
			</div>
			<details>
				<summary class="cursor-pointer text-label-lg text-on-surface">{m.fileset_names()}</summary>
				<form
					class="mt-3 flex flex-col gap-3"
					onsubmit={(e) => {
						e.preventDefault();
						void save({ folder_template: folder, name_template: name });
					}}
				>
					<div>
						<label class="label" for="fs-folder">{m.fileset_folder()}</label>
						<input
							id="fs-folder"
							class="input font-mono"
							required
							maxlength="200"
							spellcheck="false"
							disabled={locked}
							bind:value={folder}
						/>
					</div>
					<div>
						<label class="label" for="fs-name">{m.fileset_name()}</label>
						<input
							id="fs-name"
							class="input font-mono"
							required
							maxlength="200"
							spellcheck="false"
							disabled={locked}
							bind:value={name}
						/>
					</div>
					<p class="text-body-sm text-on-surface-variant">{m.fileset_fields({ fields })}</p>
					<p class="text-body-md break-words text-on-surface">
						{m.fileset_preview({ path: example })}
					</p>
					{#if canManage()}
						<div class="flex flex-wrap gap-2">
							<button class="btn-primary" disabled={busy}>{m.save()}</button>
							<button
								type="button"
								class="btn-ghost"
								disabled={busy}
								onclick={() => save({ folder_template: null, name_template: null })}
							>
								{m.fileset_default()}
							</button>
						</div>
					{/if}
				</form>
			</details>
			{#if s.dropin}
				<p class="text-body-md text-on-surface-variant">{m.fileset_dropin()}</p>
			{/if}
		</div>
	{/if}
</section>
