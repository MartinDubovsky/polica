/** How books look in the reader; kept per device (a phone and a monitor differ). */
export type ReaderSettings = {
	paper: 'auto' | 'light' | 'sepia' | 'dark' | 'black';
	font: 'book' | 'serif' | 'sans';
	/** percent */
	size: number;
	line: number;
	margin: 'narrow' | 'normal' | 'wide';
	justify: boolean;
	flow: 'paginated' | 'scrolled';
	/** a PDF fills the width when scrolled, so it remembers its own way */
	pdfFlow: 'paginated' | 'scrolled';
};

const KEY = 'polica.reader';
const DEFAULTS: ReaderSettings = {
	paper: 'auto',
	font: 'book',
	size: 100,
	line: 1.5,
	margin: 'normal',
	justify: true,
	flow: 'paginated',
	pdfFlow: 'scrolled'
};
export const SIZE = { min: 70, max: 220, step: 10 };
export const LINES = [1.3, 1.5, 1.8];

function read(): ReaderSettings {
	try {
		const stored = JSON.parse(localStorage.getItem(KEY) ?? '{}') as Partial<ReaderSettings>;
		return { ...DEFAULTS, ...stored };
	} catch {
		return { ...DEFAULTS };
	}
}

export const reader = $state<ReaderSettings>(read());

export function setReader(change: Partial<ReaderSettings>): void {
	Object.assign(reader, change);
	localStorage.setItem(KEY, JSON.stringify(reader));
}
