/** Keeps the user's place in a file on the server. */
import { api, client, type Schemas } from '#lib/api/client.ts';
import { m } from '#lib/paraglide/messages.js';
import { toast } from '#lib/toasts.svelte.ts';

export type Saved = Schemas['PositionOut'];
type Place = { file: string; locator: string; fraction: number; speed?: number };

/**
 * Saves the last place `delay` ms after it settles, one request at a time;
 * `flush` sends it at once (the page is being left).
 */
export class PlaceKeeper {
	#library: string;
	#delay: number;
	#next: Place | null = null;
	#timer = 0;
	#sending: Promise<void> | null = null;
	/** what the server has, as far as this device knows */
	last: Saved | null;

	constructor(library: string, last: Saved | null, delay = 1500) {
		this.#library = library;
		this.last = last;
		this.#delay = delay;
	}

	put(place: Place): void {
		const same = this.last?.file_id === place.file && this.last.locator === place.locator;
		if (same && (place.speed ?? this.last?.speed) === this.last?.speed) {
			this.#next = null;
			return;
		}
		this.#next = place;
		// not a debounce: whoever keeps turning pages is saved as well
		this.#timer ||= window.setTimeout(() => void this.flush(), this.#delay);
	}

	/** Resolves when the last known place is on the server (or could not be sent). */
	async flush(): Promise<void> {
		clearTimeout(this.#timer);
		this.#timer = 0;
		if (this.#sending) await this.#sending;
		const place = this.#next;
		if (!place) return;
		this.#next = null;
		this.#sending = this.#send(place);
		await this.#sending;
		this.#sending = null;
		if (this.#next && !this.#timer)
			this.#timer = window.setTimeout(() => void this.flush(), this.#delay * 4);
	}

	async #send(place: Place): Promise<void> {
		try {
			const saved = await api(
				client.PUT('/api/v1/libraries/{library_id}/files/{file_id}/position', {
					params: { path: { library_id: this.#library, file_id: place.file } },
					body: {
						locator: place.locator,
						fraction: Math.min(1, Math.max(0, place.fraction)),
						speed: place.speed
					},
					keepalive: true // survives closing the page
				})
			);
			this.last = saved;
			if (saved.recorded) this.#recorded(saved.recorded as Schemas['ReadingOut']);
		} catch {
			// offline, perhaps: the next page tries again
			this.#next ??= place;
		}
	}

	/** The place on the server when another device has moved it since, else null. */
	async elsewhere(file: string): Promise<Saved | null> {
		if (this.#next || this.#sending) return null;
		const now = await api(
			client.GET('/api/v1/libraries/{library_id}/files/{file_id}/position', {
				params: { path: { library_id: this.#library, file_id: file } }
			})
		).catch(() => null);
		if (!now || this.#next || now.updated_at === this.last?.updated_at) return null;
		const moved = now.locator !== this.last?.locator || now.file_id !== this.last?.file_id;
		this.last = now;
		return moved ? now : null;
	}

	stop(): void {
		void this.flush();
	}

	/** The first real progress in a book writes down a reading; say so, with a way back. */
	#recorded(reading: Schemas['ReadingOut']): void {
		const path = { library_id: this.#library, entity_id: reading.id };
		toast(m.reader_recorded(), {
			action: {
				label: m.undo(),
				run: async () => {
					await api(
						client.DELETE('/api/v1/libraries/{library_id}/readings/{entity_id}', {
							params: { path }
						})
					);
				}
			}
		});
	}
}
