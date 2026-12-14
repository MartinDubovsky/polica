<script lang="ts">
	import Laptop from '@lucide/svelte/icons/laptop';
	import { untrack } from 'svelte';
	import { api, client, type Schemas } from '#lib/api/client.ts';
	import Alert from '#lib/components/Alert.svelte';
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
	let profileError = $state('');
	$effect(() => {
		const u = session.user;
		if (!u) return;
		untrack(() => {
			displayName = u.display_name;
			locale = u.locale;
			theme = u.theme as Theme;
			timezone = u.timezone;
		});
	});
	async function saveProfile(e: SubmitEvent) {
		e.preventDefault();
		profileError = '';
		try {
			session.user = await api(
				client.PATCH('/api/v1/auth/me', {
					body: { display_name: displayName, locale: locale as 'sk', theme, timezone }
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
	let passwordError = $state('');
	async function changePassword(e: SubmitEvent) {
		e.preventDefault();
		passwordError = '';
		try {
			await api(
				client.POST('/api/v1/auth/password', {
					body: { current_password: currentPassword, new_password: newPassword }
				})
			);
			currentPassword = newPassword = '';
			toast(m.password_changed());
			await loadSessions();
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

<div class="page flex max-w-3xl flex-col gap-8">
	<h1 class="text-display-sm text-on-surface md:text-display-lg">{m.nav_account()}</h1>

	<section class="card p-5">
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
			<div><button class="btn-primary" type="submit">{m.save()}</button></div>
		</form>
	</section>

	<section class="card p-5">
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
			<div><button class="btn-primary" type="submit">{m.password_change()}</button></div>
		</form>
	</section>

	<section class="card p-5">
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
</div>
