<script lang="ts">
	import Search from '@lucide/svelte/icons/search';
	import { goto } from '$app/navigation';
	import { page } from '$app/state';
	import { api, client, type Schemas } from '#lib/api/client.ts';
	import { m } from '#lib/paraglide/messages.js';
	import Cover from './Cover.svelte';

	/**
	 * Global search (Ctrl+K or /): suggestions for works, authors, series,
	 * shelves and lists; Enter without a suggestion searches the library.
	 */
	let { libraryId }: { libraryId: string } = $props();

	type Option = {
		key: string;
		group: string;
		label: string;
		detail?: string;
		href: string;
		card?: Schemas['WorkCard'];
	};

	const base = $derived(`/l/${libraryId}`);
	let input: HTMLInputElement | undefined = $state();
	// `q` is the library search only on the library page (other pages, e.g. notes, have their own)
	const urlText = () => (page.url.pathname === base ? (page.url.searchParams.get('q') ?? '') : '');
	let text = $state(urlText());
	let result = $state<Schemas['SearchResult'] | null>(null);
	let open = $state(false);
	let active = $state(-1);
	const uid = $props.id();

	$effect(() => {
		// keep the box in sync when navigating (e.g. back button)
		text = urlText();
	});

	const options = $derived.by<Option[]>(() => {
		if (!result) return [];
		const r = result;
		return [
			...r.works.map((w) => ({
				key: `w${w.id}`,
				group: m.search_group_books(),
				label: w.title,
				detail: w.authors.join(', '),
				href: `${base}/works/${w.id}`,
				card: w
			})),
			...r.creators.map((c) => ({
				key: `c${c.id}`,
				group: m.search_group_authors(),
				label: c.name,
				href: `${base}?author=${c.id}`
			})),
			...r.series.map((s) => ({
				key: `s${s.id}`,
				group: m.search_group_series(),
				label: s.name,
				href: `${base}?series=${s.id}`
			})),
			...r.shelves.map((s) => ({
				key: `p${s.id}`,
				group: m.search_group_shelves(),
				label: s.name,
				detail: s.detail ?? undefined,
				href: `${base}?shelf=${s.id}`
			})),
			...r.lists.map((l) => ({
				key: `l${l.id}`,
				group: m.search_group_lists(),
				label: l.name,
				href: `${base}?list=${l.id}&sort=list`
			}))
		];
	});

	let timer: ReturnType<typeof setTimeout> | undefined;
	let seq = 0;
	function suggest() {
		clearTimeout(timer);
		const q = text.trim();
		if (!q) {
			result = null;
			return;
		}
		timer = setTimeout(async () => {
			const n = ++seq;
			const r = await api(
				client.GET('/api/v1/libraries/{library_id}/search', {
					params: { path: { library_id: libraryId }, query: { q } }
				})
			).catch(() => null);
			if (n !== seq) return;
			result = r;
			active = -1;
			open = true;
		}, 150);
	}

	function searchAll() {
		const q = text.trim();
		const onLibrary = page.url.pathname === base;
		const url = new URL(onLibrary ? page.url.href : base, page.url.origin);
		if (q) url.searchParams.set('q', q);
		else url.searchParams.delete('q');
		open = false;
		void goto(url.pathname + url.search, { replace: onLibrary });
	}

	function choose(o: Option) {
		open = false;
		text = '';
		result = null;
		input?.blur();
		void goto(o.href);
	}

	function onkeydown(e: KeyboardEvent) {
		if (e.key === 'ArrowDown' && options.length) {
			e.preventDefault();
			open = true;
			active = (active + 1) % options.length;
		} else if (e.key === 'ArrowUp' && options.length) {
			e.preventDefault();
			active = active <= 0 ? options.length - 1 : active - 1;
		} else if (e.key === 'Enter') {
			e.preventDefault();
			if (open && options[active]) choose(options[active]!);
			else searchAll();
		} else if (e.key === 'Escape') {
			open = false;
		}
	}

	function onwindowkey(e: KeyboardEvent) {
		const target = e.target as HTMLElement;
		const typing =
			['INPUT', 'TEXTAREA', 'SELECT'].includes(target.tagName) || target.isContentEditable;
		if ((e.key === 'k' && (e.ctrlKey || e.metaKey)) || (e.key === '/' && !typing)) {
			e.preventDefault();
			input?.focus();
			input?.select();
		}
	}
</script>

<svelte:window onkeydown={onwindowkey} />

<div role="search" class="relative ml-auto w-full max-w-md">
	<Search
		size={18}
		class="pointer-events-none absolute top-1/2 left-3 -translate-y-1/2 text-on-surface-variant"
		aria-hidden="true"
	/>
	<input
		bind:this={input}
		class="input rounded-full pl-10"
		type="search"
		role="combobox"
		placeholder={m.search_placeholder()}
		aria-label={m.search_placeholder()}
		aria-expanded={open && options.length > 0}
		aria-controls="{uid}-list"
		aria-autocomplete="list"
		aria-activedescendant={open && active >= 0 ? `${uid}-${active}` : undefined}
		bind:value={text}
		oninput={suggest}
		onfocus={() => result && (open = true)}
		onblur={() => setTimeout(() => (open = false), 150)}
		{onkeydown}
	/>
	<kbd
		class="pointer-events-none absolute top-1/2 right-3 hidden -translate-y-1/2 rounded-sm border border-outline-variant px-1.5 text-label-sm text-on-surface-variant md:block"
	>
		Ctrl K
	</kbd>
	{#if open && result}
		<div
			class="absolute inset-x-0 top-full z-50 mt-2 max-h-[70dvh] overflow-y-auto rounded-lg border border-outline-variant bg-surface p-1.5 shadow-pop animate-enter"
		>
			<ul id="{uid}-list" role="listbox" aria-label={m.search_placeholder()}>
				{#each options as o, i (o.key)}
					{#if i === 0 || options[i - 1]!.group !== o.group}
						<li
							role="presentation"
							class="px-3 pt-2 pb-1 text-label-sm text-on-surface-variant uppercase"
						>
							{o.group}
						</li>
					{/if}
					<!-- keyboard is handled by the combobox input -->
					<!-- svelte-ignore a11y_click_events_have_key_events -->
					<li
						id="{uid}-{i}"
						role="option"
						aria-selected={i === active}
						class="flex cursor-pointer items-center gap-3 rounded-[10px] px-3 py-1.5 {i === active
							? 'bg-surface-container-low'
							: ''}"
						onmousedown={(e) => e.preventDefault()}
						onclick={() => choose(o)}
						onmouseenter={() => (active = i)}
					>
						{#if o.card}
							<Cover
								{libraryId}
								coverId={o.card.cover_id}
								title={o.card.title}
								size="200"
								class="w-7 shrink-0"
							/>
						{/if}
						<span class="min-w-0">
							<span class="block truncate text-body-md text-on-surface">{o.label}</span>
							{#if o.detail}
								<span class="block truncate text-body-sm text-on-surface-variant">{o.detail}</span>
							{/if}
						</span>
					</li>
				{/each}
			</ul>
			<button
				class="mt-1 w-full rounded-[10px] px-3 py-2 text-left text-label-lg text-primary-deep hover:bg-surface-container-low"
				onmousedown={(e) => e.preventDefault()}
				onclick={searchAll}
			>
				{options.length
					? m.search_all_books({ count: result.work_total, q: text.trim() })
					: m.search_nothing({ q: text.trim() })}
			</button>
		</div>
	{/if}
</div>
