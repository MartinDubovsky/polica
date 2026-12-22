/** PDF files, drawn by pdf.js. */
import * as pdfjs from 'pdfjs-dist/legacy/build/pdf.mjs';
import workerUrl from 'pdfjs-dist/legacy/build/pdf.worker.min.mjs?url';
import 'pdfjs-dist/legacy/web/pdf_viewer.css';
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
import type { ReaderSettings } from './settings.svelte.ts';

pdfjs.GlobalWorkerOptions.workerSrc = workerUrl;

const MAX_WIDTH = 960;

type Box = [x: number, y: number, w: number, h: number];

/** `page:3:x,y,w,h;…` – marked areas as fractions of the page. */
function parse(locator: string): { page: number; boxes: Box[] } {
	const [, page, boxes] = locator.split(':');
	return {
		page: Number(page) || 1,
		boxes: (boxes ?? '')
			.split(';')
			.map((b) => b.split(',').map(Number))
			.filter((b): b is Box => b.length === 4 && b.every((n) => Number.isFinite(n)))
	};
}

/** The areas of a selection, one per line of text. */
function lines(rects: DOMRect[], page: DOMRect): Box[] {
	const out: DOMRect[] = [];
	for (const r of rects) {
		if (r.width < 1 || r.height < 1) continue;
		const middle = r.top + r.height / 2;
		if (middle < page.top || middle > page.bottom) continue; // on another page
		const same = out.findIndex((o) => middle > o.top && middle < o.bottom);
		if (same < 0) out.push(r);
		else {
			const o = out[same]!;
			const left = Math.min(o.left, r.left);
			const top = Math.min(o.top, r.top);
			const right = Math.max(o.right, r.right);
			const bottom = Math.max(o.bottom, r.bottom);
			out[same] = new DOMRect(left, top, right - left, bottom - top);
		}
	}
	const part = (n: number) => Math.round(Math.min(1, Math.max(0, n)) * 10_000) / 10_000;
	return out
		.slice(0, 120)
		.map((r) => [
			part((r.left - page.left) / page.width),
			part((r.top - page.top) / page.height),
			part(r.width / page.width),
			part(r.height / page.height)
		]);
}

const fold = (s: string) =>
	[...s].map((c) => c.normalize('NFD').charAt(0).toLowerCase().charAt(0) || c).join('');

export async function openPdf(
	host: HTMLElement,
	url: string,
	start: string | null,
	settings: ReaderSettings,
	on: Handlers,
	pageLabel: (n: number) => string
): Promise<Engine> {
	// the viewer takes the library from the global scope
	(globalThis as { pdfjsLib?: unknown }).pdfjsLib = pdfjs;
	const lib = await import('pdfjs-dist/legacy/web/pdf_viewer.mjs');

	const container = document.createElement('div');
	container.className = 'pdf-scroll';
	const pages = document.createElement('div');
	pages.className = 'pdfViewer';
	container.append(pages);
	host.append(container);

	const loading = pdfjs.getDocument({
		url,
		cMapUrl: '/pdfjs/cmaps/',
		standardFontDataUrl: '/pdfjs/standard_fonts/',
		iccUrl: '/pdfjs/iccs/',
		wasmUrl: '/pdfjs/wasm/',
		useWasm: false,
		enableXfa: false,
		rangeChunkSize: 1 << 18
	});
	const doc = await loading.promise;

	const eventBus = new lib.EventBus();
	const linkService = new lib.PDFLinkService({ eventBus });
	const findController = new lib.PDFFindController({ eventBus, linkService });
	const viewer = new lib.PDFViewer({
		container,
		viewer: pages,
		eventBus,
		linkService,
		findController,
		annotationMode: pdfjs.AnnotationMode.ENABLE,
		annotationEditorMode: pdfjs.AnnotationEditorType.DISABLE,
		removePageBorders: true
	});
	linkService.setViewer(viewer);

	let marks: Mark[] = [];
	let flow: ReaderSettings['flow'] = settings.pdfFlow;
	let zoomed: number | null = null;
	const contents: Entry[] = [];
	const chapters: { page: number; label: string }[] = [];
	const destinations: unknown[] = [];

	type OutlineItem = { title: string; dest: unknown; items: OutlineItem[] };
	const walk = (items: OutlineItem[] | null, level: number) => {
		for (const item of items ?? []) {
			if (contents.length >= 2000) return;
			if (item.dest) {
				contents.push({
					id: contents.length,
					label: item.title.trim() || '…',
					level,
					target: `dest:${destinations.length}`
				});
				destinations.push(item.dest);
			}
			walk(item.items, level + 1);
		}
	};
	walk((await doc.getOutline().catch(() => null)) as OutlineItem[] | null, 0);

	const place = () => {
		const page = viewer.currentPageNumber;
		const chapter = chapters.findLast((c) => c.page <= page);
		on.onplace({
			locator: `page:${page}`,
			fraction: page / doc.numPages,
			chapter: chapter?.label ?? null,
			page,
			pages: doc.numPages
		});
	};

	// the pages of the chapters, for the line with the current one
	async function findChapters() {
		for (const entry of contents.slice(0, 400)) {
			const dest = destinations[Number(entry.target.slice(5))];
			const explicit = (typeof dest === 'string' ? await doc.getDestination(dest) : dest) as
				[unknown] | null;
			const ref = explicit?.[0];
			if (ref == null) continue;
			const index =
				typeof ref === 'number'
					? ref
					: await doc.getPageIndex(ref as Parameters<typeof doc.getPageIndex>[0]);
			chapters.push({ page: index + 1, label: entry.label });
		}
		chapters.sort((a, b) => a.page - b.page);
		place();
	}

	const pageEl = (n: number) => pages.querySelector<HTMLElement>(`.page[data-page-number="${n}"]`);

	function draw(n: number) {
		const el = pageEl(n);
		if (!el) return;
		el.querySelector('.pdf-marks')?.remove();
		const mine = marks.map((m) => ({ m, at: parse(m.locator) })).filter((x) => x.at.page === n);
		if (!mine.length) return;
		const layer = document.createElement('div');
		layer.className = 'pdf-marks';
		for (const { m, at } of mine)
			for (const [x, y, w, h] of at.boxes) {
				const box = document.createElement('div');
				box.dataset.id = m.id;
				Object.assign(box.style, {
					left: `${x * 100}%`,
					top: `${y * 100}%`,
					width: `${w * 100}%`,
					height: `${h * 100}%`,
					background: `var(--c-mark-${m.color})`
				});
				layer.append(box);
			}
		el.append(layer);
	}

	eventBus.on('pagechanging', place);
	eventBus.on('pagerendered', (e: { pageNumber: number }) => draw(e.pageNumber));

	const fit = () => {
		viewer.currentScaleValue =
			zoomed !== null ? String(zoomed) : flow === 'paginated' ? 'page-fit' : 'page-width';
		// on a wide monitor a page across the whole width would be too large to read
		const width = viewer.getPageView(0)?.width ?? 0;
		if (zoomed === null && flow === 'scrolled' && width > MAX_WIDTH)
			viewer.currentScale *= MAX_WIDTH / width;
	};
	const resized = new ResizeObserver(() => {
		if (zoomed === null && viewer.pagesCount) fit();
	});

	const turnPage = (dir: 1 | -1) => {
		if (flow === 'scrolled') {
			container.scrollBy({ top: dir * container.clientHeight * 0.9, behavior: 'smooth' });
			return;
		}
		if (dir > 0) viewer.nextPage();
		else viewer.previousPage();
		container.scrollTop = 0;
	};
	const turn = wheelTurns(
		() => turnPage(1),
		() => turnPage(-1)
	);

	let timer = 0;
	let selecting = false;
	const selection = () => {
		clearTimeout(timer);
		timer = window.setTimeout(() => {
			const sel = document.getSelection();
			const text = sel?.toString().trim() ?? '';
			const range = sel?.rangeCount ? sel.getRangeAt(0) : null;
			const from = range?.startContainer.parentElement?.closest<HTMLElement>('.page');
			if (!range || !text || !from || !pages.contains(from)) {
				if (selecting) on.onselect(null);
				selecting = false;
				return;
			}
			const boxes = lines([...range.getClientRects()], from.getBoundingClientRect());
			if (!boxes.length) return;
			selecting = true;
			const n = from.dataset.pageNumber!;
			on.onselect({
				text: text.replace(/\s*\n\s*/g, ' '),
				locator: `page:${n}:${boxes.map((b) => b.join(',')).join(';')}`,
				page: n
			});
		}, 250);
	};
	document.addEventListener('selectionchange', selection);

	container.addEventListener('click', (e) => {
		const link = (e.target as Element).closest('a');
		if (link) {
			const href = link.getAttribute('href') ?? '';
			if (/^[a-z]+:/i.test(href)) {
				e.preventDefault();
				openExternal(href);
			} else on.onjump();
			return;
		}
		if (!(document.getSelection()?.isCollapsed ?? true)) return;
		for (const box of pages.querySelectorAll<HTMLElement>('.pdf-marks > div')) {
			const r = box.getBoundingClientRect();
			if (
				e.clientX >= r.left &&
				e.clientX <= r.right &&
				e.clientY >= r.top &&
				e.clientY <= r.bottom
			)
				return on.onmark(box.dataset.id!);
		}
		const box = host.getBoundingClientRect();
		on.ontap(flow === 'scrolled' ? 'middle' : zoneOf(e.clientX - box.left, box.width));
	});
	container.addEventListener('wheel', (e) => {
		if (flow === 'paginated' && container.scrollHeight <= container.clientHeight + 4) turn(e);
	});
	// swipe between pages, when the page is not wider than the screen
	let touch: { x: number; y: number } | null = null;
	container.addEventListener(
		'touchstart',
		(e) => {
			const t = e.touches[0];
			touch = t && e.touches.length === 1 ? { x: t.clientX, y: t.clientY } : null;
		},
		{ passive: true }
	);
	container.addEventListener('touchend', (e) => {
		const t = e.changedTouches[0];
		if (!touch || !t || flow !== 'paginated') return;
		const dx = t.clientX - touch.x;
		const wide = container.scrollWidth > container.clientWidth + 4;
		if (!wide && Math.abs(dx) > 50 && Math.abs(dx) > 2 * Math.abs(t.clientY - touch.y))
			turnPage(dx < 0 ? 1 : -1);
		touch = null;
	});

	const ready = new Promise<void>((resolve) => {
		eventBus.on('pagesinit', () => resolve(), { once: true });
	});
	viewer.setDocument(doc);
	linkService.setDocument(doc, null);
	await ready;
	const setFlow = () =>
		(viewer.scrollMode = flow === 'paginated' ? lib.ScrollMode.PAGE : lib.ScrollMode.VERTICAL);
	setFlow();
	fit();
	if (start) viewer.currentPageNumber = Math.min(doc.numPages, parse(start).page);
	resized.observe(container);
	place();
	findChapters().catch(() => {});

	return {
		contents,
		fixed: true,
		async goTo(target) {
			if (target.startsWith('dest:'))
				await linkService.goToDestination(
					destinations[Number(target.slice(5))] as Parameters<typeof linkService.goToDestination>[0]
				);
			else viewer.currentPageNumber = Math.min(doc.numPages, parse(target).page);
		},
		async goToFraction(f) {
			viewer.currentPageNumber = Math.min(doc.numPages, Math.max(1, Math.round(f * doc.numPages)));
		},
		next: () => turnPage(1),
		prev: () => turnPage(-1),
		left: () => turnPage(-1),
		right: () => turnPage(1),
		apply(s) {
			if (s.pdfFlow === flow) return;
			flow = s.pdfFlow;
			zoomed = null;
			const page = viewer.currentPageNumber;
			setFlow();
			fit();
			viewer.currentPageNumber = page;
		},
		mark(list) {
			const changed = new Set([...marks, ...list].map((m) => parse(m.locator).page));
			marks = list;
			for (const n of changed) draw(n);
		},
		deselect: () => document.getSelection()?.removeAllRanges(),
		async *search(query): AsyncGenerator<Hit | { progress: number }> {
			const wanted = fold(query);
			let found = 0;
			for (let n = 1; n <= doc.numPages; n++) {
				const content = await (await doc.getPage(n)).getTextContent();
				const text = content.items
					.map((i) => ('str' in i ? i.str + (i.hasEOL ? ' ' : '') : ''))
					.join('');
				const folded = fold(text);
				for (let i = folded.indexOf(wanted); i >= 0; i = folded.indexOf(wanted, i + 1)) {
					yield {
						where: pageLabel(n),
						pre: text.slice(Math.max(0, i - 40), i),
						match: text.slice(i, i + query.length),
						post: text.slice(i + query.length, i + query.length + 60),
						target: `page:${n}`
					};
					if (++found >= 500) return;
				}
				yield { progress: n / doc.numPages };
			}
			eventBus.dispatch('find', {
				source: null,
				type: '',
				query,
				caseSensitive: false,
				entireWord: false,
				highlightAll: true,
				findPrevious: false,
				matchDiacritics: false
			});
		},
		clearSearch: () => eventBus.dispatch('findbarclose', { source: null }),
		zoom(step) {
			zoomed = Math.min(5, Math.max(0.3, viewer.currentScale * (step > 0 ? 1.2 : 1 / 1.2)));
			fit();
		},
		destroy() {
			document.removeEventListener('selectionchange', selection);
			resized.disconnect();
			viewer.setDocument(null as unknown as typeof doc);
			linkService.setDocument(null);
			void loading.destroy();
			container.remove();
		}
	};
}
