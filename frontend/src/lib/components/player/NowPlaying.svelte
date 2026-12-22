<script lang="ts">
	import Bookmark from '@lucide/svelte/icons/bookmark';
	import BookmarkPlus from '@lucide/svelte/icons/bookmark-plus';
	import Check from '@lucide/svelte/icons/check';
	import ChevronDown from '@lucide/svelte/icons/chevron-down';
	import Gauge from '@lucide/svelte/icons/gauge';
	import List from '@lucide/svelte/icons/list';
	import Moon from '@lucide/svelte/icons/moon';
	import Pause from '@lucide/svelte/icons/pause';
	import Play from '@lucide/svelte/icons/play';
	import SkipBack from '@lucide/svelte/icons/skip-back';
	import SkipForward from '@lucide/svelte/icons/skip-forward';
	import Trash from '@lucide/svelte/icons/trash';
	import { Dialog, DropdownMenu } from 'bits-ui';
	import { tick } from 'svelte';
	import { api, client, type Schemas } from '#lib/api/client.ts';
	import { clock } from '#lib/files.ts';
	import { errorMessage, formatNumber } from '#lib/i18n.ts';
	import { canEdit } from '#lib/library.svelte.ts';
	import { m } from '#lib/paraglide/messages.js';
	import { BACK, FORWARD, player, SPEEDS } from '#lib/player.svelte.ts';
	import { toast } from '#lib/toasts.svelte.ts';
	import Cover from '../Cover.svelte';
	import FinishReading from '../FinishReading.svelte';
	import Segmented from '../Segmented.svelte';
	import Skip from './Skip.svelte';

	/** The large player. The top shows the cover or the lists; the controls never move. */
	let list = $state(false);
	let tab = $state<'chapters' | 'bookmarks'>('chapters');
	const work = $derived(player.book?.work);
	const chapter = $derived(player.chapter);
	const inside = $derived(chapter ? Math.max(0, player.at - chapter.from) : player.at);
	const length = $derived(chapter?.length ?? player.total);
	const speedLabel = (v: number) => `${formatNumber(v)}×`;
	const bookmarks = $derived(
		player.bookmarks.map((b) => ({ ...b, at: player.bookmarkAt(b) })).sort((a, b) => a.at - b.at)
	);

	let sliding = $state<number | null>(null);
	const failed = (e: unknown) => toast(errorMessage(e), { tone: 'error' });
	async function bookmark() {
		try {
			await player.addBookmark();
			toast(m.player_bookmarked({ time: clock(player.at) }));
		} catch (e) {
			failed(e);
		}
	}

	// heard to the end: offer to write it down
	let reading = $state.raw<Schemas['ReadingOut'] | null>(null);
	$effect(() => {
		if (!player.ended || !canEdit()) return void (reading = null);
		const { book, libraryId } = player;
		api(
			client.GET('/api/v1/libraries/{library_id}/files/{file_id}/open', {
				params: { path: { library_id: libraryId, file_id: book!.file.id } }
			})
		)
			.then((now) => (reading = player.ended ? now.reading : null))
			.catch(() => {});
	});

	$effect(() => {
		if (list && tab === 'chapters')
			void tick().then(() =>
				document.querySelector('[data-now="true"]')?.scrollIntoView({ block: 'center' })
			);
	});

	function onkeydown(e: KeyboardEvent) {
		const t = e.target as HTMLElement;
		if (t.closest('input, [role="menu"], [role="tablist"], [role="radiogroup"]')) return;
		if (e.key === 'ArrowLeft') player.skip(-BACK);
		else if (e.key === 'ArrowRight') player.skip(FORWARD);
		else if (e.key === ' ' && !t.closest('button, a')) player.toggle();
		else return;
		e.preventDefault();
	}
</script>

<Dialog.Root bind:open={player.expanded}>
	<Dialog.Portal>
		<Dialog.Overlay class="fixed inset-0 z-40 bg-on-surface/30 backdrop-blur-[2px] animate-enter" />
		<Dialog.Content
			class="fixed inset-0 z-50 flex flex-col bg-surface pt-[env(safe-area-inset-top)] pb-[env(safe-area-inset-bottom)] text-on-surface animate-enter sm:inset-auto sm:top-1/2 sm:left-1/2 sm:h-[min(46rem,94dvh)] sm:w-[27rem] sm:-translate-x-1/2 sm:-translate-y-1/2 sm:rounded-lg sm:border sm:border-outline-variant sm:shadow-pop"
			{onkeydown}
		>
			{#if player.book && work}
				<div class="flex h-14 shrink-0 items-center gap-1 px-2">
					<Dialog.Close class="btn-icon" aria-label={m.player_minimize()}>
						<ChevronDown size={24} />
					</Dialog.Close>
					<Dialog.Title class="min-w-0 flex-1 truncate text-center font-headline text-title-md">
						<a
							class="hover:underline"
							href="/l/{player.libraryId}/works/{work.id}"
							onclick={() => (player.expanded = false)}
						>
							{work.title}
						</a>
					</Dialog.Title>
					<button
						class="btn-icon {list ? 'bg-primary-tint text-on-primary-tint' : ''}"
						aria-label={m.player_chapters()}
						title={m.player_chapters()}
						aria-pressed={list}
						onclick={() => (list = !list)}
					>
						<List size={20} />
					</button>
				</div>

				<div class="flex min-h-0 flex-1 flex-col">
					{#if reading}
						<div class="m-auto w-full p-6">
							<FinishReading
								libraryId={player.libraryId}
								{reading}
								onclose={() => (reading = null)}
							/>
						</div>
					{:else if list}
						<div class="shrink-0 px-5 pb-2">
							<Segmented
								tabs
								label={m.player_chapters()}
								value={tab}
								options={[
									{ value: 'chapters', label: m.player_chapters_tab() },
									{ value: 'bookmarks', label: m.reader_tab_bookmarks() }
								]}
								onchange={(v) => (tab = v)}
							/>
						</div>
						<ul class="min-h-0 flex-1 overflow-y-auto px-2 pb-2">
							{#if tab === 'chapters'}
								{#each player.chapters as c, i (i)}
									{@const now = i === player.chapterIndex}
									<li>
										<button
											class="flex min-h-11 w-full items-center gap-3 rounded-md px-3 py-1.5 text-left text-body-lg hover:bg-surface-container-low {now
												? 'bg-primary-tint font-semibold text-on-primary-tint'
												: ''}"
											aria-current={now ? 'true' : undefined}
											data-now={now}
											onclick={() => player.seek(c.from)}
										>
											<span class="min-w-0 flex-1">{c.title}</span>
											<span class="text-body-sm tabular-nums">{clock(c.length)}</span>
										</button>
									</li>
								{/each}
							{:else}
								{#each bookmarks as b (b.id)}
									<li class="flex items-center">
										<button
											class="flex min-h-11 min-w-0 flex-1 items-center gap-3 rounded-md px-3 py-1.5 text-left text-body-lg hover:bg-surface-container-low"
											onclick={() => player.seek(b.at)}
										>
											<Bookmark size={16} class="shrink-0 text-primary-deep" aria-hidden="true" />
											<span class="min-w-0 flex-1 truncate">{b.label}</span>
											<span class="text-body-sm text-on-surface-variant tabular-nums">
												{clock(b.at)}
											</span>
										</button>
										<button
											class="btn-icon"
											aria-label="{m.delete()}: {b.label} {clock(b.at)}"
											onclick={() => player.removeBookmark(b.id).catch(failed)}
										>
											<Trash size={16} />
										</button>
									</li>
								{:else}
									<li class="px-3 py-6 text-body-md text-on-surface-variant">
										{m.player_no_bookmarks()}
									</li>
								{/each}
							{/if}
						</ul>
					{:else}
						<div class="@container-[size] flex min-h-0 flex-1 items-center justify-center p-4">
							<Cover
								libraryId={player.libraryId}
								coverId={work.cover_id}
								title={work.title}
								class="w-[min(70cqw,66cqh)]"
							/>
						</div>
					{/if}
				</div>

				<div class="flex shrink-0 flex-col gap-3 px-5 pt-2 pb-5">
					<div class="text-center">
						<p class="truncate text-title-md">
							{player.chapters.length > 1 ? chapter?.title : work.title}
						</p>
						<p class="truncate text-body-md text-on-surface-variant">{work.authors.join(', ')}</p>
					</div>
					<div>
						<input
							type="range"
							class="h-8 w-full accent-primary-deep"
							min="0"
							max={Math.max(1, Math.round(length))}
							step="1"
							value={sliding ?? inside}
							aria-label={m.player_place()}
							aria-valuetext="{clock(sliding ?? inside)} / {clock(length)}"
							oninput={(e) => (sliding = e.currentTarget.valueAsNumber)}
							onchange={() => {
								if (sliding !== null) player.seek((chapter?.from ?? 0) + sliding);
								sliding = null;
							}}
						/>
						<div class="flex justify-between text-body-sm text-on-surface-variant tabular-nums">
							<span>{clock(sliding ?? inside)}</span>
							<span>
								{m.player_left({ time: clock((player.total - player.at) / player.speed) })}
							</span>
							<span>−{clock(length - (sliding ?? inside))}</span>
						</div>
					</div>
					<div class="flex items-center justify-between">
						<button
							class="btn-icon size-12"
							aria-label={m.player_previous_chapter()}
							title={m.player_previous_chapter()}
							onclick={() => player.previousChapter()}
						>
							<SkipBack size={22} fill="currentColor" />
						</button>
						<Skip seconds={-BACK} large />
						<button
							class="inline-flex size-17 items-center justify-center rounded-full bg-primary-deep text-on-primary-deep shadow-pop"
							aria-label={player.playing ? m.player_pause() : m.player_play()}
							aria-busy={player.loading && player.playing}
							onclick={() => player.toggle()}
						>
							{#if player.playing}<Pause size={30} fill="currentColor" />{:else}<Play
									size={30}
									fill="currentColor"
									class="translate-x-0.5"
								/>{/if}
						</button>
						<Skip seconds={FORWARD} large />
						<button
							class="btn-icon size-12"
							aria-label={m.player_next_chapter()}
							title={m.player_next_chapter()}
							disabled={player.chapterIndex + 1 >= player.chapters.length}
							onclick={() => player.nextChapter()}
						>
							<SkipForward size={22} fill="currentColor" />
						</button>
					</div>
					<div class="grid grid-cols-3 gap-2">
						<DropdownMenu.Root>
							<DropdownMenu.Trigger
								class="btn-ghost justify-center px-2 tabular-nums"
								aria-label="{m.player_speed()}: {speedLabel(player.speed)}"
							>
								<Gauge size={18} aria-hidden="true" />{speedLabel(player.speed)}
							</DropdownMenu.Trigger>
							<DropdownMenu.Portal>
								<DropdownMenu.Content class="menu min-w-36" sideOffset={6}>
									{#each SPEEDS as v (v)}
										<DropdownMenu.Item
											class="menu-item justify-between tabular-nums pointer-coarse:min-h-11"
											onSelect={() => player.setSpeed(v)}
										>
											{speedLabel(v)}
											{#if v === player.speed}<Check size={16} aria-hidden="true" />{/if}
										</DropdownMenu.Item>
									{/each}
								</DropdownMenu.Content>
							</DropdownMenu.Portal>
						</DropdownMenu.Root>
						<DropdownMenu.Root>
							<DropdownMenu.Trigger
								class="btn-ghost justify-center px-2 tabular-nums {player.sleep
									? 'bg-primary-tint text-on-primary-tint'
									: ''}"
								aria-label={m.player_sleep()}
							>
								<Moon size={18} aria-hidden="true" />
								{player.sleep && player.sleepLeft !== null
									? clock(player.sleepLeft)
									: m.player_sleep_short()}
							</DropdownMenu.Trigger>
							<DropdownMenu.Portal>
								<DropdownMenu.Content class="menu" sideOffset={6}>
									{#if player.sleep}
										<DropdownMenu.Item
											class="menu-item pointer-coarse:min-h-11"
											onSelect={() => player.setSleep(null)}
										>
											{m.player_sleep_off()}
										</DropdownMenu.Item>
									{/if}
									<DropdownMenu.Item
										class="menu-item pointer-coarse:min-h-11"
										onSelect={() => player.setSleep('chapter')}
									>
										{m.player_sleep_chapter()}
									</DropdownMenu.Item>
									{#each [5, 10, 15, 30, 45, 60] as minutes (minutes)}
										<DropdownMenu.Item
											class="menu-item tabular-nums pointer-coarse:min-h-11"
											onSelect={() => player.setSleep(minutes)}
										>
											{m.player_minutes({ minutes })}
										</DropdownMenu.Item>
									{/each}
								</DropdownMenu.Content>
							</DropdownMenu.Portal>
						</DropdownMenu.Root>
						<button class="btn-ghost justify-center px-2" onclick={bookmark}>
							<BookmarkPlus size={18} aria-hidden="true" />{m.reader_bookmark()}
						</button>
					</div>
				</div>
			{/if}
		</Dialog.Content>
	</Dialog.Portal>
</Dialog.Root>
