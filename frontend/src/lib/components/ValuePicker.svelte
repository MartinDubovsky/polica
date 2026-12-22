<script lang="ts">
	import X from '@lucide/svelte/icons/x';
	import { api, client } from '#lib/api/client.ts';
	import { genreLabel } from '#lib/i18n.ts';
	import { m } from '#lib/paraglide/messages.js';

	type Option = { value: string; label: string; count?: number; detail?: string };

	/**
	 * Pick several values: typed text narrows the suggestions. Values come from
	 * a fixed list (`options`) or from the library's facets (`facet`).
	 */
	let {
		libraryId,
		facet,
		options,
		values = $bindable([]),
		label,
		id
	}: {
		libraryId: string;
		facet?: 'creator' | 'series' | 'genre' | 'subject' | 'language';
		options?: Option[];
		values?: string[];
		label: string;
		id?: string;
	} = $props();

	let text = $state('');
	let open = $state(false);
	let active = $state(0);
	let suggestions = $state<Option[]>([]);
	let labels = $state<Record<string, string>>({});
	const uid = $props.id();
	const listId = `${uid}-list`;

	// the API names genres by code: they are shown in the user's language
	const named = (o: Option): Option =>
		facet === 'genre' ? { ...o, label: genreLabel(o.value) } : o;

	const labelOf = (v: string) =>
		(facet === 'genre' ? genreLabel(v) : labels[v]) ??
		options?.find((o) => o.value === v)?.label ??
		(facet === 'subject' ? v : '…');

	// labels of values chosen earlier (e.g. from a saved view)
	$effect(() => {
		const missing = values.filter((v) => !(v in labels));
		if (!facet || facet === 'genre' || !missing.length) return;
		void api(
			client.GET('/api/v1/libraries/{library_id}/facets', {
				params: { path: { library_id: libraryId }, query: { field: facet, value: missing } }
			})
		).then((rows) => {
			for (const r of rows) labels[r.value] = r.label;
		});
	});

	let timer: ReturnType<typeof setTimeout> | undefined;
	function refresh() {
		clearTimeout(timer);
		if (options) {
			const t = text.trim().toLocaleLowerCase();
			suggestions = options
				.filter((o) => !values.includes(o.value))
				.filter((o) => !t || o.label.toLocaleLowerCase().includes(t))
				.slice(0, 50);
			return;
		}
		timer = setTimeout(async () => {
			const rows = await api(
				client.GET('/api/v1/libraries/{library_id}/facets', {
					params: {
						path: { library_id: libraryId },
						query: { field: facet!, q: text.trim(), limit: 20 }
					}
				})
			).catch(() => []);
			suggestions = rows.filter((r) => !values.includes(r.value)).map(named);
			for (const r of rows) labels[r.value] = r.label;
			active = 0;
		}, 150);
	}

	function pick(o: Option) {
		labels[o.value] = o.label;
		values = [...values, o.value];
		text = '';
		refresh();
	}

	function remove(v: string) {
		values = values.filter((x) => x !== v);
	}

	function onkeydown(e: KeyboardEvent) {
		if (e.key === 'ArrowDown') {
			e.preventDefault();
			open = true;
			active = Math.min(active + 1, suggestions.length - 1);
		} else if (e.key === 'ArrowUp') {
			e.preventDefault();
			active = Math.max(active - 1, 0);
		} else if (e.key === 'Enter') {
			if (open && suggestions[active]) {
				e.preventDefault();
				pick(suggestions[active]!);
			}
		} else if (e.key === 'Escape' && open) {
			e.stopPropagation();
			open = false;
		} else if (e.key === 'Backspace' && !text && values.length) {
			remove(values[values.length - 1]!);
		}
	}
</script>

<div class="relative">
	<div
		class="flex min-h-11 flex-wrap items-center gap-1.5 rounded-md border border-outline-variant bg-surface px-2 py-1.5 focus-within:border-primary-deep focus-within:ring-2 focus-within:ring-primary/40"
	>
		{#each values as v (v)}
			<span
				class="inline-flex items-center gap-1 rounded-full bg-primary-tint py-0.5 pr-1 pl-2.5 text-label-md text-on-primary-tint"
			>
				{labelOf(v)}
				<button
					type="button"
					class="rounded-full p-0.5 hover:bg-primary/30"
					aria-label={m.remove_value({ value: labelOf(v) })}
					onclick={() => remove(v)}
				>
					<X size={14} aria-hidden="true" />
				</button>
			</span>
		{/each}
		<input
			{id}
			class="min-w-24 flex-1 bg-transparent px-1 py-1 text-body-md outline-none"
			role="combobox"
			aria-label={label}
			aria-expanded={open && suggestions.length > 0}
			aria-controls={listId}
			aria-autocomplete="list"
			aria-activedescendant={open && suggestions[active] ? `${uid}-${active}` : undefined}
			placeholder={values.length ? '' : m.type_to_search()}
			bind:value={text}
			oninput={() => {
				open = true;
				refresh();
			}}
			onfocus={() => {
				open = true;
				refresh();
			}}
			onblur={() => setTimeout(() => (open = false), 150)}
			{onkeydown}
		/>
	</div>
	{#if open && suggestions.length > 0}
		<ul
			id={listId}
			role="listbox"
			class="absolute inset-x-0 top-full z-50 mt-1 max-h-64 overflow-y-auto rounded-md border border-outline-variant bg-surface p-1 shadow-pop"
		>
			{#each suggestions as o, i (o.value)}
				<!-- keyboard is handled by the combobox input -->
				<!-- svelte-ignore a11y_click_events_have_key_events -->
				<li
					id="{uid}-{i}"
					role="option"
					aria-selected={i === active}
					class="flex cursor-pointer items-center justify-between gap-3 rounded-inset px-3 py-2 text-body-md {i ===
					active
						? 'bg-surface-container-low'
						: ''}"
					onmousedown={(e) => e.preventDefault()}
					onclick={() => pick(o)}
					onmouseenter={() => (active = i)}
				>
					<span class="truncate">
						{o.label}{#if o.detail}<span class="text-on-surface-variant"> · {o.detail}</span>{/if}
					</span>
					{#if o.count != null}
						<span class="text-label-sm text-on-surface-variant tabular-nums">{o.count}</span>
					{/if}
				</li>
			{/each}
		</ul>
	{/if}
</div>
