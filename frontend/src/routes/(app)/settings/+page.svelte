<script lang="ts">
	import Copy from '@lucide/svelte/icons/copy';
	import Laptop from '@lucide/svelte/icons/laptop';
	import Unplug from '@lucide/svelte/icons/unplug';
	import { untrack } from 'svelte';
	import { api, client, type Schemas } from '#lib/api/client.ts';
	import PageHead from '#lib/components/PageHead.svelte';
	import Alert from '#lib/components/Alert.svelte';
	import Confirm from '#lib/components/Confirm.svelte';
	import { errorMessage, formatDateTime } from '#lib/i18n.ts';
	import { m } from '#lib/paraglide/messages.js';
	import { applyLocale, applyTheme, session, type Theme } from '#lib/session.svelte.ts';
	import { toast } from '#lib/toasts.svelte.ts';

	const user = $derived(session.user!);
	const LANGUAGES = [
		['sk', 'Slovenčina'],
		['en', 'English'],
		['de', 'Deutsch'],
		['es', 'Español']
	] as const;
	const THEMES = [
		['system', m.theme_system],
		['light', m.theme_light],
		['dark', m.theme_dark]
	] as const;
	const zones = Intl.supportedValuesOf('timeZone');

	// ---------------------------------------------------------------- profile
	let displayName = $state('');
	let locale = $state('sk');
	let theme = $state<Theme>('system');
	let timezone = $state('');
	let emailNotifications = $state(true);
	let mailAvailable = $state(true);
	$effect(() => {
		api(client.GET('/api/v1/notifications'))
			.then((r) => (mailAvailable = r.email))
			.catch(() => {});
	});
	let profileError = $state('');
	$effect(() => {
		const u = session.user;
		if (!u) return;
		untrack(() => {
			displayName = u.display_name;
			locale = u.locale;
			theme = u.theme as Theme;
			timezone = u.timezone;
			emailNotifications = u.email_notifications;
		});
	});
	async function saveProfile(e: SubmitEvent) {
		e.preventDefault();
		profileError = '';
		try {
			session.user = await api(
				client.PATCH('/api/v1/auth/me', {
					body: {
						display_name: displayName,
						locale: locale as 'sk',
						theme,
						timezone,
						email_notifications: emailNotifications
					}
				})
			);
			applyTheme(theme);
			toast(m.saved());
			applyLocale(locale); // reloads the page when the language changed
		} catch (err) {
			profileError = errorMessage(err);
		}
	}

	// ---------------------------------------------------------------- password
	let currentPassword = $state('');
	let newPassword = $state('');
	let disconnectAll = $state(false);
	let passwordError = $state('');
	async function changePassword(e: SubmitEvent) {
		e.preventDefault();
		passwordError = '';
		try {
			await api(
				client.POST('/api/v1/auth/password', {
					body: {
						current_password: currentPassword,
						new_password: newPassword,
						disconnect: disconnectAll
					}
				})
			);
			currentPassword = newPassword = '';
			disconnectAll = false;
			toast(m.password_changed());
			await Promise.all([loadSessions(), loadConnections()]);
		} catch (err) {
			passwordError = errorMessage(err);
		}
	}

	// ---------------------------------------------------------------- sessions
	let sessions = $state<Schemas['SessionInfo'][]>([]);
	async function loadSessions() {
		try {
			sessions = await api(client.GET('/api/v1/auth/sessions'));
		} catch (e) {
			toast(errorMessage(e), { tone: 'error' });
		}
	}
	$effect(() => {
		untrack(loadSessions);
	});
	async function endSession(id: string) {
		try {
			await api(
				client.DELETE('/api/v1/auth/sessions/{session_id}', {
					params: { path: { session_id: id } }
				})
			);
			await loadSessions();
		} catch (e) {
			toast(errorMessage(e), { tone: 'error' });
		}
	}
	async function endOthers() {
		try {
			await api(client.POST('/api/v1/auth/sessions/end-others'));
			toast(m.sessions_ended());
			await loadSessions();
		} catch (e) {
			toast(errorMessage(e), { tone: 'error' });
		}
	}

	// ---------------------------------------------------------------- Claude (MCP)
	let mcp = $state<Schemas['McpInfo'] | null>(null);
	let connections = $state<Schemas['Connection'][]>([]);
	async function loadConnections() {
		try {
			connections = await api(client.GET('/api/v1/mcp/connections'));
		} catch (e) {
			toast(errorMessage(e), { tone: 'error' });
		}
	}
	$effect(() => {
		api(client.GET('/api/v1/mcp/info'))
			.then((r) => (mcp = r))
			.catch(() => {});
		untrack(loadConnections);
	});
	async function copyUrl() {
		try {
			await navigator.clipboard.writeText(mcp?.url ?? '');
			toast(m.copied());
		} catch {
			toast(m.copy_failed(), { tone: 'error' });
		}
	}
	let disconnecting = $state<Schemas['Connection'] | null>(null);
	let disconnectOpen = $state(false);
	async function disconnect() {
		if (!disconnecting) return;
		try {
			await api(
				client.DELETE('/api/v1/mcp/connections/{grant_id}', {
					params: { path: { grant_id: disconnecting.id } }
				})
			);
			toast(m.mcp_disconnected());
			disconnectOpen = false;
			await loadConnections();
		} catch (e) {
			toast(errorMessage(e), { tone: 'error' });
		}
	}
	const scopeLabel = (s: string) => (s === 'library:propose' ? m.scope_propose() : m.scope_read());

	/** A short readable device name from the user agent. */
	function device(ua: string | null | undefined): string {
		if (!ua) return m.device_unknown();
		const browser = /Edg\//.test(ua)
			? 'Edge'
			: /Firefox\//.test(ua)
				? 'Firefox'
				: /Chrome\//.test(ua)
					? 'Chrome'
					: /Safari\//.test(ua)
						? 'Safari'
						: '';
		const os = /Android/.test(ua)
			? 'Android'
			: /iPhone|iPad/.test(ua)
				? 'iOS'
				: /Windows/.test(ua)
					? 'Windows'
					: /Mac OS/.test(ua)
						? 'macOS'
						: /Linux/.test(ua)
							? 'Linux'
							: '';
		return [browser, os].filter(Boolean).join(' · ') || m.device_unknown();
	}
</script>

<svelte:head><title>{m.nav_account()} · Polica</title></svelte:head>

<div class="page flex max-w-3xl flex-col gap-5">
	<PageHead title={m.nav_account()} />

	<section class="card p-4 md:p-5">
		<h2 class="mb-4 font-headline text-headline-md">{m.profile()}</h2>
		<form class="flex flex-col gap-4" onsubmit={saveProfile}>
			{#if profileError}<Alert>{profileError}</Alert>{/if}
			<div>
				<label class="label" for="name">{m.field_display_name()}</label>
				<input id="name" class="input" required maxlength="200" bind:value={displayName} />
			</div>
			<div>
				<span class="label">{m.field_email()}</span>
				<p class="text-body-lg text-on-surface-variant">{user.email}</p>
			</div>
			<div class="grid gap-4 sm:grid-cols-2">
				<div>
					<label class="label" for="locale">{m.field_language()}</label>
					<select id="locale" class="input" bind:value={locale}>
						{#each LANGUAGES as [code, label] (code)}<option value={code} lang={code}>
								{label}
							</option>{/each}
					</select>
				</div>
				<div>
					<label class="label" for="tz">{m.field_timezone()}</label>
					<select id="tz" class="input" bind:value={timezone}>
						{#each zones as z (z)}<option value={z}>{z.replaceAll('_', ' ')}</option>{/each}
					</select>
				</div>
			</div>
			<fieldset>
				<legend class="label">{m.field_theme()}</legend>
				<div class="flex flex-wrap gap-2">
					{#each THEMES as [value, label] (value)}
						<label class="chip min-h-10 cursor-pointer px-4 has-checked:bg-primary-tint">
							<input
								class="sr-only"
								type="radio"
								name="theme"
								{value}
								bind:group={theme}
							/>{label()}
						</label>
					{/each}
				</div>
			</fieldset>
			<label class="flex items-start gap-3 text-body-md">
				<input
					type="checkbox"
					class="mt-1 size-4 accent-primary-deep"
					bind:checked={emailNotifications}
				/>
				<span>
					<span class="block text-on-surface">{m.email_notifications()}</span>
					<span class="block text-body-sm text-on-surface-variant">
						{mailAvailable ? m.email_notifications_hint() : m.email_notifications_off()}
					</span>
				</span>
			</label>
			<div><button class="btn-primary" type="submit">{m.save()}</button></div>
		</form>
	</section>

	<section class="card p-4 md:p-5">
		<h2 class="mb-4 font-headline text-headline-md">{m.password_change()}</h2>
		<form class="flex flex-col gap-4" onsubmit={changePassword}>
			{#if passwordError}<Alert>{passwordError}</Alert>{/if}
			<div>
				<label class="label" for="cur">{m.field_current_password()}</label>
				<input
					id="cur"
					class="input"
					type="password"
					autocomplete="current-password"
					required
					bind:value={currentPassword}
				/>
			</div>
			<div>
				<label class="label" for="new">{m.field_changed_password()}</label>
				<input
					id="new"
					class="input"
					type="password"
					autocomplete="new-password"
					required
					minlength="10"
					maxlength="256"
					bind:value={newPassword}
				/>
				<p class="mt-1 text-body-sm text-on-surface-variant">{m.password_hint()}</p>
			</div>
			<label class="flex min-h-11 items-center gap-3">
				<input type="checkbox" class="size-4 accent-primary-deep" bind:checked={disconnectAll} />
				<span>{m.password_disconnect()}</span>
			</label>
			<div><button class="btn-primary" type="submit">{m.password_change()}</button></div>
		</form>
	</section>

	<section class="card p-4 md:p-5">
		<div class="mb-4 flex items-center gap-3">
			<h2 class="flex-1 font-headline text-headline-md">{m.sessions()}</h2>
			{#if sessions.length > 1}<button class="btn-outline" onclick={endOthers}>
					{m.sessions_end_others()}
				</button>{/if}
		</div>
		<ul class="divide-y divide-outline-variant">
			{#each sessions as s (s.id)}
				<li class="flex items-center gap-3 py-3">
					<Laptop size={20} class="shrink-0 text-on-surface-variant" aria-hidden="true" />
					<div class="min-w-0 flex-1">
						<div class="text-body-lg text-on-surface">
							{device(s.user_agent)}{#if s.current}<span
									class="badge ml-2 bg-success-container text-on-success-container"
								>
									{m.session_current()}
								</span>{/if}
						</div>
						<div class="text-body-sm text-on-surface-variant">
							{m.session_last_seen({ date: formatDateTime(s.last_seen_at) })}
						</div>
					</div>
					{#if !s.current}<button
							class="btn-ghost min-h-8 px-2 text-label-md"
							onclick={() => endSession(s.id)}
						>
							{m.session_end()}
						</button>{/if}
				</li>
			{/each}
		</ul>
	</section>

	<section id="claude" class="card scroll-mt-20 p-4 md:p-5">
		<h2 class="mb-2 font-headline text-headline-md">{m.mcp_title()}</h2>
		{#if mcp && !mcp.enabled}
			<Alert tone="info">{m.mcp_disabled()}</Alert>
		{:else if mcp}
			<p class="mb-4 text-body-md text-on-surface-variant">{m.mcp_text()}</p>
			<label class="label" for="mcp-url">{m.mcp_url()}</label>
			<div class="flex gap-2">
				<input id="mcp-url" class="input font-mono" readonly value={mcp.url} />
				<button class="btn-outline shrink-0" onclick={copyUrl}>
					<Copy size={18} aria-hidden="true" />{m.copy()}
				</button>
			</div>
		{/if}
		<h3 class="mt-6 mb-2 text-title-md text-on-surface">{m.mcp_connections()}</h3>
		{#if connections.length === 0}
			<p class="text-body-md text-on-surface-variant">{m.mcp_no_connections()}</p>
		{:else}
			<ul class="divide-y divide-outline-variant">
				{#each connections as c (c.id)}
					<li class="flex items-center gap-3 py-3">
						<div class="min-w-0 flex-1">
							<div class="flex flex-wrap items-center gap-2 text-body-lg text-on-surface">
								{c.client_name || m.consent_unknown_client()}
								<span class="text-on-surface-variant">· {c.library_name}</span>
								{#each c.scopes as s (s)}<span class="badge bg-surface-container text-on-surface">
										{scopeLabel(s)}
									</span>{/each}
							</div>
							<div class="text-body-sm text-on-surface-variant">
								{m.mcp_connected_on({ date: formatDateTime(c.created_at) })} ·
								{c.last_used_at
									? m.mcp_last_used({ date: formatDateTime(c.last_used_at) })
									: m.mcp_never_used()}
							</div>
						</div>
						<button
							class="btn-ghost min-h-8 px-2 text-label-md"
							onclick={() => {
								disconnecting = c;
								disconnectOpen = true;
							}}
						>
							<Unplug size={16} aria-hidden="true" />{m.mcp_disconnect()}
						</button>
					</li>
				{/each}
			</ul>
		{/if}
	</section>
</div>

<Confirm
	bind:open={disconnectOpen}
	title={m.mcp_disconnect_title()}
	text={disconnecting
		? m.mcp_disconnect_text({
				client: disconnecting.client_name || m.consent_unknown_client(),
				library: disconnecting.library_name
			})
		: ''}
	confirmLabel={m.mcp_disconnect()}
	danger
	onconfirm={disconnect}
/>
