import { api, client, type Schemas } from './api/client.ts';

export type Photo = Schemas['PhotoOut'];
export type BookcaseView = Schemas['BookcaseViewOut'];
export type SpineBox = { photo_id: string; x: number; y: number; w: number; h: number };
/** A point on a photo as fractions (0–1) of its width and height. */
export type Point = [number, number];

/** Margin added around a shelf strip; the same as the backend's STRIP_MARGIN. */
export const STRIP_MARGIN = 0.02;

/** Link to a bookcase, optionally highlighting one copy. */
export const bookcaseHref = (libraryId: string, bookcaseId: string, itemId?: string | null) =>
	`/l/${libraryId}/map/${bookcaseId}${itemId ? `?item=${itemId}` : ''}`;

export async function uploadPhoto(
	libraryId: string,
	file: File,
	bookcaseId: string,
	shelfId: string | null,
	queue: boolean
): Promise<Photo> {
	const form = new FormData();
	form.append('file', file);
	form.append('bookcase_id', bookcaseId);
	if (shelfId) form.append('shelf_id', shelfId);
	form.append('queue', String(queue));
	return api(
		client.POST('/api/v1/libraries/{library_id}/shelf-photos/upload', {
			params: { path: { library_id: libraryId } },
			body: form as never,
			bodySerializer: (b) => b as unknown as FormData
		})
	);
}

/** The strip of a photo that a shelf occupies, with the margin Claude also gets. */
export type Bounds = Pick<Photo, 'shelf_bounds'>;

export function strip(photo: Bounds, shelfId: string): [number, number] | null {
	const b = photo.shelf_bounds[shelfId];
	if (!b || b.length !== 2) return null;
	return [Math.max(0, b[0]! - STRIP_MARGIN), Math.min(1, b[1]! + STRIP_MARGIN)];
}

/**
 * A spine box as proposed: relative to a shelf strip when it names a shelf
 * (converted to the whole photo on approval), otherwise to the whole photo.
 */
export function toPhotoFrame(
	box: SpineBox & { shelf_id?: string | null },
	photo: Bounds
): SpineBox | null {
	if (!box.shelf_id) return box;
	const s = strip(photo, box.shelf_id);
	if (!s) return null;
	const height = s[1] - s[0];
	return { ...box, y: s[0] + box.y * height, h: box.h * height };
}

export function isSpineBox(v: unknown): v is SpineBox & { shelf_id?: string | null } {
	if (!v || typeof v !== 'object') return false;
	const b = v as Record<string, unknown>;
	return (
		typeof b.photo_id === 'string' && ['x', 'y', 'w', 'h'].every((k) => typeof b[k] === 'number')
	);
}

/** Evenly spaced boundaries for `n` shelves: n + 1 values from 0 to 1. */
export const evenLines = (n: number) => Array.from({ length: n + 1 }, (_, i) => i / n);

export const clamp = (v: number, lo = 0, hi = 1) => Math.min(hi, Math.max(lo, v));

/** Position of a pointer inside an element as fractions of its size. */
export function pointIn(el: HTMLElement, e: PointerEvent): Point {
	const r = el.getBoundingClientRect();
	return [clamp((e.clientX - r.left) / r.width), clamp((e.clientY - r.top) / r.height)];
}
