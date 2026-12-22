/** EPUB books, drawn by foliate-js. */
import {
	makeBook,
	View,
	type FoliateBook,
	type FoliatePlace,
	type FoliateToc
} from 'foliate-js/view.js';
import {
	openExternal,
	wheelTurns,
	zoneOf,
	type Engine,
	type Entry,
	type Handlers,
	type Hit,
	type Mark
} from './engine.ts';
import { Overlayer } from 'foliate-js/overlayer.js';
import type { ReaderSettings } from './settings.svelte.ts';

const FONTS = {
	book: '',
	serif: `'Iowan Old Style', 'Palatino Linotype', Palatino, Georgia, serif`,
	sans: `system-ui, -apple-system, 'Segoe UI', Roboto, sans-serif`
};
const MARGINS = {
	narrow: { gap: '4%', width: '880px' },
	normal: { gap: '7%', width: '700px' },
	wide: { gap: '11%', width: '560px' }
};

const MARKUP = ['application/xhtml+xml', 'text/html', 'image/svg+xml'];

/**
 * Take out of a chapter what a book has no business doing. The content policy
 * of the app already stops scripts and foreign addresses; this is the second lock.
 * An empty element stays in place of a removed one: places in the text (CFI) count
 * the elements, and searching reads the chapter as it is in the file.
 */
function harmless(markup: string, type: string): string {
	const doc = new DOMParser().parseFromString(markup, type as DOMParserSupportedType);
	if (doc.querySelector('parsererror')) return '';
	for (const el of doc.querySelectorAll(
		'script, iframe, frame, frameset, object, embed, base, meta[http-equiv], portal'
	))
		el.replaceWith(doc.createElementNS(el.namespaceURI, el.closest('head') ? 'style' : 'span'));
	for (const el of doc.querySelectorAll('*')) {
		for (const { name, value } of [...el.attributes]) {
			const scheme = value.replace(/[\s\p{Cc}]/gu, '').toLowerCase();
			if (/^on|^(form)?action$|^srcdoc$/i.test(name) || /^(javascript|vbscript):/.test(scheme))
				el.removeAttribute(name);
		}
	}
	return new XMLSerializer().serializeToString(doc);
}

/** Sizes in points and pixels follow the font size the reader chose. */
const relativeSizes = (css: string) =>
	css.replace(/(font-size\s*:\s*)([\d.]+)(px|pt)/gi, (_, prop, n, unit) => {
		const px = parseFloat(n) * (unit.toLowerCase() === 'pt' ? 4 / 3 : 1);
		return `${prop}${(px / 16).toFixed(3)}rem`;
	});

function prepare(book: FoliateBook): void {
	book.transformTarget?.addEventListener('data', (e) => {
		const { detail } = e as CustomEvent<{ data: unknown; type: string }>;
		const { type } = detail;
		if (MARKUP.includes(type))
			detail.data = Promise.resolve(detail.data).then((d) => harmless(String(d), type));
		else if (type === 'text/css')
			detail.data = Promise.resolve(detail.data).then((d) => relativeSizes(String(d)));
		// a missing picture must not take the chapter down
		else detail.data = Promise.resolve(detail.data).catch(() => '');
	});
}

function flatten(items: FoliateToc[] | null | undefined, level = 0, out: Entry[] = []): Entry[] {
	for (const item of items ?? []) {
		if (item.href)
			out.push({ id: out.length, label: item.label?.trim() || '…', level, target: item.href });
		flatten(item.subitems, level + 1, out);
	}
	return out;
}

function styles(s: ReaderSettings): [string, string] {
	// the book lives in its own document: hand it the colours of the page around it
	const css = getComputedStyle(document.documentElement);
	const ink = css.getPropertyValue('--c-on-surface');
	const link = css.getPropertyValue('--c-primary-deep');
	const select = css.getPropertyValue('--c-secondary');
	const dark = css.colorScheme === 'dark';
	const font = FONTS[s.font];
	const plain = document.documentElement.dataset.theme !== 'light';
	const before = `
		html { font-size: ${(16 * s.size) / 100}px !important; color: ${ink}; color-scheme: ${dark ? 'dark' : 'light'}; }
		p, li, blockquote, dd { line-height: ${s.line}; text-align: ${s.justify ? 'justify' : 'start'}; hyphens: ${s.justify ? 'auto' : 'manual'}; -webkit-hyphens: ${s.justify ? 'auto' : 'manual'}; orphans: 2; widows: 2; }
	`;
	const after = `
		html, body { background: transparent !important; color: ${ink} !important; -webkit-text-size-adjust: none; text-size-adjust: none; }
		p, li, blockquote, dd { line-height: ${s.line} !important; }
		${s.justify ? '' : 'p, li, blockquote, dd { text-align: start !important; hyphens: manual !important; }'}
		${font ? `body, body *:not(code, pre, kbd, samp, code *, pre *) { font-family: ${font} !important; }` : ''}
		a:any-link { color: ${link} !important; }
		pre { white-space: pre-wrap !important; }
		::selection { background: ${select}; }
		${plain ? `body *:not(a, a *, svg, svg *, img) { color: inherit !important; background-color: transparent !important; border-color: currentColor !important; }` : ''}
	`;
	return [before, after];
}

/** Found words get the accent colour of the app. */
Overlayer.outline = (rects: DOMRect[]) =>
	blocks(rects, { fill: 'var(--c-accent)', opacity: '0.45' });

/** Filled areas over lines of text. */
function blocks(rects: DOMRect[], style: { fill: string; opacity: string }): SVGElement {
	const ns = 'http://www.w3.org/2000/svg';
	const g = document.createElementNS(ns, 'g');
	Object.assign(g.style, style);
	for (const r of rects) {
		const el = document.createElementNS(ns, 'rect');
		el.setAttribute('x', String(r.left));
		el.setAttribute('y', String(r.top));
		el.setAttribute('width', String(r.width));
		el.setAttribute('height', String(r.height));
		g.append(el);
	}
	// the text stays as dark as it was under the colour
	queueMicrotask(() => {
		if (g.ownerSVGElement) g.ownerSVGElement.style.mixBlendMode = 'var(--mark-blend)';
	});
	return g;
}

export async function openEpub(
	host: HTMLElement,
	data: Blob,
	start: string | null,
	settings: ReaderSettings,
	on: Handlers
): Promise<Engine> {
	const book = await makeBook(new File([data], 'book.epub'));
	prepare(book);
	const view = document.createElement('foliate-view') as View;
	view.style.cssText = 'display:block;width:100%;height:100%';
	host.append(view);
	await view.open(book);

	let marks: Mark[] = [];
	let settingsNow = settings;
	let tappedMark = false;
	const turn = wheelTurns(
		() => void view.next(),
		() => void view.prev()
	);

	view.addEventListener('relocate', (e) => {
		const d = (e as CustomEvent<FoliatePlace>).detail;
		if (!d.cfi) return;
		on.onplace({
			locator: d.cfi,
			fraction: Math.min(1, Math.max(0, d.fraction || 0)),
			chapter: d.tocItem?.label?.trim() || null,
			minutes: d.time ? Math.ceil(d.time.section) : undefined
		});
	});

	view.addEventListener('load', (e) => {
		const { doc, index } = (e as CustomEvent<{ doc: Document; index: number }>).detail;
		let timer = 0;
		let selecting = false;
		doc.addEventListener('selectionchange', () => {
			clearTimeout(timer);
			timer = window.setTimeout(() => {
				const sel = doc.getSelection();
				const text = sel?.toString().trim() ?? '';
				if (!sel || !text || !sel.rangeCount) {
					if (selecting) on.onselect(null);
					selecting = false;
					return;
				}
				selecting = true;
				on.onselect({ text, locator: view.getCFI(index, sel.getRangeAt(0)), page: null });
			}, 250);
		});
		doc.addEventListener('click', (ev) => {
			if ((ev.target as Element | null)?.closest?.('a[href]')) return;
			const x = ev.clientX + (doc.defaultView?.frameElement?.getBoundingClientRect().left ?? 0);
			const box = host.getBoundingClientRect();
			// a tap on a highlight is reported by the view right after this event
			setTimeout(() => {
				if (tappedMark) tappedMark = false;
				else if (doc.getSelection()?.isCollapsed ?? true) on.ontap(zoneOf(x - box.left, box.width));
			});
		});
		doc.addEventListener('keydown', on.onkey);
		doc.addEventListener('wheel', (ev) => {
			if (settingsNow.flow === 'paginated' || view.isFixedLayout) turn(ev);
		});
	});

	view.addEventListener('external-link', (e) => {
		e.preventDefault();
		openExternal((e as CustomEvent<{ href: string }>).detail.href);
	});
	view.addEventListener('link', () => on.onjump());

	const indexOf = (m: Mark) => {
		try {
			return view.resolveNavigation(m.locator)?.index;
		} catch {
			return undefined;
		}
	};
	view.addEventListener('create-overlay', (e) => {
		const { index } = (e as CustomEvent<{ index: number }>).detail;
		for (const m of marks)
			if (indexOf(m) === index)
				view.addAnnotation({ value: m.locator, color: m.color }).catch(() => {});
	});
	view.addEventListener('draw-annotation', (e) => {
		const { draw, annotation } = (
			e as CustomEvent<{
				draw: (f: (rects: DOMRect[]) => SVGElement) => void;
				annotation: { color?: string };
			}>
		).detail;
		draw((rects) =>
			blocks(rects, { fill: `var(--c-mark-${annotation.color ?? 'yellow'})`, opacity: '0.4' })
		);
	});
	view.addEventListener('show-annotation', (e) => {
		const { value } = (e as CustomEvent<{ value: string }>).detail;
		const m = marks.find((x) => x.locator === value);
		if (!m) return;
		tappedMark = true;
		setTimeout(() => (tappedMark = false), 50);
		on.onmark(m.id);
	});

	function apply(s: ReaderSettings) {
		settingsNow = { ...s };
		const { renderer } = view;
		const margin = MARGINS[s.margin];
		renderer.setAttribute('flow', s.flow);
		renderer.setAttribute('gap', margin.gap);
		renderer.setAttribute('margin', '8px');
		renderer.setAttribute('max-inline-size', margin.width);
		renderer.toggleAttribute(
			'animated',
			!window.matchMedia('(prefers-reduced-motion: reduce)').matches
		);
		renderer.setStyles?.(styles(s));
	}

	apply(settings);
	await view.init({ lastLocation: start, showTextStart: false });

	return {
		contents: flatten(book.toc),
		fixed: view.isFixedLayout,
		goTo: async (target) => void (await view.goTo(target)),
		goToFraction: (f) => view.goToFraction(f),
		next: () => void view.next(),
		prev: () => void view.prev(),
		left: () => void view.goLeft(),
		right: () => void view.goRight(),
		apply,
		mark(list) {
			for (const m of marks)
				if (!list.some((x) => x.locator === m.locator && x.color === m.color))
					view.deleteAnnotation({ value: m.locator }).catch(() => {});
			const added = list.filter(
				(m) => !marks.some((x) => x.locator === m.locator && x.color === m.color)
			);
			marks = list;
			for (const m of added)
				view.addAnnotation({ value: m.locator, color: m.color }).catch(() => {});
		},
		deselect: () => view.deselect(),
		async *search(query): AsyncGenerator<Hit | { progress: number }> {
			for await (const r of view.search({ query })) {
				if (r === 'done') return;
				if ('subitems' in r)
					for (const s of r.subitems) yield { where: r.label, ...s.excerpt, target: s.cfi };
				else yield { progress: r.progress };
			}
		},
		clearSearch: () => view.clearSearch(),
		destroy() {
			view.close();
			view.remove();
			book.destroy?.();
		}
	};
}
