/**
 * What the reader page needs from a book, whatever its format. An engine draws
 * the book into an element; the page around it (bars, panels, notes) is shared.
 *
 * A locator is a place that survives another font size or screen: an EPUB CFI,
 * or `page:<n>` in a PDF.
 */
import type { ReaderSettings } from './settings.svelte.ts';

export type Place = {
	locator: string;
	/** of the whole book, up to the end of the page shown */
	fraction: number;
	chapter: string | null;
	/** page of a PDF */
	page?: number;
	pages?: number;
	/** minutes to the end of the chapter, a guess from its length */
	minutes?: number;
};

export type Entry = { id: number; label: string; level: number; target: string };
export type Hit = { where: string; pre: string; match: string; post: string; target: string };
export type Selected = { text: string; locator: string; page: string | null };
export type Mark = { id: string; locator: string; color: string };
export type Zone = 'left' | 'middle' | 'right';

export type Handlers = {
	onplace: (p: Place) => void;
	onselect: (s: Selected | null) => void;
	/** a highlight was tapped */
	onmark: (id: string) => void;
	ontap: (zone: Zone) => void;
	/** a link inside the book is about to be followed */
	onjump: () => void;
	onkey: (e: KeyboardEvent) => void;
};

export interface Engine {
	readonly contents: Entry[];
	/** pages with a fixed look (PDF, picture books): no font settings */
	readonly fixed: boolean;
	goTo(target: string): Promise<void>;
	goToFraction(f: number): Promise<void>;
	next(): void;
	prev(): void;
	left(): void;
	right(): void;
	apply(s: ReaderSettings): void;
	mark(list: Mark[]): void;
	deselect(): void;
	search(query: string): AsyncGenerator<Hit | { progress: number }>;
	clearSearch(): void;
	zoom?(step: 1 | -1): void;
	destroy(): void;
}

export const zoneOf = (x: number, width: number): Zone =>
	x < width * 0.28 ? 'left' : x > width * 0.72 ? 'right' : 'middle';

/** Wheel over a page turns it, once per movement. */
export function wheelTurns(next: () => void, prev: () => void): (e: WheelEvent) => void {
	let last = 0;
	return (e) => {
		if (e.ctrlKey) return;
		const d = Math.abs(e.deltaY) > Math.abs(e.deltaX) ? e.deltaY : e.deltaX;
		if (Math.abs(d) < 8 || e.timeStamp - last < 300) return;
		last = e.timeStamp;
		if (d > 0) next();
		else prev();
	};
}

/** Only web and mail links leave the app, without telling where from. */
export function openExternal(href: string): void {
	if (/^(https?|mailto):/i.test(href)) window.open(href, '_blank', 'noopener,noreferrer');
}
