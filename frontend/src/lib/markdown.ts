/**
 * A tiny parser for the changelog markdown: headings, bullet lists and paragraphs.
 * It returns plain data rendered by Svelte, so no HTML from the server is ever injected.
 */
export type Block =
	| { kind: 'heading'; level: 1 | 2 | 3; text: string }
	| { kind: 'list'; items: string[] }
	| { kind: 'paragraph'; text: string };

export function parseMarkdown(source: string): Block[] {
	const blocks: Block[] = [];
	let paragraph: string[] = [];
	let list: string[] | null = null;
	const flush = () => {
		if (paragraph.length) blocks.push({ kind: 'paragraph', text: paragraph.join(' ') });
		paragraph = [];
		list = null;
	};
	for (const raw of source.split('\n')) {
		const line = raw.trim();
		const heading = /^(#{1,3})\s+(.*)$/.exec(line);
		const item = /^[-*]\s+(.*)$/.exec(line);
		if (heading) {
			flush();
			blocks.push({ kind: 'heading', level: heading[1]!.length as 1 | 2 | 3, text: heading[2]! });
		} else if (item) {
			if (paragraph.length) flush();
			if (!list) {
				list = [];
				blocks.push({ kind: 'list', items: list });
			}
			list.push(item[1]!);
		} else if (!line) {
			flush();
		} else if (list && raw.startsWith(' ')) {
			list[list.length - 1] += ` ${line}`; // continuation of a list item
		} else {
			list = null;
			paragraph.push(line);
		}
	}
	flush();
	return blocks;
}
