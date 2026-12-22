/** Ebook and audiobook files: labels, addresses, grouping before an upload. */
import type { Schemas } from './api/client.ts';
import { formatBytes } from './i18n.ts';
import { m } from './paraglide/messages.js';

export type BookFile = Schemas['FileOut'];
export type FileImport = Schemas['FileImportOut'];

/** What the file dialog offers; the server checks the contents. */
export const ACCEPT = '.epub,.pdf,.mp3,.m4b,.m4a';
const KNOWN = /\.(epub|pdf|mp3|m4b|m4a)$/i;

export const fileUrl = (libraryId: string, id: string) =>
	`/api/v1/libraries/${libraryId}/files/${id}/content`;

/** The page where an ebook is read; audiobooks play in the player. */
export const readUrl = (libraryId: string, id: string, at?: string) =>
	`/read/${libraryId}/${id}${at ? `?at=${encodeURIComponent(at)}` : ''}`;

export const isAudio = (f: { format?: string | null }) => f.format === 'mp3' || f.format === 'm4b';

/** 3:05, 1:02:09 */
export function clock(seconds: number): string {
	const s = Math.max(0, Math.floor(seconds));
	const two = (n: number) => String(n).padStart(2, '0');
	const h = Math.floor(s / 3600);
	const min = Math.floor((s % 3600) / 60);
	return h ? `${h}:${two(min)}:${two(s % 60)}` : `${min}:${two(s % 60)}`;
}

export function duration(seconds: number | null | undefined): string | null {
	if (!seconds) return null;
	const minutes = Math.round(seconds / 60);
	return minutes >= 60 ? `${Math.floor(minutes / 60)} h ${minutes % 60} min` : `${minutes} min`;
}

/** "EPUB · 1,2 MB" for the files of one copy. */
export function filesLabel(files: { format?: string | null; size: number }[]): string {
	const formats = [...new Set(files.map((f) => f.format?.toUpperCase()).filter(Boolean))];
	return [
		formats.join(', '),
		formatBytes(files.reduce((n, f) => n + f.size, 0)),
		files.length > 1 ? m.files_count({ count: files.length }) : null
	]
		.filter(Boolean)
		.join(' · ');
}

/** Why a file waits or could not be taken in. */
export function reasonLabel(reason: string | null): string {
	switch (reason) {
		case 'same_file':
			return m.file_reason_same_file();
		case 'several_matches':
			return m.file_reason_several_matches();
		case 'uncertain_match':
			return m.file_reason_uncertain_match();
		case 'similar_exists':
			return m.file_reason_similar_exists();
		case 'uncertain_metadata':
			return m.file_reason_uncertain_metadata();
		case 'same_format_exists':
			return m.file_reason_same_format_exists();
		case 'auto_off':
			return m.file_reason_auto_off();
		case 'drm':
			return m.file_reason_drm();
		case 'damaged':
			return m.file_reason_damaged();
		case 'unsupported_format':
			return m.file_reason_unsupported_format();
		case 'suspicious_archive':
			return m.file_reason_suspicious_archive();
		case 'mixed_files':
			return m.file_reason_mixed_files();
		case 'file_missing':
			return m.file_reason_file_missing();
		case 'no_space':
			return m.file_reason_no_space();
		case 'library_dir_unavailable':
			return m.files_unavailable();
		case 'forbidden':
			return m.error_forbidden();
		default:
			return m.file_reason_internal_error();
	}
}

/** Problems of the file itself: trying again gives the same answer. */
const FINAL = ['drm', 'damaged', 'unsupported_format', 'suspicious_archive', 'mixed_files'];
export const canRetry = (reason: string | null) => !FINAL.includes(reason ?? '');

/** "Book/CD 1" and "Book/CD 2" are one audiobook. */
const DISC = /\/(cd|disc|disk|disk|časť|cast|part|teil)[ _-]*\d+$/i;

export type Batch = { label: string; files: File[] };

/**
 * Divide chosen files into books: every ebook and every M4B is one, MP3 files
 * of one folder (or chosen together) are one audiobook.
 */
export function batches(chosen: File[]): { batches: Batch[]; ignored: string[] } {
	const out: Batch[] = [];
	const albums = new Map<string, File[]>();
	const ignored: string[] = [];
	for (const file of chosen) {
		if (file.name.startsWith('.')) continue;
		if (!KNOWN.test(file.name)) {
			ignored.push(file.name);
		} else if (/\.mp3$/i.test(file.name)) {
			const dir = pathOf(file).split('/').slice(0, -1).join('/').replace(DISC, '');
			albums.set(dir, [...(albums.get(dir) ?? []), file]);
		} else {
			out.push({ label: file.name, files: [file] });
		}
	}
	for (const [dir, files] of albums) {
		files.sort((a, b) => pathOf(a).localeCompare(pathOf(b), undefined, { numeric: true }));
		out.push({ label: dir.split('/').pop() || files[0]!.name, files });
	}
	return { batches: out, ignored };
}

const paths = new WeakMap<File, string>();
const pathOf = (f: File) => paths.get(f) ?? (f.webkitRelativePath || f.name);

/** Files dropped on the page, with the contents of dropped folders. */
export async function droppedFiles(data: DataTransfer): Promise<File[]> {
	// the entries are only readable during the event: take them before any await
	const entries = [...data.items]
		.filter((i) => i.kind === 'file')
		.map((i) => i.webkitGetAsEntry?.() ?? null);
	const plain = [...data.files];
	if (!entries.some((e) => e?.isDirectory)) return plain;
	const out: File[] = [];
	const walk = async (entry: FileSystemEntry): Promise<void> => {
		if (entry.isFile) {
			const file = await new Promise<File>((ok, no) => (entry as FileSystemFileEntry).file(ok, no));
			paths.set(file, entry.fullPath.replace(/^\//, ''));
			out.push(file);
			return;
		}
		const reader = (entry as FileSystemDirectoryEntry).createReader();
		for (;;) {
			// a directory is read in parts, until an empty one
			const part = await new Promise<FileSystemEntry[]>((ok, no) => reader.readEntries(ok, no));
			if (!part.length) return;
			for (const e of part) await walk(e);
		}
	};
	for (const e of entries) if (e) await walk(e);
	return out;
}
