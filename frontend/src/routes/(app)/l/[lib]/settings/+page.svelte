<script lang="ts">
	import CloudDownload from '@lucide/svelte/icons/cloud-download';
	import Tags from '@lucide/svelte/icons/tags';
	import Copy from '@lucide/svelte/icons/copy';
	import Download from '@lucide/svelte/icons/download';
	import FileSpreadsheet from '@lucide/svelte/icons/file-spreadsheet';
	import Pencil from '@lucide/svelte/icons/pencil';
	import Plus from '@lucide/svelte/icons/plus';
	import Trash from '@lucide/svelte/icons/trash';
	import { untrack } from 'svelte';
	import { goto, invalidate } from '$app/navigation';
	import { api, client, type Schemas } from '#lib/api/client.ts';
	import PageHead from '#lib/components/PageHead.svelte';
	import Alert from '#lib/components/Alert.svelte';
	import Confirm from '#lib/components/Confirm.svelte';
	import FileSettings from '#lib/components/FileSettings.svelte';
	import EnrichDialog from '#lib/components/EnrichDialog.svelte';
	import Modal from '#lib/components/Modal.svelte';
	import { atLeast, errorMessage, formatDate, ROLES, roleHelp, roleLabel } from '#lib/i18n.ts';
	import { current, canEdit, canManage, LAST_LIBRARY_KEY } from '#lib/library.svelte.ts';
	import { m } from '#lib/paraglide/messages.js';
	import { session } from '#lib/session.svelte.ts';
	import { toast } from '#lib/toasts.svelte.ts';
	import type { PageProps } from './$types';

	let { data }: PageProps = $props();
	const lib = $derived(data.library);
	const path = $derived({ library_id: lib.id });
	const myRole = $derived(lib.role);
	const isOwner = $derived(myRole === 'owner');

	let members = $state<Schemas['MemberOut'][]>([]);
	let invites = $state<Schemas['InviteOut'][]>([]);
	let people = $state<Schemas['PersonOut'][]>([]);
	let error = $state('');

	async function load() {
		try {
			const [ms, ps] = await Promise.all([
				api(client.GET('/api/v1/libraries/{library_id}/members', { params: { path } })),
				api(
					client.GET('/api/v1/libraries/{library_id}/people', {
						params: { path, query: { limit: 500 } }
					})
				)
			]);
			members = ms;
			people = ps.items;
			invites = canManage()
				? await api(client.GET('/api/v1/libraries/{library_id}/invites', { params: { path } }))
				: [];
		} catch (e) {
			error = errorMessage(e);
		}
	}
	$effect(() => {
		void lib.id;
		untrack(load);
	});

	// filling in books from Obálky knih (editors, when the server has it set up)
	let enrich = $state<Schemas['EnrichStatus'] | null>(null);
	let enrichOpen = $state(false);
	let genresOpen = $state(false);
	const loadEnrich = () =>
		api(client.GET('/api/v1/libraries/{library_id}/enrich/obalky-knih', { params: { path } }))
			.then((s) => (enrich = s))
			.catch(() => (enrich = null));
	$effect(() => {
		void lib.id;
		if (canEdit()) untrack(loadEnrich);
	});

	async function run(action: () => Promise<unknown>, done?: string) {
		try {
			await action();
			if (done) toast(done);
			return true;
		} catch (e) {
			toast(errorMessage(e), { tone: 'error' });
			return false;
		}
	}

	// ---------------------------------------------------------------- general
	let name = $state('');
	let description = $state('');
	$effect(() => {
		name = lib.name;
		description = lib.description ?? '';
	});
	async function saveGeneral(e: SubmitEvent) {
		e.preventDefault();
		const ok = await run(
			() =>
				api(
					client.PATCH('/api/v1/libraries/{library_id}', {
						params: { path },
						body: { name, description: description || null }
					})
				),
			m.saved()
		);
		if (ok) await Promise.all([invalidate('app:library'), invalidate('app:libraries')]);
	}

	// ---------------------------------------------------------------- members
	/** Owners manage everyone, managers manage editors and viewers (as on the server). */
	const canManageRole = (role: string) =>
		isOwner || (myRole === 'manager' && !atLeast(role, 'manager'));
	const assignable = $derived(ROLES.filter((r) => r !== 'owner' && canManageRole(r)));

	async function setRole(member: Schemas['MemberOut'], role: string) {
		if (
			await run(
				() =>
					api(
						client.PUT('/api/v1/libraries/{library_id}/members/{user_id}/role', {
							params: { path: { ...path, user_id: member.user_id } },
							body: { role: role as Schemas['Role'] }
						})
					),
				m.saved()
			)
		)
			await load();
	}

	let removing = $state<Schemas['MemberOut'] | null>(null);
	let removeOpen = $state(false);
	async function removeMember() {
		const member = removing!;
		const self = member.user_id === session.user?.id;
		const ok = await run(() =>
			api(
				client.DELETE('/api/v1/libraries/{library_id}/members/{user_id}', {
					params: { path: { ...path, user_id: member.user_id } }
				})
			)
		);
		if (!ok) return;
		if (self) {
			localStorage.removeItem(LAST_LIBRARY_KEY);
			current.library = null;
			await invalidate('app:libraries');
			await goto('/', { replace: true });
		} else await load();
	}

	let transferTo = $state<Schemas['MemberOut'] | null>(null);
	let transferOpen = $state(false);
	async function transfer() {
		const ok = await run(
			() =>
				api(
					client.POST('/api/v1/libraries/{library_id}/transfer-ownership', {
						params: { path },
						body: { user_id: transferTo!.user_id }
					})
				),
			m.ownership_transferred()
		);
		if (ok) await Promise.all([invalidate('app:library'), load()]);
	}

	// ---------------------------------------------------------------- invites
	let inviteOpen = $state(false);
	let inviteRole = $state<Schemas['Role']>('viewer');
	let inviteEmail = $state('');
	let inviteDays = $state(14);
	let inviteUrl = $state('');
	let inviteEmailed = $state('');
	let inviteError = $state('');
	function openInvite() {
		inviteRole = 'viewer';
		inviteEmail = '';
		inviteDays = 14;
		inviteUrl = '';
		inviteEmailed = '';
		inviteError = '';
		inviteOpen = true;
	}
	async function createInvite(e: SubmitEvent) {
		e.preventDefault();
		inviteError = '';
		try {
			const inv = await api(
				client.POST('/api/v1/libraries/{library_id}/invites', {
					params: { path },
					body: { role: inviteRole, email: inviteEmail.trim() || null, days: inviteDays }
				})
			);
			inviteUrl = inv.url;
			inviteEmailed = inv.emailed && inv.email ? inv.email : '';
			await load();
		} catch (err) {
			inviteError = errorMessage(err);
		}
	}
	async function copy(text: string) {
		try {
			await navigator.clipboard.writeText(text);
			toast(m.copied());
		} catch {
			toast(m.copy_failed(), { tone: 'error' });
		}
	}
	async function revokeInvite(id: string) {
		if (
			await run(
				() =>
					api(
						client.DELETE('/api/v1/libraries/{library_id}/invites/{invite_id}', {
							params: { path: { ...path, invite_id: id } }
						})
					),
				m.invite_revoked()
			)
		)
			await load();
	}

	// ---------------------------------------------------------------- people
	type Person = Schemas['PersonOut'];
	let personOpen = $state(false);
	let editing = $state<Person | null>(null);
	let pName = $state('');
	let pKind = $state<'household' | 'contact'>('household');
	let pEmail = $state('');
	let pPhone = $state('');
	let pNote = $state('');
	let pError = $state('');
	function openPerson(p: Person | null) {
		editing = p;
		pName = p?.name ?? '';
		pKind = (p?.kind as 'household' | 'contact' | undefined) ?? 'household';
		pEmail = p?.email ?? '';
		pPhone = p?.phone ?? '';
		pNote = p?.note ?? '';
		pError = '';
		personOpen = true;
	}
	async function savePerson(e: SubmitEvent) {
		e.preventDefault();
		pError = '';
		const body = {
			name: pName,
			kind: pKind,
			email: pEmail.trim() || null,
			phone: pPhone.trim() || null,
			note: pNote.trim() || null
		};
		try {
			if (editing) {
				await api(
					client.PATCH('/api/v1/libraries/{library_id}/people/{entity_id}', {
						params: { path: { ...path, entity_id: editing.id } },
						body: { ...body, version: editing.version }
					})
				);
			} else {
				await api(client.POST('/api/v1/libraries/{library_id}/people', { params: { path }, body }));
			}
			personOpen = false;
			toast(m.saved());
			await load();
		} catch (err) {
			pError = errorMessage(err);
		}
	}
	async function deletePerson(p: Person) {
		if (
			await run(
				() =>
					api(
						client.DELETE('/api/v1/libraries/{library_id}/people/{entity_id}', {
							params: { path: { ...path, entity_id: p.id }, query: { version: p.version } }
						})
					),
				m.moved_to_trash({ count: 1 })
			)
		)
			await load();
	}
	const household = $derived(people.filter((p) => p.kind === 'household'));
	const contacts = $derived(people.filter((p) => p.kind !== 'household'));

	// ---------------------------------------------------------------- delete
	let withFiles = $state(false);
	let deleteOpen = $state(false);
	async function deleteLibrary() {
		const ok = await run(
			() => api(client.DELETE('/api/v1/libraries/{library_id}', { params: { path } })),
			m.library_deleted()
		);
		if (!ok) return;
		localStorage.removeItem(LAST_LIBRARY_KEY);
		current.library = null;
		await invalidate('app:libraries');
		await goto('/', { replace: true });
	}
	const me = $derived(members.find((x) => x.user_id === session.user?.id));
</script>

<svelte:head><title>{m.nav_library_settings()} · Polica</title></svelte:head>

{#snippet personRow(p: Person)}
	<li class="flex items-center gap-3 px-4 py-3">
		<div class="min-w-0 flex-1">
			<div class="text-body-lg text-on-surface">{p.name}</div>
			{#if p.email || p.phone || p.note}
				<div class="truncate text-body-sm text-on-surface-variant">
					{[p.email, p.phone, p.note].filter(Boolean).join(' · ')}
				</div>
			{/if}
		</div>
		{#if canManage()}
			<button class="btn-icon size-8" aria-label={m.edit()} onclick={() => openPerson(p)}>
				<Pencil size={15} />
			</button>
			<button class="btn-icon size-8" aria-label={m.remove()} onclick={() => deletePerson(p)}>
				<Trash size={15} />
			</button>
		{/if}
	</li>
{/snippet}

<div class="page flex max-w-3xl flex-col gap-5">
	<PageHead title={m.nav_library_settings()} />
	{#if error}<Alert>{error}</Alert>{/if}

	<section class="card p-4 md:p-5">
		<h2 class="mb-4 font-headline text-headline-md">{m.settings_general()}</h2>
		<form class="flex flex-col gap-4" onsubmit={saveGeneral}>
			<div>
				<label class="label" for="lib-name">{m.field_library_name()}</label>
				<input
					id="lib-name"
					class="input"
					required
					maxlength="200"
					bind:value={name}
					disabled={!canManage()}
				/>
			</div>
			<div>
				<label class="label" for="lib-desc">{m.field_description()}</label>
				<textarea
					id="lib-desc"
					class="input min-h-20"
					maxlength="5000"
					bind:value={description}
					disabled={!canManage()}></textarea>
			</div>
			{#if canManage()}<div><button class="btn-primary" type="submit">{m.save()}</button></div>{/if}
		</form>
	</section>

	<section class="card p-4 md:p-5">
		<h2 class="mb-1 font-headline text-headline-md">{m.members()}</h2>
		<p class="mb-4 text-body-md text-on-surface-variant">{m.members_intro()}</p>
		<ul class="divide-y divide-outline-variant">
			{#each members as member (member.user_id)}
				{@const self = member.user_id === session.user?.id}
				<li class="flex flex-wrap items-center gap-3 py-3">
					<div class="min-w-0 flex-1">
						<div class="text-body-lg text-on-surface">
							{member.display_name}{#if self}<span class="text-on-surface-variant">
									({m.you()})
								</span>{/if}
						</div>
						<div class="truncate text-body-sm text-on-surface-variant">{member.email}</div>
					</div>
					{#if !self && member.role !== 'owner' && canManageRole(member.role)}
						<select
							class="rounded-md border border-outline-variant bg-surface px-2 py-1 text-body-sm"
							aria-label={m.field_role()}
							value={member.role}
							onchange={(e) => setRole(member, e.currentTarget.value)}
						>
							{#each assignable as r (r)}<option value={r}>{roleLabel(r)}</option>{/each}
						</select>
						{#if isOwner}
							<button
								class="btn-ghost min-h-8 px-2 text-label-md"
								onclick={() => ((transferTo = member), (transferOpen = true))}
							>
								{m.make_owner()}
							</button>
						{/if}
						<button
							class="btn-icon size-8"
							aria-label={m.remove_member()}
							onclick={() => ((removing = member), (removeOpen = true))}
						>
							<Trash size={15} />
						</button>
					{:else}
						<span class="badge bg-primary-tint text-on-primary-tint">{roleLabel(member.role)}</span>
					{/if}
				</li>
			{/each}
		</ul>
	</section>

	{#if canManage()}
		<section class="card p-4 md:p-5">
			<div class="mb-4 flex items-center gap-3">
				<h2 class="flex-1 font-headline text-headline-md">{m.invites()}</h2>
				<button class="btn-soft" onclick={openInvite}>
					<Plus size={16} aria-hidden="true" />{m.invite_create()}
				</button>
			</div>
			{#if invites.length === 0}
				<p class="text-body-md text-on-surface-variant">{m.invites_none()}</p>
			{:else}
				<ul class="divide-y divide-outline-variant">
					{#each invites as inv (inv.id)}
						<li class="flex items-center gap-3 py-3">
							<div class="min-w-0 flex-1">
								<div class="text-body-lg text-on-surface">
									{roleLabel(inv.role)}{inv.email ? ` · ${inv.email}` : ''}
								</div>
								<div class="text-body-sm text-on-surface-variant">
									{m.invite_expires({ date: formatDate(inv.expires_at) })}
								</div>
							</div>
							<button
								class="btn-ghost min-h-8 px-2 text-label-md"
								onclick={() => revokeInvite(inv.id)}
							>
								{m.invite_revoke()}
							</button>
						</li>
					{/each}
				</ul>
			{/if}
		</section>
	{/if}

	<section class="card p-4 md:p-5">
		<div class="mb-1 flex items-center gap-3">
			<h2 class="flex-1 font-headline text-headline-md">{m.people()}</h2>
			{#if canManage()}<button class="btn-soft" onclick={() => openPerson(null)}>
					<Plus size={16} aria-hidden="true" />{m.person_add()}
				</button>{/if}
		</div>
		<p class="mb-4 text-body-md text-on-surface-variant">{m.people_intro()}</p>
		<h3 class="mb-1 text-label-lg text-on-surface-variant">{m.person_household()}</h3>
		<ul class="mb-4 divide-y divide-outline-variant">
			{#each household as p (p.id)}{@render personRow(p)}{/each}
		</ul>
		{#if contacts.length}
			<h3 class="mb-1 text-label-lg text-on-surface-variant">{m.person_contacts()}</h3>
			<ul class="divide-y divide-outline-variant">
				{#each contacts as p (p.id)}{@render personRow(p)}{/each}
			</ul>
		{/if}
	</section>

	{#if canEdit()}<FileSettings libraryId={lib.id} />{/if}

	<section class="card p-4 md:p-5">
		<h2 class="mb-4 font-headline text-headline-md">{m.transfer_title()}</h2>
		<div class="flex flex-col gap-5">
			<div class="flex flex-col items-start gap-2">
				<a
					class="btn-outline"
					href="/api/v1/libraries/{lib.id}/export/library.zip{withFiles ? '?files=true' : ''}"
					download
					data-sveltekit-reload
				>
					<Download size={16} aria-hidden="true" />{m.transfer_export()}
				</a>
				<p class="text-body-sm text-on-surface-variant">{m.transfer_export_hint()}</p>
				<label class="flex min-h-9 items-center gap-2 text-body-md">
					<input type="checkbox" class="size-4 accent-primary-deep" bind:checked={withFiles} />
					{m.transfer_with_files()}
				</label>
			</div>
			{#if canEdit()}
				<div class="flex flex-col items-start gap-2">
					<a class="btn-outline" href="/l/{lib.id}/add/csv">
						<FileSpreadsheet size={16} aria-hidden="true" />{m.transfer_import_csv()}
					</a>
					<p class="text-body-sm text-on-surface-variant">{m.transfer_import_csv_hint()}</p>
				</div>
			{/if}
			{#if canEdit()}
				<div class="flex flex-col items-start gap-2">
					<button class="btn-outline" onclick={() => (genresOpen = true)}>
						<Tags size={16} aria-hidden="true" />{m.genres_fill()}
					</button>
					<p class="text-body-sm text-on-surface-variant">{m.genres_fill_hint()}</p>
				</div>
			{/if}
			{#if enrich?.enabled}
				<div class="flex flex-col items-start gap-2">
					<button
						class="btn-outline"
						disabled={!enrich.editions}
						onclick={() => (enrichOpen = true)}
					>
						<CloudDownload size={16} aria-hidden="true" />{m.enrich_obalky()}
					</button>
					<p class="text-body-sm text-on-surface-variant">
						{m.enrich_settings_hint({ count: enrich.editions })}
					</p>
				</div>
			{/if}
		</div>
	</section>

	<EnrichDialog bind:open={enrichOpen} libraryId={lib.id} />
	<EnrichDialog bind:open={genresOpen} kind="genres" libraryId={lib.id} />

	<section class="card border-error/40 p-4 md:p-5">
		<h2 class="mb-4 font-headline text-headline-md">{m.danger_zone()}</h2>
		<div class="flex flex-wrap gap-3">
			{#if me && !isOwner}
				<button class="btn-outline" onclick={() => ((removing = me), (removeOpen = true))}>
					{m.leave_library()}
				</button>
			{/if}
			{#if isOwner}
				<button class="btn-danger" onclick={() => (deleteOpen = true)}>{m.library_delete()}</button>
			{/if}
		</div>
	</section>
</div>

<Modal bind:open={inviteOpen} title={m.invite_create()}>
	{#if inviteUrl}
		{#if inviteEmailed}
			<Alert tone="success">{m.invite_emailed({ email: inviteEmailed })}</Alert>
		{/if}
		<p class="my-3 text-body-md">{m.invite_created_text()}</p>
		<div class="flex gap-2">
			<input
				class="input font-mono text-body-sm"
				readonly
				value={inviteUrl}
				onfocus={(e) => e.currentTarget.select()}
			/>
			<button class="btn-soft" onclick={() => copy(inviteUrl)}>
				<Copy size={16} aria-hidden="true" />{m.copy()}
			</button>
		</div>
	{:else}
		<form id="invite-form" class="flex flex-col gap-4" onsubmit={createInvite}>
			{#if inviteError}<Alert>{inviteError}</Alert>{/if}
			<fieldset>
				<legend class="label">{m.field_role()}</legend>
				<div class="flex flex-col gap-2">
					{#each assignable as r (r)}
						<label
							class="flex cursor-pointer gap-3 rounded-md border border-outline-variant p-3 has-checked:border-primary has-checked:bg-primary-tint/40"
						>
							<input type="radio" name="role" value={r} bind:group={inviteRole} class="mt-1" />
							<span>
								<span class="block text-body-lg">{roleLabel(r)}</span><span
									class="text-body-sm text-on-surface-variant"
								>
									{roleHelp(r)}
								</span>
							</span>
						</label>
					{/each}
				</div>
			</fieldset>
			<div>
				<label class="label" for="inv-email">{m.invite_email()}</label>
				<input id="inv-email" class="input" type="email" maxlength="320" bind:value={inviteEmail} />
				<p class="mt-1 text-body-sm text-on-surface-variant">{m.invite_email_hint()}</p>
			</div>
			<div>
				<label class="label" for="inv-days">{m.invite_days()}</label>
				<input
					id="inv-days"
					class="input w-28"
					type="number"
					min="1"
					max="90"
					bind:value={inviteDays}
				/>
			</div>
		</form>
	{/if}
	{#snippet footer()}
		{#if inviteUrl}
			<button class="btn-primary" onclick={() => (inviteOpen = false)}>{m.done()}</button>
		{:else}
			<button class="btn-ghost" onclick={() => (inviteOpen = false)}>{m.cancel()}</button>
			<button class="btn-primary" type="submit" form="invite-form">{m.invite_create()}</button>
		{/if}
	{/snippet}
</Modal>

<Modal bind:open={personOpen} title={editing ? m.person_edit() : m.person_add()}>
	<form id="person-form" class="flex flex-col gap-4" onsubmit={savePerson}>
		{#if pError}<Alert>{pError}</Alert>{/if}
		<div>
			<label class="label" for="p-name">{m.field_name()}</label>
			<input id="p-name" class="input" required maxlength="200" bind:value={pName} />
		</div>
		<fieldset class="flex gap-2">
			<legend class="label">{m.person_kind()}</legend>
			<label class="chip min-h-10 cursor-pointer px-4 has-checked:bg-primary-tint">
				<input
					class="sr-only"
					type="radio"
					value="household"
					bind:group={pKind}
				/>{m.person_household()}
			</label>
			<label class="chip min-h-10 cursor-pointer px-4 has-checked:bg-primary-tint">
				<input
					class="sr-only"
					type="radio"
					value="contact"
					bind:group={pKind}
				/>{m.person_contact()}
			</label>
		</fieldset>
		<div class="grid gap-4 sm:grid-cols-2">
			<div>
				<label class="label" for="p-email">{m.field_email()}</label>
				<input id="p-email" class="input" type="email" maxlength="320" bind:value={pEmail} />
			</div>
			<div>
				<label class="label" for="p-phone">{m.field_phone()}</label>
				<input id="p-phone" class="input" type="tel" maxlength="50" bind:value={pPhone} />
			</div>
		</div>
		<div>
			<label class="label" for="p-note">{m.field_note()}</label>
			<textarea id="p-note" class="input min-h-16" bind:value={pNote}></textarea>
		</div>
	</form>
	{#snippet footer()}
		<button class="btn-ghost" onclick={() => (personOpen = false)}>{m.cancel()}</button>
		<button class="btn-primary" type="submit" form="person-form">{m.save()}</button>
	{/snippet}
</Modal>

<Confirm
	bind:open={removeOpen}
	title={removing?.user_id === session.user?.id ? m.leave_library() : m.remove_member()}
	text={removing?.user_id === session.user?.id
		? m.leave_library_text()
		: m.remove_member_text({ name: removing?.display_name ?? '' })}
	confirmLabel={removing?.user_id === session.user?.id ? m.leave_library() : m.remove_member()}
	danger
	onconfirm={removeMember}
/>
<Confirm
	bind:open={transferOpen}
	title={m.make_owner()}
	text={m.transfer_text({ name: transferTo?.display_name ?? '' })}
	confirmLabel={m.make_owner()}
	danger
	onconfirm={transfer}
/>
<Confirm
	bind:open={deleteOpen}
	title={m.library_delete()}
	text={m.library_delete_text({ name: lib.name })}
	confirmLabel={m.library_delete()}
	danger
	onconfirm={deleteLibrary}
/>
