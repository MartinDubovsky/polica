import Camera from '@lucide/svelte/icons/camera';
import CloudUpload from '@lucide/svelte/icons/cloud-upload';
import Library from '@lucide/svelte/icons/library-big';
import PenLine from '@lucide/svelte/icons/pen-line';
import ScanBarcode from '@lucide/svelte/icons/scan-barcode';
import Search from '@lucide/svelte/icons/search';
import { m } from '#lib/paraglide/messages.js';

export type AddMode = 'scan' | 'cover' | 'search' | 'shelf' | 'file' | 'manual';

/** Ways of adding books, the quickest first (the add sheet and the tabs of the add page). */
export const addModes: {
	mode: AddMode;
	/** the tab */
	label: () => string;
	/** the sheet */
	title: () => string;
	text: () => string;
	icon: typeof Search;
}[] = [
	{
		mode: 'scan',
		label: m.add_mode_scan,
		title: m.add_opt_scan,
		text: m.add_opt_scan_text,
		icon: ScanBarcode
	},
	{
		mode: 'search',
		label: m.add_mode_search,
		title: m.add_opt_search,
		text: m.add_opt_search_text,
		icon: Search
	},
	{
		mode: 'cover',
		label: m.add_mode_cover,
		title: m.add_opt_cover,
		text: m.add_opt_cover_text,
		icon: Camera
	},
	{
		mode: 'shelf',
		label: m.add_mode_shelf,
		title: m.add_opt_shelf,
		text: m.add_opt_shelf_text,
		icon: Library
	},
	{
		mode: 'file',
		label: m.add_mode_file,
		title: m.add_opt_file,
		text: m.add_opt_file_text,
		icon: CloudUpload
	},
	{
		mode: 'manual',
		label: m.add_mode_manual,
		title: m.add_opt_manual,
		text: m.add_opt_manual_text,
		icon: PenLine
	}
];

export const addModeOf = (v: string | null): AddMode | null =>
	addModes.find((o) => o.mode === v)?.mode ?? null;
