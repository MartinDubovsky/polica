import { api, client, type Schemas } from './api/client.ts';

export type LocationTree = Schemas['LocationTree'];

export function getLocations(libraryId: string): Promise<LocationTree> {
	return api(
		client.GET('/api/v1/libraries/{library_id}/locations', {
			params: { path: { library_id: libraryId } }
		})
	);
}

/** Flat list of shelves with a readable path: Room › Bookcase › Shelf. */
export function shelfOptions(tree: LocationTree) {
	return tree.rooms.flatMap((r) =>
		r.bookcases.flatMap((b) =>
			b.shelves.map((s) => ({
				id: s.id,
				group: `${r.name} › ${b.name}`,
				label: s.name,
				path: `${r.name} › ${b.name} › ${s.name}`
			}))
		)
	);
}
