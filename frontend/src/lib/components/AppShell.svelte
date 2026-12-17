<script lang="ts">
	import { primeSound } from '#lib/beep.ts';
	import BookOpen from '@lucide/svelte/icons/book-open';
	import CalendarDays from '@lucide/svelte/icons/calendar-days';
	import Bookmark from '@lucide/svelte/icons/bookmark';
	import ChartColumn from '@lucide/svelte/icons/chart-column';
	import Check from '@lucide/svelte/icons/check';
	import ChevronDown from '@lucide/svelte/icons/chevron-down';
	import ClockFading from '@lucide/svelte/icons/clock-fading';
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
	import ScanBarcode from '@lucide/svelte/icons/scan-barcode';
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
	import { logout, session } from '#lib/session.svelte.ts';
	import Flower from './Flower.svelte';
	import Logo from './Logo.svelte';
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
		show: boolean;
		exact?: boolean;
		badge?: number;
	};

	const lib = $derived(current.library && page.params.lib ? current.library : null);
	const base = $derived(lib ? `/l/${lib.id}` : '');

	// Proposals waiting for approval; refreshed when moving around the app.
	$effect(() => {
		void page.url.pathname;
		void lib?.id;
		void refreshPending();
	});
	const waiting = $derived(pending.proposals);
	const nav: NavItem[] = $derived(
		lib
			? [
					{ href: base, label: m.nav_library(), icon: LibraryBig, show: true, exact: true },
					{ href: `${base}/add`, label: m.nav_add(), icon: Plus, show: canEdit() },
					{ href: `${base}/reading`, label: m.nav_reading(), icon: CalendarDays, show: true },
					{ href: `${base}/loans`, label: m.nav_loans(), icon: HandHelping, show: true },
					{ href: `${base}/lists`, label: m.nav_lists(), icon: ListIcon, show: true },
					{ href: `${base}/notes`, label: m.nav_notes(), icon: Quote, show: true },
					{ href: `${base}/stats`, label: m.nav_stats(), icon: ChartColumn, show: true },
					{ href: `${base}/map`, label: m.nav_map(), icon: MapIcon, show: true },
					{ href: `${base}/wishes`, label: m.nav_wishes(), icon: Bookmark, show: true },
					{
						href: `${base}/proposals`,
						label: m.nav_proposals(),
						icon: Inbox,
						show: true,
						badge: waiting
					},
					{ href: `${base}/history`, label: m.nav_history(), icon: ClockFading, show: true },
					{ href: `${base}/trash`, label: m.nav_trash(), icon: Trash, show: canEdit() }
				].filter((i) => i.show)
			: []
	);

	const active = (item: NavItem) =>
		item.exact
			? page.url.pathname === item.href || page.url.pathname.startsWith(`${item.href}/works`)
			: page.url.pathname.startsWith(item.href);

	async function signOut() {
		await logout();
		await goto('/login', { replace: true, invalidateAll: true });
	}

	let moreOpen = $state(false);
</script>

<a
	href="#main"
	class="sr-only z-50 rounded-md bg-surface px-3 py-2 focus:not-sr-only focus:fixed focus:top-2 focus:left-2"
>
	{m.skip_to_content()}
</a>

<div class="flex min-h-dvh">
	<!-- Desktop navigation rail -->
	<aside
		class="sticky top-0 hidden h-dvh w-60 shrink-0 flex-col justify-between border-r border-outline-variant bg-surface p-4 lg:flex print:hidden"
	>
		<div class="flex flex-col gap-6">
			<div class="px-2 pt-1"><Logo href={base || '/'} /></div>
			<nav aria-label={m.nav_main()} class="flex flex-col gap-1">
				{#each nav as item (item.href)}
					{@const Icon = item.icon}
					<a
						href={item.href}
						aria-current={active(item) ? 'page' : undefined}
						class="flex items-center gap-3 rounded-md px-3 py-2 text-label-lg transition-colors duration-120 {active(
							item
						)
							? 'bg-primary-tint text-on-primary-tint'
							: 'text-on-surface-variant hover:bg-surface-container-low hover:text-on-surface'}"
					>
						<Icon size={20} aria-hidden="true" />
						{item.label}
						{#if item.badge}<span
								class="ml-auto rounded-full bg-accent px-2 text-label-sm text-on-accent"
								aria-label={m.proposals_waiting({ count: item.badge })}
							>
								{item.badge}
							</span>{/if}
					</a>
				{/each}
			</nav>
		</div>
		<div class="flex flex-col gap-1 border-t border-outline-variant pt-4">
			{#if lib && canManage()}
				<a
					href="{base}/settings"
					aria-current={page.url.pathname.startsWith(`${base}/settings`) ? 'page' : undefined}
					class="flex items-center gap-3 rounded-md px-3 py-2 text-label-lg text-on-surface-variant hover:bg-surface-container-low hover:text-on-surface aria-[current=page]:bg-primary-tint aria-[current=page]:text-on-primary-tint"
				>
					<Settings size={20} aria-hidden="true" />
					{m.nav_library_settings()}
				</a>
			{/if}
			<div class="flex items-center gap-2 px-3 pt-2 text-body-sm text-on-surface-variant">
				<Flower size={14} tone="soft" />
				<a href="/about" class="hover:underline">{m.nav_about()}</a>
			</div>
		</div>
	</aside>

	<div class="flex min-w-0 flex-1 flex-col">
		<!-- Top header -->
		<header
			class="sticky top-0 z-30 flex h-(--header-h) items-center gap-3 border-b border-outline-variant bg-surface/95 px-4 backdrop-blur print:hidden supports-[backdrop-filter]:bg-surface/85 md:px-6 2xl:px-8"
		>
			<div class="lg:hidden">
				<a href={base || '/'} aria-label="Polica"><Flower size={28} /></a>
			</div>

			{#if current.libraries.length > 0}
				<DropdownMenu.Root>
					<DropdownMenu.Trigger
						class="inline-flex max-w-48 items-center gap-2 rounded-md border border-outline-variant bg-surface-container-low px-3 py-1.5 text-label-lg text-on-surface hover:bg-surface-container"
					>
						<BookOpen size={18} class="shrink-0 text-primary-deep" aria-hidden="true" />
						<span class="truncate">{lib?.name ?? m.choose_library()}</span>
						<ChevronDown size={16} class="shrink-0" aria-hidden="true" />
					</DropdownMenu.Trigger>
					<DropdownMenu.Portal>
						<DropdownMenu.Content class="menu" sideOffset={6} align="start">
							<DropdownMenu.Group>
								<DropdownMenu.GroupHeading
									class="px-3 py-1.5 text-label-sm text-on-surface-variant"
								>
									{m.libraries()}
								</DropdownMenu.GroupHeading>
								{#each current.libraries as l (l.id)}
									<DropdownMenu.Item
										class="flex cursor-pointer items-center justify-between gap-3 rounded-inset px-3 py-2 text-body-md data-highlighted:bg-surface-container-low"
										onSelect={() => goto(`/l/${l.id}`)}
									>
										<span class="truncate">{l.name}</span>
										{#if l.id === lib?.id}<Check size={16} aria-hidden="true" />{/if}
									</DropdownMenu.Item>
								{/each}
							</DropdownMenu.Group>
							<DropdownMenu.Separator class="my-1 h-px bg-outline-variant" />
							<DropdownMenu.Item
								class="flex cursor-pointer items-center gap-2 rounded-inset px-3 py-2 text-body-md data-highlighted:bg-surface-container-low"
								onSelect={() => goto('/libraries/new')}
							>
								<Plus size={16} aria-hidden="true" />
								{m.library_new_title()}
							</DropdownMenu.Item>
						</DropdownMenu.Content>
					</DropdownMenu.Portal>
				</DropdownMenu.Root>
			{/if}

			{#if lib}
				{#key lib.id}<SearchBox libraryId={lib.id} />{/key}
			{:else}
				<div class="ml-auto"></div>
			{/if}
			<Notifications />

			<DropdownMenu.Root>
				<DropdownMenu.Trigger
					class="inline-flex size-10 shrink-0 items-center justify-center rounded-full bg-secondary text-label-lg text-on-secondary hover:ring-2 hover:ring-primary"
					aria-label={m.account_menu()}
				>
					{session.user?.display_name.slice(0, 1).toUpperCase()}
				</DropdownMenu.Trigger>
				<DropdownMenu.Portal>
					<DropdownMenu.Content class="menu" sideOffset={6} align="end">
						<div class="px-3 py-2">
							<div class="text-label-lg text-on-surface">{session.user?.display_name}</div>
							<div class="text-body-sm text-on-surface-variant">{session.user?.email}</div>
						</div>
						<DropdownMenu.Separator class="my-1 h-px bg-outline-variant" />
						<DropdownMenu.Item
							class="flex cursor-pointer items-center gap-2 rounded-inset px-3 py-2 text-body-md data-highlighted:bg-surface-container-low"
							onSelect={() => goto('/settings')}
						>
							<UserIcon size={16} aria-hidden="true" />
							{m.nav_account()}
						</DropdownMenu.Item>
						{#if session.user?.is_instance_admin}
							<DropdownMenu.Item
								class="flex cursor-pointer items-center gap-2 rounded-inset px-3 py-2 text-body-md data-highlighted:bg-surface-container-low"
								onSelect={() => goto('/admin')}
							>
								<Server size={16} aria-hidden="true" />
								{m.nav_admin()}
							</DropdownMenu.Item>
						{/if}
						<DropdownMenu.Item
							class="flex cursor-pointer items-center gap-2 rounded-inset px-3 py-2 text-body-md data-highlighted:bg-surface-container-low"
							onSelect={() => goto('/about')}
						>
							<Info size={16} aria-hidden="true" />
							{m.nav_about()}
						</DropdownMenu.Item>
						<DropdownMenu.Item
							class="flex cursor-pointer items-center gap-2 rounded-inset px-3 py-2 text-body-md data-highlighted:bg-surface-container-low"
							onSelect={signOut}
						>
							<LogOut size={16} aria-hidden="true" />
							{m.logout()}
						</DropdownMenu.Item>
					</DropdownMenu.Content>
				</DropdownMenu.Portal>
			</DropdownMenu.Root>
		</header>

		<main
			id="main"
			class="flex-1 pb-24 [view-transition-name:main] lg:pb-8 print:pb-0"
			tabindex="-1"
		>
			{@render children()}
		</main>
	</div>
</div>

<!-- Mobile bottom bar with a prominent scan action -->
{#if lib}
	<nav
		aria-label={m.nav_main()}
		class="fixed inset-x-0 bottom-0 z-30 grid grid-cols-5 items-end print:hidden border-t border-outline-variant bg-surface px-2 pt-1.5 pb-[max(0.5rem,env(safe-area-inset-bottom))] lg:hidden"
	>
		{#each [nav[0], nav.find((n) => n.href.endsWith('/map'))] as item (item?.href)}
			{#if item}
				{@const Icon = item.icon}
				<a
					href={item.href}
					aria-current={active(item) ? 'page' : undefined}
					class="flex flex-col items-center gap-0.5 rounded-md py-1 text-label-sm {active(item)
						? 'text-primary-deep'
						: 'text-on-surface-variant'}"
				>
					<Icon size={22} aria-hidden="true" />
					{item.label}
				</a>
			{/if}
		{/each}
		{#if canEdit()}
			<a
				href="{base}/add?scan=1"
				onclick={primeSound}
				class="-mt-6 flex flex-col items-center gap-1 text-label-sm text-on-surface"
				aria-label={m.nav_scan()}
			>
				<span
					class="flex size-14 items-center justify-center rounded-full bg-primary-deep text-on-primary-deep shadow-pop ring-4 ring-surface"
				>
					<ScanBarcode size={26} aria-hidden="true" />
				</span>
				{m.nav_scan()}
			</a>
		{:else}
			<span></span>
		{/if}
		{#if nav.find((n) => n.href.endsWith('/wishes'))}
			{@const item = nav.find((n) => n.href.endsWith('/wishes'))!}
			<a
				href={item.href}
				aria-current={active(item) ? 'page' : undefined}
				class="flex flex-col items-center gap-0.5 rounded-md py-1 text-label-sm {active(item)
					? 'text-primary-deep'
					: 'text-on-surface-variant'}"
			>
				<Bookmark size={22} aria-hidden="true" />
				{item.label}
			</a>
		{/if}
		<DropdownMenu.Root bind:open={moreOpen}>
			<DropdownMenu.Trigger
				class="flex flex-col items-center gap-0.5 rounded-md py-1 text-label-sm text-on-surface-variant"
			>
				<span class="relative">
					<Ellipsis size={22} aria-hidden="true" />
					{#if waiting}<span
							class="absolute -top-1 -right-2 size-2.5 rounded-full bg-accent ring-2 ring-surface"
							aria-hidden="true"
						></span>{/if}
				</span>
				{m.nav_more()}
			</DropdownMenu.Trigger>
			<DropdownMenu.Portal>
				<DropdownMenu.Content class="menu" side="top" align="end" sideOffset={8}>
					{#each nav
						.slice(1)
						.filter((n) => !n.href.endsWith('/map') && !n.href.endsWith('/wishes')) as item (item.href)}
						{@const Icon = item.icon}
						<DropdownMenu.Item
							class="flex cursor-pointer items-center gap-2 rounded-inset px-3 py-2.5 text-body-md data-highlighted:bg-surface-container-low"
							onSelect={() => goto(item.href)}
						>
							<Icon size={18} aria-hidden="true" />
							{item.label}
							{#if item.badge}<span
									class="ml-auto rounded-full bg-accent px-2 text-label-sm text-on-accent"
									aria-label={m.proposals_waiting({ count: item.badge })}
								>
									{item.badge}
								</span>{/if}
						</DropdownMenu.Item>
					{/each}
					{#if canManage()}
						<DropdownMenu.Item
							class="flex cursor-pointer items-center gap-2 rounded-inset px-3 py-2.5 text-body-md data-highlighted:bg-surface-container-low"
							onSelect={() => goto(`${base}/settings`)}
						>
							<Settings size={18} aria-hidden="true" />
							{m.nav_library_settings()}
						</DropdownMenu.Item>
					{/if}
				</DropdownMenu.Content>
			</DropdownMenu.Portal>
		</DropdownMenu.Root>
	</nav>
{/if}
