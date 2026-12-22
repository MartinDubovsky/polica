/**
 * The audiobook player. One for the whole app: it keeps playing while the user
 * moves between the screens or reads the book.
 */
import { api, client, mediaUrl, type Schemas } from './api/client.ts';
import { fileUrl } from './files.ts';
import { errorMessage } from './i18n.ts';
import { m } from './paraglide/messages.js';
import { PlaceKeeper } from './reader/progress.ts';
import { toast } from './toasts.svelte.ts';

type Book = Schemas['OpenBookOut'];
export type Chapter = {
	title: string;
	/** index of the file, and seconds from its start */
	part: number;
	start: number;
	/** seconds from the start of the book */
	from: number;
	length: number;
};
type Sleep = { kind: 'chapter'; end: number } | { kind: 'time'; at: number } | null;

export const BACK = 15;
export const FORWARD = 30;
export const SPEEDS = [0.75, 1, 1.1, 1.25, 1.5, 1.75, 2, 2.5];
/** the sound fades out this many seconds before the sleep timer ends */
const FADE = 8;
const SAVE_EVERY = 15_000;

class Player {
	libraryId = $state('');
	book = $state.raw<Book | null>(null);
	bookmarks = $state.raw<Schemas['BookmarkOut'][]>([]);
	/** the user wants it to play (it may still be loading) */
	playing = $state(false);
	loading = $state(false);
	speed = $state(1);
	sleep = $state.raw<Sleep>(null);
	/** seconds left on the sleep timer */
	sleepLeft = $state<number | null>(null);
	/** the last part has been heard to its end */
	ended = $state(false);
	/** the large player is open */
	expanded = $state(false);

	#part = $state(0);
	#time = $state(0);
	#audio: HTMLAudioElement | null = null;
	#keeper: PlaceKeeper | null = null;
	/** where to continue once the file has loaded */
	#seek: number | null = null;
	#paused = 0;
	#opening = 0;

	#offsets = $derived.by(() => {
		let sum = 0;
		return (this.book?.parts ?? []).map((p) => (sum += p.duration_seconds ?? 0));
	});
	#start = (part: number) => (part > 0 ? (this.#offsets[part - 1] ?? 0) : 0);

	total = $derived(this.#offsets.at(-1) ?? 0);
	/** seconds from the start of the book */
	at = $derived(Math.min(this.#start(this.#part) + this.#time, this.total || Infinity));

	chapters: Chapter[] = $derived.by(() => {
		const parts = this.book?.parts ?? [];
		const found = parts.flatMap((p, part) => {
			const inside = p.chapters.length
				? p.chapters
				: [{ title: p.title ?? p.original_name ?? '', start: 0 }];
			return inside.map((c) => ({ title: c.title ?? '', start: c.start, part }));
		});
		return found.map((c, i) => {
			const from = this.#start(c.part) + c.start;
			const next = found[i + 1];
			const to = next ? this.#start(next.part) + next.start : this.total;
			return {
				...c,
				title: c.title.trim() || m.player_part({ number: i + 1 }),
				from,
				length: Math.max(0, to - from)
			};
		});
	});
	chapterIndex = $derived(
		Math.max(
			0,
			this.chapters.findLastIndex((c) => c.from <= this.at + 0.25)
		)
	);
	chapter = $derived(this.chapters[this.chapterIndex]);

	#element(): HTMLAudioElement {
		if (this.#audio) return this.#audio;
		const audio = new Audio();
		audio.preload = 'auto';
		audio.addEventListener('loadedmetadata', () => {
			audio.playbackRate = this.speed;
			if (this.#seek !== null) audio.currentTime = this.#seek;
			this.#seek = null;
		});
		audio.addEventListener('timeupdate', () => {
			if (this.#seek !== null || !this.book || !audio.src) return;
			this.#time = audio.currentTime;
			if (!audio.paused) this.#save();
			this.#watchSleep();
		});
		audio.addEventListener('playing', () => (this.loading = false));
		audio.addEventListener('waiting', () => (this.loading = true));
		audio.addEventListener('canplay', () => (this.loading = false));
		audio.addEventListener('play', () => (this.playing = true));
		audio.addEventListener('pause', () => {
			// the end of one part is not the end of the book
			if (audio.ended) return;
			this.playing = false;
			this.#paused = Date.now();
			void this.#keeper?.flush();
			this.#session();
		});
		audio.addEventListener('ended', () => this.#next());
		audio.addEventListener('error', () => {
			if (!this.book || !audio.getAttribute('src')) return;
			this.playing = this.loading = false;
			// a later "play" loads the file again from the same place
			this.#seek ??= this.#time;
			toast(m.player_failed(), { tone: 'error' });
		});
		document.addEventListener('visibilitychange', () => {
			if (document.visibilityState === 'hidden') void this.#keeper?.flush();
		});
		window.addEventListener('pagehide', () => void this.#keeper?.flush());
		return (this.#audio = audio);
	}

	/**
	 * Play a book. `track` starts with this file, unless the place is in it;
	 * otherwise the book continues where the user stopped.
	 */
	async open(libraryId: string, fileId: string, track = false): Promise<void> {
		const audio = this.#element();
		if (this.book?.parts.some((p) => p.id === fileId)) {
			const part = this.book.parts.findIndex((p) => p.id === fileId);
			if (track && part !== this.#part) this.seek(this.#start(part));
			if (!track) this.expanded = true;
			return this.play();
		}
		this.close();
		// iPhone allows sound only to an element that was touched by a click
		audio.load();
		const mine = ++this.#opening;
		this.loading = true;
		let book: Book;
		try {
			book = await api(
				client.GET('/api/v1/libraries/{library_id}/files/{file_id}/open', {
					params: { path: { library_id: libraryId, file_id: fileId } }
				})
			);
		} catch (e) {
			if (mine === this.#opening) this.loading = false;
			toast(errorMessage(e), { tone: 'error' });
			return;
		}
		if (mine !== this.#opening) return;
		this.libraryId = libraryId;
		this.book = book;
		this.bookmarks = book.bookmarks;
		this.ended = false;
		this.speed = book.position?.speed ?? 1;
		this.#keeper = new PlaceKeeper(libraryId, book.position, SAVE_EVERY);
		const place = book.position;
		const here = place && (!track || place.file_id === fileId);
		const part = Math.max(
			0,
			book.parts.findIndex((p) => p.id === (here ? place.file_id : track ? fileId : null))
		);
		const seconds = here ? Number(place.locator) || 0 : 0;
		// a finished book starts again
		if (here && place.fraction >= 0.999) this.#load(0, 0);
		else this.#load(part, seconds);
		this.play();
	}

	#load(part: number, seconds: number): void {
		const audio = this.#element();
		this.#part = part;
		this.#time = this.#seek = seconds;
		this.loading = true;
		audio.src = fileUrl(this.libraryId, this.book!.parts[part]!.id);
	}

	play(): void {
		const audio = this.#element();
		if (!this.book) return;
		if (this.ended) this.seek(0);
		this.ended = false;
		if (audio.error) this.#load(this.#part, this.#time);
		this.playing = true;
		audio.play().catch((e: DOMException) => {
			// a new file interrupts the previous "play"; anything else means silence
			if (e.name !== 'AbortError') this.playing = false;
		});
		if (this.#paused && Date.now() - this.#paused > 60_000) void this.#elsewhere();
		this.#paused = 0;
		this.#session();
	}

	pause(): void {
		this.playing = false;
		this.#audio?.pause();
	}
	toggle(): void {
		if (this.playing) this.pause();
		else this.play();
	}

	/** Move to a place counted from the start of the book. */
	seek(at: number): void {
		if (!this.book) return;
		const to = Math.min(Math.max(0, at), Math.max(0, this.total - 0.5));
		let part = this.#offsets.findIndex((end) => to < end);
		if (part < 0) part = this.book.parts.length - 1;
		const seconds = to - this.#start(part);
		this.ended = false;
		if (part !== this.#part || this.#audio?.error) {
			const go = this.playing;
			this.#load(part, seconds);
			if (go) this.play();
		} else {
			this.#time = seconds;
			// before the file has loaded, only remember it
			if (this.#audio && this.#audio.readyState > 0) this.#audio.currentTime = seconds;
			else this.#seek = seconds;
		}
		if (this.sleep?.kind === 'chapter') this.setSleep('chapter');
		this.#save();
		this.#session();
	}
	skip(seconds: number): void {
		this.seek(this.at + seconds);
	}
	nextChapter(): void {
		const next = this.chapters[this.chapterIndex + 1];
		if (next) this.seek(next.from);
	}
	/** Back to the start of the chapter; right after it, to the one before. */
	previousChapter(): void {
		const c = this.chapter;
		if (!c) return;
		const before = this.chapters[this.chapterIndex - 1];
		this.seek(this.at - c.from < 4 && before ? before.from : c.from);
	}

	setSpeed(speed: number): void {
		this.speed = speed;
		if (this.#audio) this.#audio.playbackRate = this.#audio.defaultPlaybackRate = speed;
		this.#save();
		this.#session();
	}

	setSleep(to: number | 'chapter' | null): void {
		if (this.#audio) this.#audio.volume = 1;
		const c = this.chapter;
		if (to === null || (to === 'chapter' && !c)) this.sleep = null;
		else if (to === 'chapter') this.sleep = { kind: 'chapter', end: c!.from + c!.length };
		else this.sleep = { kind: 'time', at: Date.now() + to * 60_000 };
		this.sleepLeft = null;
		this.#watchSleep();
	}

	#watchSleep(): void {
		const s = this.sleep;
		if (!s) return;
		const left = s.kind === 'time' ? (s.at - Date.now()) / 1000 : (s.end - this.at) / this.speed;
		// the sound may stop a moment early, never in the middle of the next chapter
		if (left <= (s.kind === 'chapter' ? 0.3 : 0)) {
			this.setSleep(null);
			this.pause();
			return;
		}
		this.sleepLeft = left;
		if (this.#audio && s.kind === 'time') this.#audio.volume = Math.min(1, left / FADE);
	}

	#next(): void {
		if (this.sleep?.kind === 'chapter' && this.sleep.end <= this.#offsets[this.#part]! + 0.5) {
			this.setSleep(null);
			this.playing = false;
		}
		const last = this.#part + 1 >= (this.book?.parts.length ?? 0);
		if (!last) {
			const go = this.playing;
			this.#load(this.#part + 1, 0);
			if (go) this.play();
			return;
		}
		this.playing = false;
		this.expanded = true;
		this.#time = this.book?.parts[this.#part]?.duration_seconds ?? this.#time;
		this.#save();
		this.#session();
		// the offer to finish the book needs its reading, which the last place may create
		const { book } = this;
		void this.#keeper?.flush().then(() => (this.ended = this.book === book && !this.playing));
	}

	#save(): void {
		const file = this.book?.parts[this.#part];
		if (!file) return;
		this.#keeper?.put({
			file: file.id,
			locator: this.#time.toFixed(2),
			fraction: this.total ? this.at / this.total : 0,
			speed: this.speed
		});
	}

	/** Another device has moved on meanwhile: offer to go there. */
	async #elsewhere(): Promise<void> {
		const { book } = this;
		const now = await this.#keeper?.elsewhere(book!.file.id);
		if (!now || this.book !== book) return;
		toast(m.reader_elsewhere({ percent: `${Math.round(now.fraction * 100)} %` }), {
			ms: 15_000,
			action: {
				label: m.reader_elsewhere_go(),
				run: () => {
					const part = this.book?.parts.findIndex((p) => p.id === now.file_id) ?? -1;
					if (part >= 0) this.seek(this.#start(part) + Number(now.locator));
				}
			}
		});
	}

	async addBookmark(): Promise<void> {
		const file = this.book?.parts[this.#part];
		if (!file) return;
		const made = await api(
			client.POST('/api/v1/libraries/{library_id}/files/{file_id}/bookmarks', {
				params: { path: { library_id: this.libraryId, file_id: file.id } },
				body: {
					locator: this.#time.toFixed(2),
					fraction: this.total ? Math.min(1, this.at / this.total) : 0,
					label: (this.chapter?.title ?? '').slice(0, 300)
				}
			})
		);
		this.bookmarks = [...this.bookmarks.filter((b) => b.id !== made.id), made];
	}
	async removeBookmark(id: string): Promise<void> {
		await api(
			client.DELETE('/api/v1/libraries/{library_id}/bookmarks/{bookmark_id}', {
				params: { path: { library_id: this.libraryId, bookmark_id: id } }
			})
		);
		this.bookmarks = this.bookmarks.filter((b) => b.id !== id);
	}
	/** Where a bookmark is, in seconds from the start of the book. */
	bookmarkAt(b: { file_id: string; locator: string }): number {
		const part = this.book?.parts.findIndex((p) => p.id === b.file_id) ?? -1;
		return part < 0 ? 0 : this.#start(part) + Number(b.locator);
	}

	/** Stop and put the player away. */
	close(): void {
		this.#opening++;
		this.setSleep(null);
		this.#audio?.pause();
		this.#keeper?.stop();
		this.#keeper = null;
		this.playing = this.loading = this.expanded = this.ended = false;
		this.book = null;
		this.#part = this.#time = this.#paused = 0;
		this.#seek = null;
		this.#shown = '';
		this.#audio?.removeAttribute('src');
		if ('mediaSession' in navigator) {
			navigator.mediaSession.metadata = null;
			navigator.mediaSession.playbackState = 'none';
		}
	}

	#shown = '';
	/** What the lock screen, headphones and the keyboard show and control. */
	#session(): void {
		if (!('mediaSession' in navigator) || !this.book) return;
		const ms = navigator.mediaSession;
		const { work } = this.book;
		const c = this.chapter;
		const key = `${work.id}/${this.chapterIndex}`;
		if (this.#shown !== key) {
			this.#shown = key;
			ms.metadata = new MediaMetadata({
				title: this.chapters.length > 1 && c ? c.title : work.title,
				artist: work.authors.join(', '),
				album: work.title,
				artwork: work.cover_id
					? [{ src: mediaUrl(this.libraryId, work.cover_id, '400'), sizes: '400x600' }]
					: []
			});
			const on = (name: MediaSessionAction, run: MediaSessionActionHandler | null) => {
				try {
					ms.setActionHandler(name, run);
				} catch {
					// an action this browser does not know
				}
			};
			// iPhone shows either skipping or chapters; skipping is used far more
			const apple = /iPhone|iPad|Macintosh.*Mobile/.test(navigator.userAgent);
			const many = this.chapters.length > 1 && !apple;
			on('play', () => this.play());
			on('pause', () => this.pause());
			on('seekbackward', (d) => this.skip(-(d.seekOffset ?? BACK)));
			on('seekforward', (d) => this.skip(d.seekOffset ?? FORWARD));
			on('previoustrack', many ? () => this.previousChapter() : null);
			on('nexttrack', many ? () => this.nextChapter() : null);
			on('seekto', (d) => {
				if (d.seekTime != null) this.seek((this.chapter?.from ?? 0) + d.seekTime);
			});
		}
		ms.playbackState = this.playing ? 'playing' : 'paused';
		if (c && c.length > 0)
			ms.setPositionState?.({
				duration: c.length,
				position: Math.min(c.length, Math.max(0, this.at - c.from)),
				playbackRate: this.speed
			});
	}

	/** Called when another chapter begins. */
	refresh(): void {
		this.#session();
	}
}

export const player = new Player();
