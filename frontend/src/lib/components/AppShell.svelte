<script lang="ts">
	import CalendarDays from '@lucide/svelte/icons/calendar-days';
	import Bookmark from '@lucide/svelte/icons/bookmark';
	import ChartColumn from '@lucide/svelte/icons/chart-column';
	import Check from '@lucide/svelte/icons/check';
	import ClockFading from '@lucide/svelte/icons/clock-fading';
	import Files from '@lucide/svelte/icons/files';
	import Ellipsis from '@lucide/svelte/icons/ellipsis';
	import HandHelping from '@lucide/svelte/icons/hand-helping';
	import Inbox from '@lucide/svelte/icons/inbox';
	import Info from '@lucide/svelte/icons/info';
	import LibraryBig from '@lucide/svelte/icons/library-big';
	import ListIcon from '@lucide/svelte/icons/list';
	import LogOut from '@lucide/svelte/icons/log-out';
	import MapIcon from '@lucide/svelte/icons/map';
	import Plus from '@lucide/svelte/icons/plus';
	import Quote from '@lucide/svelte/icons/quote';
	import Server from '@lucide/svelte/icons/server';
	import Settings from '@lucide/svelte/icons/settings';
	import Trash from '@lucide/svelte/icons/trash';
	import UserIcon from '@lucide/svelte/icons/user';
	import { DropdownMenu } from 'bits-ui';
	import type { Component, Snippet } from 'svelte';
	import { goto, onNavigate } from '$app/navigation';
	import { page } from '$app/state';
	import { canEdit, canManage, current, pending, refreshPending } from '#lib/library.svelte.ts';
	import { m } from '#lib/paraglide/messages.js';
	import { player } from '#lib/player.svelte.ts';
	import { logout, session } from '#lib/session.svelte.ts';
	import AddSheet from './AddSheet.svelte';
	import Logo from './Logo.svelte';
	import Modal from './Modal.svelte';
	import MiniPlayer from './player/MiniPlayer.svelte';
	import Notifications from './Notifications.svelte';
	import SearchBox from './SearchBox.svelte';

	// Moving to another screen cross-fades the content (the header and the
	// sidebar stay put). Not within one screen: filters changing the query string
	// must not animate it, and stepping from book to book must be instant.
	onNavigate((nav) => {
		if (
			!document.startViewTransition ||
			matchMedia('(prefers-reduced-motion: reduce)').matches ||
			!nav.to ||
			nav.from?.route.id === nav.to.route.id
		)
			return;
		return new Promise((resolve) => {
			document.startViewTransition(async () => {
				resolve();
				// a quicker navigation may supersede this one
				await nav.complete.catch(() => {});
			});
		});
	});

	let { children }: { children: Snippet } = $props();

	type NavItem = {
		href: string;
		label: string;
		icon: Component;
		show?: boolean;
		exact?: boolean;
		badge?: number;
		badgeLabel?: string;
	};

	// the last used library stays at hand on pages outside it (account, server)
	const lib = $derived(current.library);
	const base = $derived(lib ? `/l/${lib.id}` : '');

	// Proposals and files waiting for a decision; refreshed when moving around the app.
	$effect(() => {
		void page.url.pathname;
		void lib?.id;
		void refreshPending();
	});
	const waiting = $derived(pending.proposals + pending.files);
	// What people do every day comes first; upkeep goes to the bottom of the rail.
	const daily: NavItem[] = $derived([
		{ href: base, label: m.nav_library(), icon: LibraryBig, exact: true },
		{ href: `${base}/reading`, label: m.nav_reading(), icon: CalendarDays },
		{ href: `${base}/wishes`, label: m.nav_wishes(), icon: Bookmark }
	]);
	const more: NavItem[] = $derived(
		[
			{ href: `${base}/map`, label: m.nav_map(), icon: MapIcon },
			{ href: `${base}/loans`, label: m.nav_loans(), icon: HandHelping },
			{ href: `${base}/lists`, label: m.nav_lists(), icon: ListIcon },
			{ href: `${base}/notes`, label: m.nav_notes(), icon: Quote },
			{ href: `${base}/stats`, label: m.nav_stats(), icon: ChartColumn },
			{
				href: `${base}/files`,
				label: m.nav_files(),
				icon: Files,
				show: canEdit(),
				badge: pending.files,
				badgeLabel: m.files_waiting({ count: pending.files })
			},
			{
				href: `${base}/proposals`,
				label: m.nav_proposals(),
				icon: Inbox,
				badge: pending.proposals,
				badgeLabel: m.proposals_waiting({ count: pending.proposals })
			}
		].filter((i) => i.show !== false)
	);
	const upkeep: NavItem[] = $derived(
		[
			{ href: `${base}/history`, label: m.nav_history(), icon: ClockFading },
			{ href: `${base}/trash`, label: m.nav_trash(), icon: Trash, show: canEdit() },
			{
				href: `${base}/settings`,
				label: m.nav_library_settings(),
				icon: Settings,
				show: canManage()
			}
		].filter((i) => i.show !== false)
	);

	const active = (item: NavItem) =>
		item.exact
			? page.url.pathname === item.href || page.url.pathname.startsWith(`${item.href}/works`)
			: page.url.pathname.startsWith(item.href);

	async function signOut() {
		player.close();
		await logout();
		await goto('/login', { replace: true, invalidateAll: true });
	}

	let moreOpen = $state(false);
	let addOpen = $state(false);
	const inMore = $derived([...more, ...upkeep].some(active));
</script>

<a
	href="#main"
	class="sr-only z-50 rounded-md bg-surface px-3 py-2 focus:not-sr-only focus:fixed focus:top-2 focus:left-2"
>
	{m.skip_to_content()}
</a>

{#snippet railLink(item: NavItem)}
	{@const Icon = item.icon}
	<a
		href={item.href}
		aria-current={active(item) ? 'page' : undefined}
		class="flex min-h-10 items-center gap-3 rounded-md px-3 py-2 text-label-lg transition-colors duration-120 pointer-coarse:min-h-11 {active(
			item
		)
			? 'bg-primary-tint text-on-primary-tint'
			: 'text-on-surface-variant hover:bg-surface-container-low hover:text-on-surface'}"
	>
		<Icon size={20} class="shrink-0" aria-hidden="true" />
		{item.label}
		{#if item.badge}{@render badge(item, 'ml-auto')}{/if}
	</a>
{/snippet}

{#snippet badge(item: NavItem, cls: string)}
	<span
		class="rounded-full bg-accent px-2 text-label-sm text-on-accent {cls}"
		aria-label={item.badgeLabel}
	>
		{item.badge}
	</span>
{/snippet}

{#snippet tab(item: NavItem)}
	{@const Icon = item.icon}
	<a
		href={item.href}
		aria-current={active(item) ? 'page' : undefined}
		class="flex min-h-12 flex-col items-center justify-center gap-0.5 rounded-md text-label-sm {active(
			item
		)
			? 'text-primary-deep'
			: 'text-on-surface-variant'}"
	>
		<Icon size={24} aria-hidden="true" />
		{item.label}
	</a>
{/snippet}

<div class="flex min-h-dvh">
	<!-- Desktop navigation rail -->
	<aside
		class="sticky top-0 hidden h-dvh w-56 shrink-0 flex-col justify-between gap-4 overflow-y-auto border-r border-outline-variant bg-surface p-3 lg:flex print:hidden"
	>
		<div class="flex flex-col gap-4">
			<div class="px-2 pt-1"><Logo href={base || '/'} /></div>
			{#if lib}
				{#if canEdit()}
					<a class="btn-primary justify-start px-3" href="{base}/add">
						<Plus size={20} aria-hidden="true" />{m.add_book()}
					</a>
				{/if}
				<nav aria-label={m.nav_main()} class="flex flex-col gap-0.5">
					{#each [...daily, ...more] as item (item.href)}{@render railLink(item)}{/each}
				</nav>
			{/if}
		</div>
		{#if lib}
			<div class="flex flex-col gap-0.5 border-t border-outline-variant pt-3">
				{#each upkeep as item (item.href)}{@render railLink(item)}{/each}
			</div>
		{/if}
	</aside>

	<div class="flex min-w-0 flex-1 flex-col">
		<!-- Top bar: searching gets the room; the library is switched in the account menu -->
		<header
			class="sticky top-0 z-30 flex h-(--header-h) items-center gap-2 border-b border-outline-variant bg-surface/95 px-4 backdrop-blur print:hidden supports-[backdrop-filter]:bg-surface/85 md:gap-3 md:px-6 2xl:px-8"
		>
			{#if lib}
				{#key lib.id}<SearchBox libraryId={lib.id} />{/key}
			{/if}
			<div class="ml-auto flex shrink-0 items-center gap-1 md:gap-2">
				<Notifications />

				<DropdownMenu.Root>
					<DropdownMenu.Trigger
						class="inline-flex size-10 shrink-0 items-center justify-center rounded-full bg-secondary text-label-lg text-on-secondary hover:ring-2 hover:ring-primary"
						aria-label={m.account_menu()}
					>
						{session.user?.display_name.slice(0, 1).toUpperCase()}
					</DropdownMenu.Trigger>
					<DropdownMenu.Portal>
						<DropdownMenu.Content
							class="menu max-h-(--bits-floating-available-height,80dvh) max-w-72 overflow-y-auto"
							sideOffset={6}
							align="end"
						>
							<div class="px-3 py-2">
								<div class="truncate text-label-lg text-on-surface">
									{session.user?.display_name}
								</div>
								<div class="truncate text-body-sm text-on-surface-variant">
									{session.user?.email}
								</div>
							</div>
							<DropdownMenu.Separator class="my-1 h-px bg-outline-variant" />
							<DropdownMenu.Group>
								<DropdownMenu.GroupHeading
									class="px-3 pt-1.5 pb-1 text-label-sm text-on-surface-variant"
								>
									{m.libraries()}
								</DropdownMenu.GroupHeading>
								{#each current.libraries as l (l.id)}
									<DropdownMenu.Item
										class="menu-item justify-between gap-3 pointer-coarse:min-h-11"
										onSelect={() => goto(`/l/${l.id}`)}
									>
										<span class="truncate">{l.name}</span>
										{#if l.id === lib?.id}<Check
												size={16}
												class="shrink-0"
												aria-hidden="true"
											/>{/if}
									</DropdownMenu.Item>
								{/each}
								<DropdownMenu.Item
									class="menu-item pointer-coarse:min-h-11"
									onSelect={() => goto('/libraries/new')}
								>
									<Plus size={16} aria-hidden="true" />{m.library_new_title()}
								</DropdownMenu.Item>
							</DropdownMenu.Group>
							<DropdownMenu.Separator class="my-1 h-px bg-outline-variant" />
							{#each [{ href: '/settings', label: m.nav_account(), icon: UserIcon, show: true }, { href: '/admin', label: m.nav_admin(), icon: Server, show: session.user?.is_instance_admin }, { href: '/about', label: m.nav_about(), icon: Info, show: true }].filter((i) => i.show) as item (item.href)}
								{@const Icon = item.icon}
								<DropdownMenu.Item
									class="menu-item pointer-coarse:min-h-11"
									onSelect={() => goto(item.href)}
								>
									<Icon size={16} aria-hidden="true" />{item.label}
								</DropdownMenu.Item>
							{/each}
							<DropdownMenu.Item class="menu-item pointer-coarse:min-h-11" onSelect={signOut}>
								<LogOut size={16} aria-hidden="true" />{m.logout()}
							</DropdownMenu.Item>
						</DropdownMenu.Content>
					</DropdownMenu.Portal>
				</DropdownMenu.Root>
			</div>
		</header>

		<main
			id="main"
			class="flex-1 pb-[calc(6rem+var(--player-h))] [view-transition-name:main] lg:pb-[calc(2rem+var(--player-h))] print:pb-0"
			tabindex="-1"
		>
			{@render children()}
		</main>
	</div>
</div>

<MiniPlayer />

<!-- Mobile bottom bar: the daily screens around adding a book -->
{#if lib}
	<nav
		aria-label={m.nav_main()}
		class="fixed inset-x-0 bottom-0 z-30 grid grid-cols-5 items-end border-t border-outline-variant bg-surface px-1 pt-1 pb-[max(0.25rem,env(safe-area-inset-bottom))] lg:hidden print:hidden"
	>
		{@render tab(daily[0]!)}
		{@render tab(daily[1]!)}
		{#if canEdit()}
			<button
				class="flex min-h-12 flex-col items-center gap-0.5 text-label-sm text-on-surface {player.book
					? 'justify-center'
					: '-mt-5'}"
				aria-haspopup="dialog"
				onclick={() => (addOpen = true)}
			>
				<span
					class="flex items-center justify-center rounded-full bg-primary-deep text-on-primary-deep {player.book
						? 'size-6' // the player lies right above the bar
						: 'size-13 shadow-pop ring-4 ring-surface'}"
				>
					<Plus size={player.book ? 18 : 28} aria-hidden="true" />
				</span>
				{m.nav_add()}
			</button>
		{:else}
			<span></span>
		{/if}
		{@render tab(daily[2]!)}
		<button
			class="flex min-h-12 flex-col items-center justify-center gap-0.5 rounded-md text-label-sm {inMore
				? 'text-primary-deep'
				: 'text-on-surface-variant'}"
			aria-haspopup="dialog"
			onclick={() => (moreOpen = true)}
		>
			<span class="relative">
				<Ellipsis size={24} aria-hidden="true" />
				{#if waiting}<span
						class="absolute -top-1 -right-2 size-2.5 rounded-full bg-accent ring-2 ring-surface"
						aria-hidden="true"
					></span>{/if}
			</span>
			{m.nav_more()}
		</button>
	</nav>

	<!-- everything else, as large tiles within reach of the thumb -->
	<Modal bind:open={moreOpen} title={m.nav_more()}>
		<ul class="grid grid-cols-3 gap-2">
			{#each [...more, ...upkeep] as item (item.href)}
				{@const Icon = item.icon}
				<li>
					<a
						href={item.href}
						onclick={() => (moreOpen = false)}
						aria-current={active(item) ? 'page' : undefined}
						class="relative flex h-full min-h-20 flex-col items-center justify-center gap-1.5 rounded-md px-1 py-2 text-center text-label-md {active(
							item
						)
							? 'bg-primary-tint text-on-primary-tint'
							: 'bg-surface-container-low text-on-surface'}"
					>
						<Icon size={24} class="text-primary-deep" aria-hidden="true" />
						{item.label}
						{#if item.badge}{@render badge(item, 'absolute top-1.5 right-1.5')}{/if}
					</a>
				</li>
			{/each}
		</ul>
	</Modal>
	{#if canEdit()}<AddSheet bind:open={addOpen} {base} />{/if}
{/if}
