<script lang="ts">
	import CircleAlert from '@lucide/svelte/icons/circle-alert';
	import CircleCheck from '@lucide/svelte/icons/circle-check';
	import CircleDashed from '@lucide/svelte/icons/circle-dashed';
	import Download from '@lucide/svelte/icons/download';
	import HardDriveDownload from '@lucide/svelte/icons/hard-drive-download';
	import Send from '@lucide/svelte/icons/send';
	import ShieldCheck from '@lucide/svelte/icons/shield-check';
	import Trash from '@lucide/svelte/icons/trash';
	import { api, client, type Schemas } from '#lib/api/client.ts';
	import Alert from '#lib/components/Alert.svelte';
	import Confirm from '#lib/components/Confirm.svelte';
	import Integrations from '#lib/components/Integrations.svelte';
	import Spinner from '#lib/components/Spinner.svelte';
	import { errorMessage, formatBytes, formatDateTime } from '#lib/i18n.ts';
	import { m } from '#lib/paraglide/messages.js';
	import { session } from '#lib/session.svelte.ts';
	import { toast } from '#lib/toasts.svelte.ts';

	type Backups = Schemas['BackupsOut'];
	type Mail = Schemas['MailOut'];
	type Backup = Schemas['BackupOut'];

	const isAdmin = $derived(!!session.user?.is_instance_admin);
	let data = $state<Backups | null>(null);
	let error = $state('');
	let creating = $state(false);
	let verifying = $state<string | null>(null);
	let deleting = $state<Backup | null>(null);
	let deleteOpen = $state(false);
	let mail = $state<Mail | null>(null);
	let testing = $state(false);

	async function load() {
		try {
			data = await api(client.GET('/api/v1/admin/backups'));
			error = '';
		} catch (e) {
			error = errorMessage(e);
		}
	}

	$effect(() => {
		if (!isAdmin) return;
		void load();
		api(client.GET('/api/v1/admin/mail'))
			.then((r) => (mail = r))
			.catch(() => (mail = null));
	});

	async function testMail() {
		testing = true;
		try {
			const r = await api(client.POST('/api/v1/admin/mail/test'));
			toast(m.mail_test_sent({ email: r.to }));
		} catch (e) {
			toast(errorMessage(e), { tone: 'error', ms: 10000 });
		} finally {
			testing = false;
		}
	}

	async function backupNow() {
		creating = true;
		try {
			await api(client.POST('/api/v1/admin/backups'));
			toast(m.backups_done());
			await load();
		} catch (e) {
			toast(errorMessage(e), { tone: 'error' });
		} finally {
			creating = false;
		}
	}

	async function verify(b: Backup) {
		verifying = b.name;
		try {
			const out = await api(
				client.POST('/api/v1/admin/backups/{name}/verify', { params: { path: { name: b.name } } })
			);
			const v = out.verification;
			if (v?.ok) toast(m.backups_verify_ok());
			else toast(m.backups_verify_bad({ message: v?.message ?? '' }), { tone: 'error' });
			await load();
		} catch (e) {
			toast(errorMessage(e), { tone: 'error' });
		} finally {
			verifying = null;
		}
	}

	async function remove() {
		const b = deleting;
		if (!b) return;
		try {
			await api(
				client.DELETE('/api/v1/admin/backups/{name}', { params: { path: { name: b.name } } })
			);
			await load();
		} catch (e) {
			toast(errorMessage(e), { tone: 'error' });
		}
	}

	function kindLabel(kind: Backup['kind']): string {
		if (kind === 'auto') return m.backups_kind_auto();
		if (kind === 'manual') return m.backups_kind_manual();
		return m.backups_kind_migration();
	}
</script>

<svelte:head><title>{m.nav_admin()} · Polica</title></svelte:head>

<div class="page flex max-w-4xl flex-col gap-8">
	<div>
		<h1 class="text-display-sm text-on-surface md:text-display-lg">{m.nav_admin()}</h1>
		<p class="mt-1 max-w-prose text-body-md text-on-surface-variant">{m.admin_intro()}</p>
	</div>

	{#if !isAdmin}
		<Alert>{m.error_forbidden()}</Alert>
	{:else if error}
		<Alert>{error}</Alert>
	{:else if !data}
		<Spinner />
	{:else}
		{@const s = data.settings}
		<section class="card flex flex-col gap-4 p-5" aria-labelledby="backups">
			<div class="flex flex-wrap items-start gap-3">
				<div class="min-w-0 flex-1">
					<h2 id="backups" class="font-headline text-headline-md">{m.backups_title()}</h2>
					<p class="mt-1 text-body-md text-on-surface-variant">
						{s.include_library ? m.backups_contents_library() : m.backups_contents()}
					</p>
				</div>
				<button
					class="btn-primary"
					onclick={backupNow}
					disabled={creating || !data.available}
					aria-busy={creating}
				>
					<HardDriveDownload size={18} aria-hidden="true" />
					{creating ? m.backups_running() : m.backups_now()}
				</button>
			</div>

			{#if !data.available}
				<Alert>{m.backups_unavailable({ directory: s.directory })}</Alert>
			{/if}
			{#if data.last_error}
				<Alert>
					{m.backups_failed({ when: formatDateTime(data.last_attempt), error: data.last_error })}
				</Alert>
			{/if}

			<ul class="flex flex-col gap-1 text-body-md text-on-surface-variant">
				<li>
					{s.enabled && data.next_run
						? m.backups_schedule({
								time: s.time,
								timezone: s.timezone,
								next: formatDateTime(data.next_run)
							})
						: m.backups_disabled()}
				</li>
				{#if data.last_success}
					<li>{m.backups_last({ when: formatDateTime(data.last_success) })}</li>
				{/if}
				<li>
					{m.backups_keep({
						daily: s.keep_daily,
						weekly: s.keep_weekly,
						monthly: s.keep_monthly
					})}
				</li>
				<li>{m.backups_target({ directory: s.directory })}</li>
			</ul>

			{#if data.items.length === 0}
				<p class="text-body-md text-on-surface-variant">{m.backups_empty()}</p>
			{:else}
				<div class="min-w-0">
					<table class="w-full text-left text-body-md">
						<thead class="text-label-md text-on-surface-variant">
							<tr class="border-b border-outline-variant">
								<th class="py-2 pr-3 font-normal">{m.backups_created()}</th>
								<th class="hidden py-2 pr-3 font-normal sm:table-cell">{m.backups_kind()}</th>
								<th class="hidden py-2 pr-3 text-right font-normal sm:table-cell">
									{m.backups_size()}
								</th>
								<th class="py-2 pr-3 font-normal">{m.backups_state()}</th>
								<th class="py-2"><span class="sr-only">{m.actions()}</span></th>
							</tr>
						</thead>
						<tbody>
							{#each data.items as b (b.name)}
								{@const v = b.verification}
								<tr class="border-b border-outline-variant last:border-0">
									<td class="py-2 pr-3 text-on-surface">
										<span class="whitespace-nowrap">{formatDateTime(b.created_at)}</span>
										<span class="block text-body-sm text-on-surface-variant sm:hidden">
											{kindLabel(b.kind)} ·
											<span class="whitespace-nowrap">{formatBytes(b.size)}</span>
										</span>
									</td>
									<td class="hidden py-2 pr-3 sm:table-cell">{kindLabel(b.kind)}</td>
									<td
										class="hidden py-2 pr-3 text-right whitespace-nowrap tabular-nums sm:table-cell"
									>
										{formatBytes(b.size)}
									</td>
									<td class="py-2 pr-3">
										{#if !v}
											<span class="inline-flex items-center gap-1.5 text-on-surface-variant">
												<CircleDashed size={16} aria-hidden="true" /><span class="max-sm:sr-only">
													{m.backups_unverified()}
												</span>
											</span>
										{:else if v.ok}
											<span
												class="inline-flex items-center gap-1.5 text-on-success-container"
												title={`${formatDateTime(v.checked_at)} · ${v.message}`}
											>
												<CircleCheck size={16} aria-hidden="true" /><span class="max-sm:sr-only">
													{m.backups_verified()}
												</span>
											</span>
										{:else}
											<span
												class="inline-flex items-center gap-1.5 text-error"
												title={`${formatDateTime(v.checked_at)} · ${v.message}`}
											>
												<CircleAlert size={16} aria-hidden="true" /><span class="max-sm:sr-only">
													{m.backups_broken()}
												</span>
											</span>
										{/if}
									</td>
									<td class="py-1">
										<div class="flex justify-end sm:gap-1">
											<a
												class="btn-icon"
												href="/api/v1/admin/backups/{encodeURIComponent(b.name)}"
												download
												title={m.backups_download()}
												aria-label="{m.backups_download()} {b.name}"
											>
												<Download size={18} aria-hidden="true" />
											</a>
											<button
												class="btn-icon"
												onclick={() => verify(b)}
												disabled={verifying !== null}
												aria-busy={verifying === b.name}
												title={m.backups_verify_hint()}
												aria-label="{m.backups_verify()} {b.name}"
											>
												<ShieldCheck
													size={18}
													aria-hidden="true"
													class={verifying === b.name ? 'animate-pulse' : ''}
												/>
											</button>
											<button
												class="btn-icon"
												onclick={() => {
													deleting = b;
													deleteOpen = true;
												}}
												title={m.delete()}
												aria-label="{m.delete()} {b.name}"
											>
												<Trash size={18} aria-hidden="true" />
											</button>
										</div>
									</td>
								</tr>
							{/each}
						</tbody>
					</table>
				</div>
			{/if}

			<details class="rounded-md bg-surface-container-low px-4 py-3 text-body-md">
				<summary class="cursor-pointer text-label-lg text-on-surface">
					{m.backups_restore_title()}
				</summary>
				<ol class="mt-2 list-decimal space-y-1 pl-5 text-on-surface-variant">
					<li>{m.backups_restore_1()}</li>
					<li>{m.backups_restore_2()}</li>
					<li>{m.backups_restore_3()}</li>
					<li>{m.backups_restore_4()}</li>
				</ol>
			</details>
		</section>
	{/if}

	{#if isAdmin}
		<Integrations />
	{/if}

	{#if isAdmin && mail}
		<section class="card flex flex-col gap-4 p-5" aria-labelledby="mail">
			<div class="flex flex-wrap items-start gap-3">
				<div class="min-w-0 flex-1">
					<h2 id="mail" class="font-headline text-headline-md">{m.mail_title()}</h2>
					<p class="mt-1 text-body-md text-on-surface-variant">{m.mail_intro()}</p>
				</div>
				{#if mail.configured}
					<button class="btn-soft" onclick={testMail} disabled={testing} aria-busy={testing}>
						<Send size={18} aria-hidden="true" />{m.mail_test()}
					</button>
				{/if}
			</div>
			{#if mail.configured}
				<dl class="grid grid-cols-[auto_1fr] gap-x-4 gap-y-1 text-body-md">
					<dt class="text-on-surface-variant">{m.mail_server()}</dt>
					<dd class="break-all">
						{mail.host}:{mail.port}
						{mail.port === 465 ? '(TLS)' : mail.starttls ? '(STARTTLS)' : ''}
					</dd>
					<dt class="text-on-surface-variant">{m.mail_sender()}</dt>
					<dd class="break-all">{mail.sender}</dd>
					{#if mail.username}
						<dt class="text-on-surface-variant">{m.mail_username()}</dt>
						<dd class="break-all">
							{mail.username} · {mail.password_set
								? m.mail_password_set()
								: m.mail_password_missing()}
						</dd>
					{/if}
					<dt class="text-on-surface-variant">{m.mail_digest()}</dt>
					<dd>{m.mail_digest_time({ time: mail.notify_time, timezone: mail.timezone })}</dd>
				</dl>
			{:else}
				<Alert tone="info">{m.mail_not_configured()}</Alert>
			{/if}
		</section>
	{/if}
</div>

<Confirm
	bind:open={deleteOpen}
	title={m.backups_delete_title()}
	text={deleting ? m.backups_delete_text({ name: deleting.name }) : ''}
	confirmLabel={m.delete()}
	danger
	onconfirm={remove}
/>
