/** Short notifications, optionally with one action (e.g. "Undo"). */
export type Toast = {
	id: number;
	text: string;
	tone: 'info' | 'error';
	action?: { label: string; run: () => void | Promise<void> };
};

export const toasts = $state<Toast[]>([]);
let next = 1;

export function toast(
	text: string,
	opts: { tone?: Toast['tone']; action?: Toast['action']; ms?: number } = {}
): void {
	const id = next++;
	toasts.push({ id, text, tone: opts.tone ?? 'info', action: opts.action });
	setTimeout(() => dismiss(id), opts.ms ?? (opts.action ? 8000 : 4000));
}

export function dismiss(id: number): void {
	const i = toasts.findIndex((t) => t.id === id);
	if (i >= 0) toasts.splice(i, 1);
}

/**
 * Height of a floating action bar at the bottom of the screen (bulk edit,
 * proposal decisions), so toasts appear above it rather than over it.
 */
export const dock = $state({ height: 0 });

/** Marks a floating bar: `use:docked`. */
export function docked(node: HTMLElement) {
	const observer = new ResizeObserver(() => (dock.height = node.offsetHeight));
	observer.observe(node);
	return {
		destroy() {
			observer.disconnect();
			dock.height = 0;
		}
	};
}
