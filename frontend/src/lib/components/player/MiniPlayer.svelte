<script lang="ts">
	import Pause from '@lucide/svelte/icons/pause';
	import Play from '@lucide/svelte/icons/play';
	import X from '@lucide/svelte/icons/x';
	import { clock } from '#lib/files.ts';
	import { m } from '#lib/paraglide/messages.js';
	import { BACK, FORWARD, player } from '#lib/player.svelte.ts';
	import Cover from '../Cover.svelte';
	import NowPlaying from './NowPlaying.svelte';
	import Skip from './Skip.svelte';

	/** The strip above the bottom bar while an audiobook is open. */
	$effect(() => {
		void player.chapterIndex;
		player.refresh();
	});
</script>

{#if player.book}
	{@const { work } = player.book}
	<section
		data-player
		class="fixed inset-x-0 bottom-[calc(3.5rem+max(0.25rem,env(safe-area-inset-bottom)))] z-20 border-t border-outline-variant bg-surface animate-fade lg:bottom-0 lg:left-56 print:hidden"
		aria-label={m.player_title()}
	>
		<div class="h-0.5 bg-surface-container" aria-hidden="true">
			<div
				class="h-full bg-primary-deep"
				style:width="{player.total ? (player.at / player.total) * 100 : 0}%"
			></div>
		</div>
		<div class="flex h-15 items-center gap-1 pr-1.5 pl-3 md:px-6 2xl:px-8">
			<button
				class="flex min-w-0 flex-1 items-center gap-3 self-stretch text-left"
				aria-label="{m.player_open()}: {work.title}"
				aria-haspopup="dialog"
				onclick={() => (player.expanded = true)}
			>
				<Cover
					libraryId={player.libraryId}
					coverId={work.cover_id}
					title={work.title}
					size="200"
					class="w-8 shrink-0"
				/>
				<span class="min-w-0">
					<span class="block truncate text-label-lg">{work.title}</span>
					<span class="block truncate text-body-sm text-on-surface-variant tabular-nums">
						{player.chapters.length > 1 ? `${player.chapter?.title} · ` : ''}{m.player_left({
							time: clock((player.total - player.at) / player.speed)
						})}
					</span>
				</span>
			</button>
			<span class="hidden sm:flex"><Skip seconds={-BACK} /></span>
			<button
				class="inline-flex size-11 shrink-0 items-center justify-center rounded-full bg-primary-deep text-on-primary-deep"
				aria-label={player.playing ? m.player_pause() : m.player_play()}
				onclick={() => player.toggle()}
			>
				{#if player.playing}<Pause size={20} fill="currentColor" />{:else}<Play
						size={20}
						fill="currentColor"
						class="translate-x-px"
					/>{/if}
			</button>
			<Skip seconds={FORWARD} />
			<button class="btn-icon" aria-label={m.player_close()} onclick={() => player.close()}>
				<X size={18} />
			</button>
		</div>
	</section>
	<NowPlaying />
{/if}
