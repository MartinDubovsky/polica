<script lang="ts">
	import LoaderCircle from '@lucide/svelte/icons/loader-circle';
	import Upload from '@lucide/svelte/icons/upload';
	import { goto } from '$app/navigation';
	import { api, client, streamed, type Progress, type Schemas } from '#lib/api/client.ts';
	import Alert from '#lib/components/Alert.svelte';
	import ProgressBar from '#lib/components/ProgressBar.svelte';
	import AuthCard from '#lib/components/AuthCard.svelte';
	import { errorMessage } from '#lib/i18n.ts';
	import { m } from '#lib/paraglide/messages.js';

	let name = $state('');
	let error = $state('');
	let busy = $state(false);

	let importFile = $state<File | null>(null);
	let importing = $state(false);
	let imported = $state<Schemas['ImportOut'] | null>(null);
	let progress = $state<Progress | null>(null);

	async function submit(e: SubmitEvent) {
		e.preventDefault();
		busy = true;
		error = '';
		try {
			const lib = await api(client.POST('/api/v1/libraries', { body: { name } }));
			await goto(`/l/${lib.id}`, { replace: true });
		} catch (err) {
			error = errorMessage(err);
		} finally {
			busy = false;
		}
	}

	async function importLibrary(e: SubmitEvent) {
		e.preventDefault();
		if (!importFile) return;
		importing = true;
		error = '';
		try {
			const form = new FormData();
			form.append('file', importFile);
			if (name.trim()) form.append('name', name.trim());
			progress = null;
			const r = await streamed<Schemas['ImportOut']>(
				'/api/v1/libraries/import',
				form,
				(p) => (progress = p)
			);
			if (r.skipped_count || r.skipped_media) imported = r;
			else await goto(`/l/${r.library_id}`, { replace: true });
		} catch (err) {
			error = errorMessage(err);
		} finally {
			importing = false;
			progress = null;
		}
	}
</script>

<svelte:head><title>{m.library_new_title()} · Polica</title></svelte:head>

<AuthCard title={m.library_new_title()} subtitle={m.library_new_subtitle()}>
	{#if imported}
		<div class="flex flex-col gap-4" role="status">
			<p class="text-body-lg">{m.library_import_done({ name: imported.name })}</p>
			{#if imported.skipped_count}
				<Alert tone="warning">{m.library_import_skipped({ count: imported.skipped_count })}</Alert>
			{/if}
			{#if imported.skipped_media}
				<Alert tone="warning">
					{m.library_import_skipped_media({ count: imported.skipped_media })}
				</Alert>
			{/if}
			<a class="btn-primary" href="/l/{imported.library_id}">{m.library_import_open()}</a>
		</div>
	{:else}
		<form class="flex flex-col gap-4" onsubmit={submit}>
			{#if error}<Alert>{error}</Alert>{/if}
			<div>
				<label class="label" for="name">{m.field_library_name()}</label>
				<input
					id="name"
					class="input"
					required
					maxlength="200"
					placeholder={m.library_name_placeholder()}
					bind:value={name}
				/>
			</div>
			<button class="btn-primary mt-2" type="submit" disabled={busy || importing}>
				{m.library_create()}
			</button>
		</form>

		<div class="my-6 flex items-center gap-3 text-label-md text-on-surface-variant">
			<span class="h-px flex-1 bg-outline-variant"></span>{m.or()}<span
				class="h-px flex-1 bg-outline-variant"
			></span>
		</div>

		<form class="flex flex-col gap-3" onsubmit={importLibrary}>
			<h2 class="text-title-md text-on-surface">{m.library_import_title()}</h2>
			<p class="text-body-sm text-on-surface-variant">
				{m.library_import_hint()}
				{m.library_import_name_hint()}
			</p>
			<label class="label mb-0" for="import-file">{m.library_import_file()}</label>
			<input
				id="import-file"
				type="file"
				accept=".zip,application/zip"
				class="text-body-md file:mr-3 file:btn-outline"
				onchange={(e) => (importFile = e.currentTarget.files?.[0] ?? null)}
			/>
			<button class="btn-outline" type="submit" disabled={!importFile || importing || busy}>
				{#if importing}
					<LoaderCircle
						size={16}
						class="animate-spin motion-reduce:animate-none"
						aria-hidden="true"
					/>
					{m.library_import_running()}
				{:else}
					<Upload size={16} aria-hidden="true" />{m.library_import_button()}
				{/if}
			</button>
			{#if importing && progress}
				<ProgressBar
					done={progress.done}
					total={progress.total}
					label={m.library_import_progress()}
				/>
			{/if}
		</form>
	{/if}
</AuthCard>
