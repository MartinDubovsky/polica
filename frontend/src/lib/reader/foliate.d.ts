/** The parts of foliate-js the reader uses (the package has no types). */
declare module 'foliate-js/view.js' {
	export type FoliateToc = { label?: string; href?: string; subitems?: FoliateToc[] | null };
	export type FoliateBook = {
		dir?: string;
		toc?: FoliateToc[] | null;
		sections: { linear?: string }[];
		transformTarget?: EventTarget;
		destroy?: () => void;
	};
	export type FoliatePlace = {
		fraction?: number;
		cfi: string;
		range?: Range;
		tocItem?: { label?: string } | null;
		time?: { section: number; total: number };
	};
	export type FoliateHit = {
		cfi: string;
		excerpt: { pre: string; match: string; post: string };
	};
	export type FoliateRenderer = HTMLElement & {
		page?: number;
		pages?: number;
		setStyles?: (styles: [string, string]) => void;
	};
	export class View extends HTMLElement {
		book: FoliateBook;
		isFixedLayout: boolean;
		renderer: FoliateRenderer;
		open(book: FoliateBook): Promise<void>;
		close(): void;
		init(o: { lastLocation?: string | null; showTextStart?: boolean }): Promise<void>;
		goTo(target: string | number): Promise<unknown>;
		goToFraction(f: number): Promise<void>;
		goLeft(): Promise<void>;
		goRight(): Promise<void>;
		next(): Promise<void>;
		prev(): Promise<void>;
		getCFI(index: number, range: Range): string;
		resolveNavigation(target: string): { index: number } | undefined;
		addAnnotation(a: { value: string; color?: string }): Promise<unknown>;
		deleteAnnotation(a: { value: string }): Promise<unknown>;
		deselect(): void;
		search(o: {
			query: string;
		}): AsyncGenerator<'done' | { progress: number } | { label: string; subitems: FoliateHit[] }>;
		clearSearch(): void;
	}
	export function makeBook(file: File): Promise<FoliateBook>;
}

declare module 'foliate-js/overlayer.js' {
	export const Overlayer: { outline(rects: DOMRect[]): SVGElement };
}
