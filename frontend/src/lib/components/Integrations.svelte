<script lang="ts">
	import CircleAlert from '@lucide/svelte/icons/circle-alert';
	import CircleCheck from '@lucide/svelte/icons/circle-check';
	import PlugZap from '@lucide/svelte/icons/plug-zap';
	import Server from '@lucide/svelte/icons/server';
	import { api, client, type Schemas } from '#lib/api/client.ts';
	import { errorMessage } from '#lib/i18n.ts';
	import { m } from '#lib/paraglide/messages.js';
	import { toast } from '#lib/toasts.svelte.ts';
	import Alert from './Alert.svelte';
	import Spinner from './Spinner.svelte';

	/**
	 * Book catalogues set by the instance administrator: on/off, the Google
	 * Books key (write-only) and the contact sent to Open Library. Settings
	 * given on the server (environment) win and are shown locked.
	 */
	type Setting = Schemas['IntegrationSettingOut'];
	type Provider = Setting['provider'];
	type Check = Schemas['IntegrationCheckOut'];

	let settings = $state<Setting[] | null>(null);
	let error = $state('');
	let busy = $state(false);
	let checking = $state<Provider | null>(null);
	let checks = $state<Partial<Record<Provider, Check>>>({});
	let keyDraft = $state('');
	let contactDraft = $state('');

	const get = (key: string) => settings?.find((s) => s.key === key);
	const PROVIDERS: { id: Provider; name: string; text: () => string }[] = [
		{ id: 'obalky_knih', name: 'Obálky knih', text: m.integration_obalky_text },
		{ id: 'google_books', name: 'Google Books', text: m.integration_google_text },
		{ id: 'open_library', name: 'Open Library', text: m.integration_openlibrary_text }
	];

	async function load() {
		try {
			settings = (await api(client.GET('/api/v1/admin/integrations'))).settings;
			contactDraft = (get('metadata_contact')?.value as string | null) ?? '';
			error = '';
		} catch (e) {
			error = errorMessage(e);
		}
	}
	$effect(() => {
		void load();
	});

	async function save(changes: Record<string, boolean | string | null>, done?: string) {
		busy = true;
		try {
			const res = await api(client.PATCH('/api/v1/admin/integrations', { body: { changes } }));
			settings = res.settings;
			checks = {};
			if (done) toast(done);
			return true;
		} catch (e) {
			toast(errorMessage(e), { tone: 'error' });
			return false;
		} finally {
			busy = false;
		}
	}

	async function check(provider: Provider) {
		checking = provider;
		try {
			checks[provider] = await api(
				client.POST('/api/v1/admin/integrations/{provider}/check', {
					params: { path: { provider } }
				})
			);
		} catch (e) {
			toast(errorMessage(e), { tone: 'error' });
		} finally {
			checking = null;
		}
	}

	const checkText = (c: Check) =>
		!c.ok
			? m.integration_check_failed({ error: c.error ?? '' })
			: c.found
				? m.integration_check_ok()
				: m.integration_check_not_found();
</script>

{#snippet locked()}
	<span class="badge bg-surface-container text-on-surface-variant" title={m.integration_env_hint()}>
		<Server size={13} aria-hidden="true" />{m.integration_env()}
	</span>
{/snippet}

<section class="card flex flex-col gap-4 p-5" aria-labelledby="integrations">
	<div>
		<h2 id="integrations" class="font-headline text-headline-md">{m.integrations_title()}</h2>
		<p class="mt-1 text-body-md text-on-surface-variant">{m.integrations_intro()}</p>
	</div>
	{#if error}
		<Alert>{error}</Alert>
	{:else if !settings}
		<Spinner />
	{:else}
		<ul class="flex flex-col divide-y divide-outline-variant">
			{#each PROVIDERS as p (p.id)}
				{@const enabled = get(`${p.id}_enabled`)}
				<li class="flex flex-col gap-3 py-4 first:pt-0 last:pb-0">
					<div class="flex flex-wrap items-start gap-3">
						<label class="flex min-w-0 flex-1 items-start gap-3">
							<input
								type="checkbox"
								class="mt-1 size-4 accent-primary-deep"
								checked={!!enabled?.value}
								disabled={busy || enabled?.source === 'env'}
								onchange={(e) => save({ [`${p.id}_enabled`]: e.currentTarget.checked })}
							/>
							<span class="min-w-0">
								<span class="block text-label-lg text-on-surface">{p.name}</span>
								<span class="block text-body-sm text-on-surface-variant">{p.text()}</span>
							</span>
						</label>
						{#if enabled?.source === 'env'}{@render locked()}{/if}
						<button
							class="btn-ghost min-h-9 px-3"
							disabled={checking !== null}
							aria-busy={checking === p.id}
							onclick={() => check(p.id)}
						>
							<PlugZap size={16} aria-hidden="true" />{m.integration_check()}
						</button>
					</div>

					{#if checks[p.id]}
						{@const c = checks[p.id]!}
						<p
							class="flex items-start gap-2 text-body-md {c.ok && c.found
								? 'text-on-surface'
								: 'text-error'}"
							role="status"
						>
							{#if c.ok && c.found}<CircleCheck
									size={18}
									class="mt-0.5 shrink-0 text-success"
									aria-hidden="true"
								/>{:else}<CircleAlert size={18} class="mt-0.5 shrink-0" aria-hidden="true" />{/if}
							{checkText(c)}
						</p>
					{/if}

					{#if p.id === 'google_books'}
						{@const key = get('google_books_api_key')}
						<div class="flex max-w-xl flex-col gap-1.5 pl-7">
							<span class="flex flex-wrap items-center gap-2 text-label-md">
								{m.integration_api_key()}
								{#if key?.source === 'env'}{@render locked()}{/if}
							</span>
							{#if key?.unreadable}
								<Alert tone="warning">{m.integration_key_unreadable()}</Alert>
							{/if}
							{#if key?.source !== 'env'}
								<form
									class="flex flex-wrap gap-2"
									onsubmit={async (e) => {
										e.preventDefault();
										if (await save({ google_books_api_key: keyDraft }, m.integration_key_saved()))
											keyDraft = '';
									}}
								>
									<input
										class="input min-w-0 flex-1"
										type="password"
										autocomplete="off"
										spellcheck="false"
										aria-label={m.integration_api_key()}
										placeholder={key?.is_set
											? m.integration_key_set({ hint: key.hint ?? '' })
											: m.integration_key_none()}
										bind:value={keyDraft}
									/>
									<button class="btn-soft" disabled={busy || !keyDraft.trim()}>{m.save()}</button>
									{#if key?.is_set || key?.unreadable}
										<button
											type="button"
											class="btn-ghost text-error"
											disabled={busy}
											onclick={() =>
												save({ google_books_api_key: null }, m.integration_key_removed())}
										>
											{m.delete()}
										</button>
									{/if}
								</form>
							{:else}
								<p class="text-body-md text-on-surface-variant">
									{key.is_set ? m.integration_key_set({ hint: key.hint ?? '' }) : ''}
								</p>
							{/if}
							<p class="text-body-sm text-on-surface-variant">{m.integration_key_hint()}</p>
						</div>
					{:else if p.id === 'open_library'}
						{@const contact = get('metadata_contact')}
						<div class="flex max-w-xl flex-col gap-1.5 pl-7">
							<label class="flex flex-wrap items-center gap-2 text-label-md" for="ol-contact">
								{m.integration_contact()}
								{#if contact?.source === 'env'}{@render locked()}{/if}
							</label>
							<form
								class="flex flex-wrap gap-2"
								onsubmit={(e) => {
									e.preventDefault();
									void save({ metadata_contact: contactDraft.trim() || null }, m.saved());
								}}
							>
								<input
									id="ol-contact"
									class="input min-w-0 flex-1"
									type="text"
									inputmode="email"
									maxlength="200"
									placeholder="kniznica@example.org"
									disabled={contact?.source === 'env'}
									bind:value={contactDraft}
								/>
								{#if contact?.source !== 'env'}
									<button
										class="btn-soft"
										disabled={busy || contactDraft.trim() === (contact?.value ?? '')}
									>
										{m.save()}
									</button>
								{/if}
							</form>
							<p class="text-body-sm text-on-surface-variant">{m.integration_contact_hint()}</p>
						</div>
					{/if}
				</li>
			{/each}
		</ul>
	{/if}
</section>
