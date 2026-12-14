<script lang="ts">
	import BookOpen from '@lucide/svelte/icons/book-open';
	import Bookmark from '@lucide/svelte/icons/bookmark';
	import Check from '@lucide/svelte/icons/check';
	import ChevronDown from '@lucide/svelte/icons/chevron-down';
	import ClockFading from '@lucide/svelte/icons/clock-fading';
	import Ellipsis from '@lucide/svelte/icons/ellipsis';
	import Info from '@lucide/svelte/icons/info';
	import LibraryBig from '@lucide/svelte/icons/library-big';
	import LogOut from '@lucide/svelte/icons/log-out';
	import MapIcon from '@lucide/svelte/icons/map';
	import Plus from '@lucide/svelte/icons/plus';
	import ScanBarcode from '@lucide/svelte/icons/scan-barcode';
	import Search from '@lucide/svelte/icons/search';
	import Settings from '@lucide/svelte/icons/settings';
	import Trash from '@lucide/svelte/icons/trash';
	import UserIcon from '@lucide/svelte/icons/user';
	import { DropdownMenu } from 'bits-ui';
	import type { Component, Snippet } from 'svelte';
	import { goto } from '$app/navigation';
	import { page } from '$app/state';
	import { canEdit, canManage, current } from '#lib/library.svelte.ts';
	import { m } from '#lib/paraglide/messages.js';
	import { logout, session } from '#lib/session.svelte.ts';
	import Flower from './Flower.svelte';
	import Logo from './Logo.svelte';

	let { children }: { children: Snippet } = $props();

	type NavItem = { href: string; label: string; icon: Component; show: boolean; exact?: boolean };

	const lib = $derived(current.library && page.params.lib ? current.library : null);
	const base = $derived(lib ? `/l/${lib.id}` : '');
	const nav: NavItem[] = $derived(
		lib
			? [
					{ href: base, label: m.nav_library(), icon: LibraryBig, show: true, exact: true },
					{ href: `${base}/add`, label: m.nav_add(), icon: Plus, show: canEdit() },
					{ href: `${base}/map`, label: m.nav_map(), icon: MapIcon, show: true },
					{ href: `${base}/wishes`, label: m.nav_wishes(), icon: Bookmark, show: true },
					{ href: `${base}/history`, label: m.nav_history(), icon: ClockFading, show: true },
					{ href: `${base}/trash`, label: m.nav_trash(), icon: Trash, show: canEdit() }
				].filter((i) => i.show)
			: []
	);

	const active = (item: NavItem) =>
		item.exact
			? page.url.pathname === item.href || page.url.pathname.startsWith(`${item.href}/works`)
			: page.url.pathname.startsWith(item.href);

	// Global search: searches the current library (Ctrl+K or / to focus).
	let searchEl: HTMLInputElement | undefined = $state();
	let query = $state(page.url.searchParams.get('q') ?? '');
	let timer: ReturnType<typeof setTimeout> | undefined;

	$effect(() => {
		// keep the box in sync when navigating (e.g. back button)
		query = page.url.searchParams.get('q') ?? '';
	});

	function search(value: string, immediate = false) {
		if (!lib) return;
		clearTimeout(timer);
		timer = setTimeout(
			() => {
				const onLibrary = page.url.pathname === base;
				const url = new URL(onLibrary ? page.url.href : base, page.url.origin);
				if (value.trim()) url.searchParams.set('q', value.trim());
				else url.searchParams.delete('q');
				void goto(url.pathname + url.search, { replace: onLibrary, reset: !onLibrary });
			},
			immediate ? 0 : 250
		);
	}

	function onkeydown(e: KeyboardEvent) {
		const target = e.target as HTMLElement;
		const typing =
			['INPUT', 'TEXTAREA', 'SELECT'].includes(target.tagName) || target.isContentEditable;
		if ((e.key === 'k' && (e.ctrlKey || e.metaKey)) || (e.key === '/' && !typing)) {
			e.preventDefault();
			searchEl?.focus();
			searchEl?.select();
		}
	}

	async function signOut() {
		await logout();
		await goto('/login', { replace: true });
	}

	let moreOpen = $state(false);
</script>

<svelte:window {onkeydown} />

<a
	href="#main"
	class="sr-only z-50 rounded-md bg-surface px-3 py-2 focus:not-sr-only focus:fixed focus:top-2 focus:left-2"
>
	{m.skip_to_content()}
</a>

<div class="flex min-h-dvh">
	<!-- Desktop navigation rail -->
	<aside
		class="sticky top-0 hidden h-dvh w-60 shrink-0 flex-col justify-between border-r border-outline-variant bg-surface p-4 lg:flex"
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
			class="sticky top-0 z-30 flex items-center gap-3 border-b border-outline-variant bg-surface/95 px-4 py-3 backdrop-blur supports-[backdrop-filter]:bg-surface/85 md:px-6"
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
						<DropdownMenu.Content
							class="z-50 min-w-56 rounded-md border border-outline-variant bg-surface p-1 shadow-pop"
							sideOffset={6}
							align="start"
						>
							<DropdownMenu.Group>
								<DropdownMenu.GroupHeading
									class="px-3 py-1.5 text-label-sm text-on-surface-variant"
								>
									{m.libraries()}
								</DropdownMenu.GroupHeading>
								{#each current.libraries as l (l.id)}
									<DropdownMenu.Item
										class="flex cursor-pointer items-center justify-between gap-3 rounded-sm px-3 py-2 text-body-md data-highlighted:bg-surface-container-low"
										onSelect={() => goto(`/l/${l.id}`)}
									>
										<span class="truncate">{l.name}</span>
										{#if l.id === lib?.id}<Check size={16} aria-hidden="true" />{/if}
									</DropdownMenu.Item>
								{/each}
							</DropdownMenu.Group>
							<DropdownMenu.Separator class="my-1 h-px bg-outline-variant" />
							<DropdownMenu.Item
								class="flex cursor-pointer items-center gap-2 rounded-sm px-3 py-2 text-body-md data-highlighted:bg-surface-container-low"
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
				<form
					role="search"
					class="relative ml-auto w-full max-w-md"
					onsubmit={(e) => {
						e.preventDefault();
						search(query, true);
					}}
				>
					<Search
						size={18}
						class="pointer-events-none absolute top-1/2 left-3 -translate-y-1/2 text-on-surface-variant"
						aria-hidden="true"
					/>
					<input
						bind:this={searchEl}
						class="input rounded-full pl-10"
						type="search"
						placeholder={m.search_placeholder()}
						aria-label={m.search_placeholder()}
						bind:value={query}
						oninput={() => search(query)}
					/>
					<kbd
						class="pointer-events-none absolute top-1/2 right-3 hidden -translate-y-1/2 rounded-sm border border-outline-variant px-1.5 text-label-sm text-on-surface-variant md:block"
					>
						Ctrl K
					</kbd>
				</form>
			{:else}
				<div class="ml-auto"></div>
			{/if}

			<DropdownMenu.Root>
				<DropdownMenu.Trigger
					class="inline-flex size-10 shrink-0 items-center justify-center rounded-full bg-secondary text-label-lg text-on-secondary hover:ring-2 hover:ring-primary"
					aria-label={m.account_menu()}
				>
					{session.user?.display_name.slice(0, 1).toUpperCase()}
				</DropdownMenu.Trigger>
				<DropdownMenu.Portal>
					<DropdownMenu.Content
						class="z-50 min-w-56 rounded-md border border-outline-variant bg-surface p-1 shadow-pop"
						sideOffset={6}
						align="end"
					>
						<div class="px-3 py-2">
							<div class="text-label-lg text-on-surface">{session.user?.display_name}</div>
							<div class="text-body-sm text-on-surface-variant">{session.user?.email}</div>
						</div>
						<DropdownMenu.Separator class="my-1 h-px bg-outline-variant" />
						<DropdownMenu.Item
							class="flex cursor-pointer items-center gap-2 rounded-sm px-3 py-2 text-body-md data-highlighted:bg-surface-container-low"
							onSelect={() => goto('/settings')}
						>
							<UserIcon size={16} aria-hidden="true" />
							{m.nav_account()}
						</DropdownMenu.Item>
						<DropdownMenu.Item
							class="flex cursor-pointer items-center gap-2 rounded-sm px-3 py-2 text-body-md data-highlighted:bg-surface-container-low"
							onSelect={() => goto('/about')}
						>
							<Info size={16} aria-hidden="true" />
							{m.nav_about()}
						</DropdownMenu.Item>
						<DropdownMenu.Item
							class="flex cursor-pointer items-center gap-2 rounded-sm px-3 py-2 text-body-md data-highlighted:bg-surface-container-low"
							onSelect={signOut}
						>
							<LogOut size={16} aria-hidden="true" />
							{m.logout()}
						</DropdownMenu.Item>
					</DropdownMenu.Content>
				</DropdownMenu.Portal>
			</DropdownMenu.Root>
		</header>

		<main id="main" class="flex-1 pb-24 lg:pb-8" tabindex="-1">
			{@render children()}
		</main>
	</div>
</div>

<!-- Mobile bottom bar with a prominent scan action -->
{#if lib}
	<nav
		aria-label={m.nav_main()}
		class="fixed inset-x-0 bottom-0 z-30 grid grid-cols-5 items-end border-t border-outline-variant bg-surface px-2 pt-1.5 pb-[max(0.5rem,env(safe-area-inset-bottom))] lg:hidden"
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
				<Ellipsis size={22} aria-hidden="true" />
				{m.nav_more()}
			</DropdownMenu.Trigger>
			<DropdownMenu.Portal>
				<DropdownMenu.Content
					class="z-50 min-w-56 rounded-md border border-outline-variant bg-surface p-1 shadow-pop"
					side="top"
					align="end"
					sideOffset={8}
				>
					{#each nav
						.slice(1)
						.filter((n) => !n.href.endsWith('/map') && !n.href.endsWith('/wishes')) as item (item.href)}
						{@const Icon = item.icon}
						<DropdownMenu.Item
							class="flex cursor-pointer items-center gap-2 rounded-sm px-3 py-2.5 text-body-md data-highlighted:bg-surface-container-low"
							onSelect={() => goto(item.href)}
						>
							<Icon size={18} aria-hidden="true" />
							{item.label}
						</DropdownMenu.Item>
					{/each}
					{#if canManage()}
						<DropdownMenu.Item
							class="flex cursor-pointer items-center gap-2 rounded-sm px-3 py-2.5 text-body-md data-highlighted:bg-surface-container-low"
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
