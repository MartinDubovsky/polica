<script lang="ts">
	import Bell from '@lucide/svelte/icons/bell';
	import BookCheck from '@lucide/svelte/icons/book-check';
	import HardDrive from '@lucide/svelte/icons/hard-drive';
	import Inbox from '@lucide/svelte/icons/inbox';
	import { DropdownMenu } from 'bits-ui';
	import { goto } from '$app/navigation';
	import { page } from '$app/state';
	import { api, client, type Schemas } from '#lib/api/client.ts';
	import { daysBetween, formatDay, today } from '#lib/dates.ts';
	import { formatDateTime } from '#lib/i18n.ts';
	import { m } from '#lib/paraglide/messages.js';

	/** Everything that needs the user's attention, across all their libraries. */
	type Notice = Schemas['NotificationOut'];

	let items = $state<Notice[]>([]);
	$effect(() => {
		void page.url.pathname; // refresh when moving around the app
		api(client.GET('/api/v1/notifications'))
			.then((r) => (items = r.items))
			.catch(() => (items = []));
	});
	const todayIso = today();
	const urgent = $derived(
		items.some((n) => n.kind === 'loan_overdue' || n.kind.startsWith('backup_'))
	);
	const manyLibraries = $derived(new Set(items.map((n) => n.library_id).filter(Boolean)).size > 1);

	function headline(n: Notice): string {
		switch (n.kind) {
			case 'loan_due':
			case 'loan_overdue':
				return `${n.direction === 'out' ? m.reminder_get_back() : m.reminder_return()}: ${n.title}`;
			case 'proposals':
				return n.title ?? m.nav_proposals();
			case 'backup_failed':
				return m.notice_backup_failed();
			case 'backup_unavailable':
				return m.notice_backup_unavailable();
		}
	}

	function detail(n: Notice): string {
		if (n.kind === 'loan_due' || n.kind === 'loan_overdue') {
			const days = daysBetween(todayIso, n.due_on!);
			const when =
				days < 0
					? m.loan_overdue_days({ n: -days })
					: days === 0
						? m.loan_due_today()
						: m.loan_due_in({ date: formatDay(n.due_on), n: days });
			return n.person ? `${n.person} · ${when}` : when;
		}
		if (n.kind === 'proposals') return m.notice_proposals({ count: n.count });
		if (n.kind === 'backup_failed') return `${formatDateTime(n.at)} · ${n.detail ?? ''}`;
		return n.detail ?? '';
	}

	const isUrgent = (n: Notice) => n.kind === 'loan_overdue' || n.kind.startsWith('backup_');
</script>

{#if items.length}
	<DropdownMenu.Root>
		<DropdownMenu.Trigger
			class="relative inline-flex size-10 shrink-0 items-center justify-center rounded-full text-on-surface-variant hover:bg-surface-container-low"
			aria-label={m.notices_count({ count: items.length })}
		>
			<Bell size={20} />
			<span
				class="absolute top-1 right-1 flex min-w-4 items-center justify-center rounded-full px-1 text-[0.65rem] leading-4 font-bold {urgent
					? 'bg-error text-on-error'
					: 'bg-accent text-on-accent'}"
				aria-hidden="true"
			>
				{items.length}
			</span>
		</DropdownMenu.Trigger>
		<DropdownMenu.Portal>
			<DropdownMenu.Content
				class="z-50 max-h-[70dvh] w-80 max-w-[calc(100vw-2rem)] overflow-y-auto rounded-md border border-outline-variant bg-surface p-1 shadow-pop"
				sideOffset={6}
				align="end"
			>
				<div class="px-3 py-2 text-label-lg">{m.notices()}</div>
				{#each items as n (n.key)}
					<DropdownMenu.Item
						class="flex cursor-pointer gap-3 rounded-sm px-3 py-2 data-highlighted:bg-surface-container-low"
						onSelect={() => goto(n.path)}
					>
						<span class="mt-0.5 shrink-0 {isUrgent(n) ? 'text-error' : 'text-on-surface-variant'}">
							{#if n.kind === 'proposals'}
								<Inbox size={18} aria-hidden="true" />
							{:else if n.kind.startsWith('backup_')}
								<HardDrive size={18} aria-hidden="true" />
							{:else}
								<BookCheck size={18} aria-hidden="true" />
							{/if}
						</span>
						<span class="flex min-w-0 flex-col">
							<span class="truncate text-body-md text-on-surface">{headline(n)}</span>
							<span class="text-body-sm {isUrgent(n) ? 'text-error' : 'text-on-surface-variant'}">
								{detail(n)}
							</span>
							{#if manyLibraries && n.library_name}
								<span class="truncate text-body-sm text-on-surface-variant">{n.library_name}</span>
							{/if}
						</span>
					</DropdownMenu.Item>
				{/each}
			</DropdownMenu.Content>
		</DropdownMenu.Portal>
	</DropdownMenu.Root>
{/if}
