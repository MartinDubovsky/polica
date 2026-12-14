import { api, client, type Schemas } from './api/client.ts';
import { m } from './paraglide/messages.js';
import { getLocale } from './paraglide/runtime.js';

export type Note = Schemas['NoteOut'];
export type NoteKind = 'note' | 'quote' | 'highlight';
export type Crop = number[];
export type Attachment = { media_id: string; crop: Crop | null };
export type OcrLanguage = 'sk' | 'cs' | 'en' | 'de' | 'es';

export const KINDS: NoteKind[] = ['quote', 'note', 'highlight'];
export const OCR_LANGUAGES: OcrLanguage[] = ['sk', 'cs', 'en', 'de', 'es'];

export const kindLabel = (k: string): string =>
	({ note: m.note_kind_note(), quote: m.note_kind_quote(), highlight: m.note_kind_highlight() })[
		k
	] ?? k;

export const ocrLanguageLabel = (l: string): string =>
	({
		sk: m.ocr_lang_sk(),
		cs: m.ocr_lang_cs(),
		en: m.ocr_lang_en(),
		de: m.ocr_lang_de(),
		es: m.ocr_lang_es()
	})[l] ?? l;

/** The OCR language that matches the UI language, if the server can read it. */
export function defaultOcrLanguage(available: string[]): OcrLanguage | null {
	const ui = getLocale() as OcrLanguage;
	if (available.includes(ui)) return ui;
	return (OCR_LANGUAGES.find((l) => available.includes(l)) as OcrLanguage | undefined) ?? null;
}

let ocrInfo: Promise<string[]> | null = null;

/** Languages OCR can read on this server (empty when it is not installed). */
export function ocrLanguages(libraryId: string): Promise<string[]> {
	ocrInfo ??= api(
		client.GET('/api/v1/libraries/{library_id}/ocr', {
			params: { path: { library_id: libraryId } }
		})
	)
		.then((r) => r.languages)
		.catch(() => {
			ocrInfo = null;
			return [];
		});
	return ocrInfo;
}

export async function recognize(
	libraryId: string,
	attachment: Attachment,
	language: OcrLanguage
): Promise<string> {
	const r = await api(
		client.POST('/api/v1/libraries/{library_id}/ocr', {
			params: { path: { library_id: libraryId } },
			body: { media_id: attachment.media_id, crop: attachment.crop, languages: [language] }
		})
	);
	return r.text;
}

export async function uploadPage(libraryId: string, file: File): Promise<Schemas['MediaOut']> {
	const form = new FormData();
	form.append('file', file);
	return api(
		client.POST('/api/v1/libraries/{library_id}/media', {
			params: { path: { library_id: libraryId }, query: { kind: 'page' } },
			body: form as never,
			bodySerializer: (b) => b as unknown as FormData
		})
	);
}

/** Tags typed as "love, friendship #childhood" → ["love", "friendship", "childhood"]. */
export function parseTags(raw: string): string[] {
	const tags = raw
		.split(/[,#\n]/)
		.map((t) => t.trim())
		.filter(Boolean)
		.map((t) => t.slice(0, 50));
	return [...new Set(tags)].slice(0, 30);
}
