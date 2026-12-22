/// <reference types="node" />
/**
 * An invented library in any of the app's languages: for the accessibility tests and
 * for the screenshots on the website (`npm run screenshots`). No real people or books.
 */
import type { Page } from '@playwright/test';
import { crc32 } from 'node:zlib';
import { csrf } from './helpers.ts';

export type Lang = 'en' | 'sk' | 'de' | 'es';
type Texts = Record<Lang, string>;
const t = (en: string, sk: string, de: string, es: string): Texts => ({ en, sk, de, es });

interface Book {
	title: Texts;
	author: string;
	year: number;
	pages: number;
	genres: string[];
	/** two colours of the cover and its drawing */
	look: [string, string, 'sun' | 'waves' | 'hills' | 'rings' | 'stripes' | 'flower'];
	series?: [Texts, number];
	about?: Texts;
	/** shelf index, or none (an ebook) */
	shelf?: number;
	/** months ago it was finished, by which people, with which rating */
	read?: [number, number[], number];
}

const TIDES = t('The Tide Clock', 'Hodiny prílivu', 'Die Gezeitenuhr', 'El reloj de las mareas');
export const BOOKS: Book[] = [
	{
		title: t(
			'The Lighthouse Letters',
			'Listy z majáka',
			'Briefe vom Leuchtturm',
			'Cartas desde el faro'
		),
		author: 'Clara Winterfield',
		year: 2019,
		pages: 342,
		genres: ['fiction', 'historical'],
		look: ['#1f3a5f', '#f2c14e', 'sun'],
		shelf: 0,
		read: [1, [0, 1], 5],
		about: t(
			'A keeper’s daughter finds a bundle of unsent letters behind the lamp and sets out to deliver them, forty years late.',
			'Dcéra strážcu majáka nájde za lampou zväzok neodoslaných listov a rozhodne sa ich doručiť. So štyridsaťročným oneskorením.',
			'Die Tochter des Leuchtturmwärters findet hinter der Lampe ein Bündel nie abgeschickter Briefe und bringt sie auf den Weg, vierzig Jahre zu spät.',
			'La hija del farero encuentra tras la lámpara un fajo de cartas sin enviar y sale a entregarlas, con cuarenta años de retraso.'
		)
	},
	{
		title: t('Salt and Compass', 'Soľ a kompas', 'Salz und Kompass', 'Sal y brújula'),
		author: 'Clara Winterfield',
		year: 2021,
		pages: 388,
		genres: ['adventure', 'historical'],
		look: ['#0f5c63', '#e8efe9', 'waves'],
		series: [TIDES, 1],
		shelf: 0,
		read: [3, [0], 4]
	},
	{
		title: t('The Second Harbour', 'Druhý prístav', 'Der zweite Hafen', 'El segundo puerto'),
		author: 'Clara Winterfield',
		year: 2023,
		pages: 401,
		genres: ['adventure', 'historical'],
		look: ['#12454f', '#f0a868', 'waves'],
		series: [TIDES, 2],
		shelf: 0
	},
	{
		title: t(
			'Murder at Quince Lane',
			'Vražda na Dulovej ulici',
			'Mord in der Quittengasse',
			'Asesinato en la calle del Membrillo'
		),
		author: 'Edmund Farrow',
		year: 2016,
		pages: 276,
		genres: ['crime'],
		look: ['#3b1f2b', '#db504a', 'stripes'],
		shelf: 0,
		read: [5, [1], 4]
	},
	{
		title: t('The Quiet Orchard', 'Tichý sad', 'Der stille Obstgarten', 'El huerto callado'),
		author: 'Ines Marlow',
		year: 2012,
		pages: 254,
		genres: ['fiction'],
		look: ['#4f772d', '#f7f0d8', 'hills'],
		shelf: 0,
		read: [7, [0], 5]
	},
	{
		title: t(
			'Moss, Fern, Stone',
			'Mach, papraď, kameň',
			'Moos, Farn, Stein',
			'Musgo, helecho, piedra'
		),
		author: 'Jonas Aldergrove',
		year: 2020,
		pages: 198,
		genres: ['nature', 'science'],
		look: ['#2d4a3e', '#b7d3a8', 'rings'],
		shelf: 1,
		read: [2, [1], 4]
	},
	{
		title: t(
			'A Short Walk Through Time',
			'Krátka prechádzka časom',
			'Ein kurzer Gang durch die Zeit',
			'Un breve paseo por el tiempo'
		),
		author: 'Ravi Lindqvist',
		year: 2018,
		pages: 312,
		genres: ['science', 'history'],
		look: ['#22223b', '#9a8c98', 'rings'],
		shelf: 1
	},
	{
		title: t('Bread on Sunday', 'Nedeľný chlieb', 'Sonntagsbrot', 'Pan de domingo'),
		author: 'Marta Hollyoak',
		year: 2022,
		pages: 224,
		genres: ['cooking'],
		look: ['#c8553d', '#fbe9d0', 'sun'],
		shelf: 1
	},
	{
		title: t(
			'The Fox Who Counted Stars',
			'Líška, čo rátala hviezdy',
			'Der Fuchs, der Sterne zählte',
			'El zorro que contaba estrellas'
		),
		author: 'Pia Thistledown',
		year: 2017,
		pages: 48,
		genres: ['children', 'fairy_tales'],
		look: ['#2b2d6e', '#ff9f1c', 'sun'],
		shelf: 2,
		read: [0, [0, 2], 5]
	},
	{
		title: t(
			'Grandpa’s Flying Shed',
			'Dedkova lietajúca kôlňa',
			'Opas fliegender Schuppen',
			'El cobertizo volador del abuelo'
		),
		author: 'Pia Thistledown',
		year: 2020,
		pages: 64,
		genres: ['children', 'humor'],
		look: ['#3d8bbf', '#ffe066', 'hills'],
		shelf: 2,
		read: [4, [1, 2], 5]
	},
	{
		title: t('The Paper Dragon', 'Papierový drak', 'Der Papierdrache', 'El dragón de papel'),
		author: 'Theo Brambleby',
		year: 2015,
		pages: 156,
		genres: ['children', 'fantasy'],
		look: ['#8e2f3c', '#f6bd60', 'waves'],
		shelf: 2,
		read: [8, [2], 4]
	},
	{
		title: t(
			'Forget-me-not Summer',
			'Nezábudkové leto',
			'Vergissmeinnichtsommer',
			'Verano de nomeolvides'
		),
		author: 'Ines Marlow',
		year: 2014,
		pages: 289,
		genres: ['romance', 'fiction'],
		look: ['#7ea6d8', '#fdf6e3', 'flower'],
		shelf: 0,
		read: [9, [0], 3]
	},
	{
		title: t(
			'Station Nine Is Silent',
			'Stanica deväť mlčí',
			'Station neun schweigt',
			'La estación nueve calla'
		),
		author: 'Kaito Verne-Hall',
		year: 2024,
		pages: 367,
		genres: ['scifi', 'thriller'],
		look: ['#0b132b', '#5bc0be', 'rings'],
		read: [6, [1], 5]
	},
	{
		title: t(
			'The Glass Meridian',
			'Sklenený poludník',
			'Der gläserne Meridian',
			'El meridiano de cristal'
		),
		author: 'Kaito Verne-Hall',
		year: 2021,
		pages: 420,
		genres: ['scifi'],
		look: ['#3a0ca3', '#f7aef8', 'stripes'],
		shelf: 3
	},
	{
		title: t(
			'How Cities Breathe',
			'Ako dýchajú mestá',
			'Wie Städte atmen',
			'Cómo respiran las ciudades'
		),
		author: 'Ravi Lindqvist',
		year: 2023,
		pages: 266,
		genres: ['essays', 'art'],
		look: ['#6d6875', '#ffcdb2', 'stripes'],
		shelf: 3
	},
	{
		title: t('Winter Poems', 'Zimné básne', 'Wintergedichte', 'Poemas de invierno'),
		author: 'Sofia Lindenau',
		year: 1998,
		pages: 96,
		genres: ['poetry'],
		look: ['#dfe7ee', '#34506b', 'flower'],
		shelf: 3,
		read: [10, [0], 5]
	},
	{
		title: t(
			'The Cartographer’s Cat',
			'Kartografova mačka',
			'Die Katze des Kartografen',
			'La gata del cartógrafo'
		),
		author: 'Edmund Farrow',
		year: 2011,
		pages: 231,
		genres: ['fantasy', 'humor'],
		look: ['#d4a373', '#3a2e39', 'hills'],
		shelf: 3,
		read: [11, [1], 4]
	},
	{
		title: t(
			'Learning to Stand Still',
			'Naučiť sa zastať',
			'Stillstehen lernen',
			'Aprender a detenerse'
		),
		author: 'Marta Hollyoak',
		year: 2019,
		pages: 208,
		genres: ['psychology', 'self_help'],
		look: ['#84a59d', '#f6ede2', 'sun'],
		shelf: 1
	}
];

const W = {
	library: t('Our library', 'Naša knižnica', 'Unsere Bibliothek', 'Nuestra biblioteca'),
	living: t('Living room', 'Obývačka', 'Wohnzimmer', 'Salón'),
	kids: t('Children’s room', 'Detská izba', 'Kinderzimmer', 'Habitación infantil'),
	white: t('White bookcase', 'Biely regál', 'Weißes Regal', 'Estantería blanca'),
	low: t('Low bookcase', 'Nízky regál', 'Niedriges Regal', 'Estantería baja'),
	shelf: t('Shelf', 'Polica', 'Regalbrett', 'Estante'),
	reader: t('Emma', 'Ema', 'Emma', 'Emma'),
	child: t('Lily', 'Lilka', 'Lilli', 'Lili'),
	friend: t('Nina (neighbour)', 'Nina (suseda)', 'Nina (Nachbarin)', 'Nina (vecina)'),
	list: t('For the holidays', 'Na dovolenku', 'Für den Urlaub', 'Para las vacaciones'),
	bedtime: t('Bedtime stories', 'Pred spaním', 'Gutenachtgeschichten', 'Cuentos para dormir'),
	quote: t(
		'A letter is only late once nobody waits for it.',
		'List mešká až vtedy, keď naň už nikto nečaká.',
		'Ein Brief ist erst dann zu spät, wenn niemand mehr auf ihn wartet.',
		'Una carta solo llega tarde cuando ya nadie la espera.'
	),
	thoughts: t(
		'Read it in two evenings.',
		'Prečítané za dva večery.',
		'An zwei Abenden gelesen.',
		'Leído en dos tardes.'
	),
	proposal: t(
		'Books from the photo of the white bookcase',
		'Knihy z fotky bieleho regála',
		'Bücher vom Foto des weißen Regals',
		'Libros de la foto de la estantería blanca'
	),
	reason: t(
		'Spine on the shelf photo, third from the left',
		'Chrbát na fotke police, tretí zľava',
		'Buchrücken auf dem Regalfoto, dritter von links',
		'Lomo en la foto del estante, tercero por la izquierda'
	),
	chapter: t('Chapter', 'Kapitola', 'Kapitel', 'Capítulo'),
	text: t(
		'The lamp had been dark for three winters when Ada climbed the stairs again. Salt had crept into the hinges, and the door gave way with the sigh of someone woken too early. She set the lantern on the sill and waited for her eyes to remember the room.|Behind the great lens, where the brass met the wall, a corner of paper showed. She pulled, gently, and the whole bundle came: thirty-one letters, tied with fishing line, every one of them addressed and none of them sent.|“A letter is only late once nobody waits for it,” her father used to say. Ada counted the envelopes twice. Then she went down to look for her boots.|By morning the wind had turned. The harbour lay flat as a page, and the first name on the first envelope belonged to a village two days up the coast.',
		'Lampa bola zhasnutá už tretiu zimu, keď Ada znova vyšla po schodoch. Soľ sa vkradla do pántov a dvere povolili s povzdychom človeka, ktorého zobudili priskoro. Položila lampáš na parapet a čakala, kým si oči spomenú na izbu.|Za veľkou šošovkou, tam, kde sa mosadz dotýkala steny, trčal roh papiera. Jemne potiahla a vyšiel celý zväzok: tridsaťjeden listov previazaných rybárskym vlascom, každý s adresou a ani jeden odoslaný.|„List mešká až vtedy, keď naň už nikto nečaká,“ hovorieval jej otec. Ada spočítala obálky dvakrát. Potom zišla dolu hľadať svoje čižmy.|Do rána sa vietor otočil. Prístav ležal hladký ako stránka a prvé meno na prvej obálke patrilo do dediny dva dni cesty po pobreží.',
		'Die Lampe war den dritten Winter dunkel, als Ada wieder die Treppe hinaufstieg. Salz war in die Angeln gekrochen, und die Tür gab nach mit dem Seufzer eines zu früh Geweckten. Sie stellte die Laterne auf den Sims und wartete, bis sich ihre Augen an den Raum erinnerten.|Hinter der großen Linse, wo das Messing die Wand berührte, schaute eine Papierecke hervor. Sie zog behutsam, und das ganze Bündel kam: einunddreißig Briefe, mit Angelschnur verschnürt, jeder adressiert und keiner abgeschickt.|„Ein Brief ist erst dann zu spät, wenn niemand mehr auf ihn wartet“, sagte ihr Vater immer. Ada zählte die Umschläge zweimal. Dann ging sie hinunter und suchte ihre Stiefel.|Am Morgen hatte der Wind gedreht. Der Hafen lag glatt wie eine Seite, und der erste Name auf dem ersten Umschlag gehörte in ein Dorf zwei Tagesreisen die Küste hinauf.',
		'La lámpara llevaba tres inviernos apagada cuando Ada volvió a subir la escalera. La sal se había metido en las bisagras y la puerta cedió con el suspiro de quien despierta demasiado pronto. Dejó el farol en el alféizar y esperó a que sus ojos recordaran la habitación.|Detrás de la gran lente, donde el latón tocaba la pared, asomaba una esquina de papel. Tiró con cuidado y salió el fajo entero: treinta y una cartas atadas con sedal, todas con dirección y ninguna enviada.|«Una carta solo llega tarde cuando ya nadie la espera», solía decir su padre. Ada contó los sobres dos veces. Luego bajó a buscar sus botas.|Por la mañana el viento había cambiado. El puerto estaba liso como una página, y el primer nombre del primer sobre era de una aldea a dos días de camino por la costa.'
	)
};

/** A cover drawn on a canvas, as base64 JPEG. */
async function cover(page: Page, title: string, author: string, look: Book['look']) {
	return page.evaluate(
		async ({ title, author, look: [back, ink, motif] }) => {
			await document.fonts.ready;
			const c = document.createElement('canvas');
			const w = (c.width = 600);
			const h = (c.height = 900);
			const g = c.getContext('2d')!;
			g.fillStyle = back;
			g.fillRect(0, 0, w, h);
			g.fillStyle = g.strokeStyle = ink;
			g.lineWidth = 10;
			const arc = (x: number, y: number, r: number, line = false) => {
				g.beginPath();
				g.arc(x, y, r, 0, 7);
				if (line) g.stroke();
				else g.fill();
			};
			if (motif === 'sun') {
				arc(300, 560, 130);
				for (let i = 0; i < 5; i++) g.fillRect(60, 640 + i * 34, 480, 10);
			} else if (motif === 'waves') {
				for (let y = 470; y < 760; y += 46) {
					g.beginPath();
					for (let x = -20; x <= 620; x += 10) g.lineTo(x, y + Math.sin(x / 48 + y) * 16);
					g.stroke();
				}
			} else if (motif === 'hills') {
				arc(430, 480, 50);
				g.globalAlpha = 0.6;
				arc(150, 1010, 330);
				g.globalAlpha = 0.9;
				arc(480, 1080, 360);
				g.globalAlpha = 1;
			} else if (motif === 'rings') {
				for (let r = 30; r < 190; r += 32) arc(300, 590, r, true);
			} else if (motif === 'stripes') {
				for (let i = 0; i < 7; i++)
					g.fillRect(90 + i * 62, 420 + (i % 3) * 40, 26, 270 - (i % 2) * 70);
			} else {
				for (let i = 0; i < 5; i++)
					arc(300 + 82 * Math.sin((i * 6.283) / 5), 580 - 82 * Math.cos((i * 6.283) / 5), 58);
				g.fillStyle = back;
				arc(300, 580, 34);
				g.fillStyle = ink;
			}
			if (motif === 'hills') g.fillStyle = ink;
			g.textAlign = 'center';
			g.font = '600 62px "Fraunces Variable", Georgia, serif';
			const lines: string[] = [];
			for (const word of title.split(' ')) {
				const last = lines.at(-1);
				if (last !== undefined && g.measureText(`${last} ${word}`).width < 500)
					lines[lines.length - 1] = `${last} ${word}`;
				else lines.push(word);
			}
			lines.forEach((line, i) => g.fillText(line, 300, 140 + i * 72, 540));
			g.font = '500 32px "Nunito Sans Variable", sans-serif';
			if (motif === 'hills') g.fillStyle = back;
			g.fillText(author, 300, 850, 540);
			return c.toDataURL('image/jpeg', 0.92).split(',')[1]!;
		},
		{ title, author, look }
	);
}

/** A ZIP with stored (uncompressed) entries: enough for an EPUB. */
function zip(files: [string, string | Buffer][]): Buffer {
	const parts: Buffer[] = [];
	const central: Buffer[] = [];
	let offset = 0;
	for (const [name, content] of files) {
		const data = Buffer.from(content as string);
		const path = Buffer.from(name);
		const head = Buffer.alloc(26);
		head.writeUInt16LE(20, 0);
		head.writeUInt32LE(crc32(data), 10);
		head.writeUInt32LE(data.length, 14);
		head.writeUInt32LE(data.length, 18);
		head.writeUInt16LE(path.length, 22);
		const local = Buffer.concat([Buffer.from('PK\x03\x04'), head, path, data]);
		const tail = Buffer.alloc(14);
		tail.writeUInt32LE(offset, 10);
		central.push(Buffer.concat([Buffer.from('PK\x01\x02\x14\x00'), head, tail, path]));
		parts.push(local);
		offset += local.length;
	}
	const directory = Buffer.concat(central);
	const end = Buffer.alloc(18);
	end.writeUInt16LE(files.length, 4);
	end.writeUInt16LE(files.length, 6);
	end.writeUInt32LE(directory.length, 8);
	end.writeUInt32LE(offset, 12);
	return Buffer.concat([...parts, directory, Buffer.from('PK\x05\x06'), end]);
}

function epub(lang: Lang, title: string, author: string, image: string): Buffer {
	const chapters = [1, 2, 3, 4, 5].map((n) => `${W.chapter[lang]} ${n}`);
	const body = W.text[lang]
		.split('|')
		.map((p) => `<p>${p}</p>`)
		.join('');
	const id = (n: number) => `c${n + 1}`;
	return zip([
		['mimetype', 'application/epub+zip'],
		[
			'META-INF/container.xml',
			'<?xml version="1.0"?><container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container"><rootfiles><rootfile full-path="b.opf" media-type="application/oebps-package+xml"/></rootfiles></container>'
		],
		[
			'b.opf',
			`<?xml version="1.0" encoding="UTF-8"?><package xmlns="http://www.idpf.org/2007/opf" version="3.0" unique-identifier="id"><metadata xmlns:dc="http://purl.org/dc/elements/1.1/"><dc:identifier id="id">urn:uuid:demo-${lang}</dc:identifier><dc:title>${title}</dc:title><dc:creator>${author}</dc:creator><dc:language>${lang}</dc:language><meta name="cover" content="cover"/></metadata><manifest><item id="cover" href="cover.jpg" media-type="image/jpeg" properties="cover-image"/><item id="nav" href="nav.xhtml" media-type="application/xhtml+xml" properties="nav"/>${chapters.map((_, n) => `<item id="${id(n)}" href="${id(n)}.xhtml" media-type="application/xhtml+xml"/>`).join('')}</manifest><spine>${chapters.map((_, n) => `<itemref idref="${id(n)}"/>`).join('')}</spine></package>`
		],
		[
			'nav.xhtml',
			`<html xmlns="http://www.w3.org/1999/xhtml" xmlns:epub="http://www.idpf.org/2007/ops"><head><title>.</title></head><body><nav epub:type="toc"><ol>${chapters.map((c, n) => `<li><a href="${id(n)}.xhtml">${c}</a></li>`).join('')}</ol></nav></body></html>`
		],
		['cover.jpg', Buffer.from(image, 'base64')],
		...chapters.map((c, n): [string, string] => [
			`${id(n)}.xhtml`,
			`<html xmlns="http://www.w3.org/1999/xhtml"><head><title>${c}</title></head><body><h1>${c}</h1>${body}${body}</body></html>`
		])
	]);
}

export interface Demo {
	lib: string;
	/** the first book: read, quoted, with an ebook */
	work: string;
	file: string;
	bookcase: string;
	changeSet: string;
}

/** Create the library. The user must be signed in. */
export async function seedDemo(page: Page, lang: Lang): Promise<Demo> {
	const headers = { 'X-CSRF-Token': await csrf(page) };
	const call = async (method: 'get' | 'post', path: string, options: object = {}) => {
		const r = await page.request[method](`/api/v1/${path}`, { headers, ...options });
		if (!r.ok()) throw new Error(`${path}: ${r.status()} ${await r.text()}`);
		return r.json();
	};
	const lib: string = (await call('post', 'libraries', { data: { name: W.library[lang] } })).id;
	const get = (path: string) => call('get', `libraries/${lib}/${path}`);
	const post = (path: string, data: object) => call('post', `libraries/${lib}/${path}`, { data });

	const day = (daysAgo: number) =>
		new Date(Date.now() - daysAgo * 86_400_000).toISOString().slice(0, 10);

	const shelves: string[] = [];
	const cases: string[] = [];
	for (const [room, name, count] of [
		[W.living, W.white, 3],
		[W.kids, W.low, 2]
	] as const) {
		const { id: room_id } = await post('rooms', { name: room[lang] });
		const { id: bookcase_id } = await post('bookcases', { name: name[lang], room_id });
		cases.push(bookcase_id);
		for (let i = 0; i < count; i++)
			shelves.push(
				(await post('shelves', { bookcase_id, position: i, name: `${W.shelf[lang]} ${i + 1}` })).id
			);
	}
	// shelf numbers in BOOKS: 0, 1, 3 in the living room, 2 in the children's room
	const place = [shelves[0], shelves[1], shelves[3], shelves[2]];

	const me = (await get('people')).items[0].id as string;
	const people = [me];
	for (const name of [W.reader, W.child])
		people.push((await post('people', { kind: 'household', name: name[lang] })).id);
	const friend = (await post('people', { kind: 'contact', name: W.friend[lang] })).id;

	const works: string[] = [];
	const items: string[] = [];
	const onShelf = [0, 0, 0, 0];
	let image = '';
	for (const b of BOOKS) {
		const title = b.title[lang];
		const jpeg = await cover(page, title, b.author, b.look);
		image ||= jpeg;
		const media = await call('post', `libraries/${lib}/media?kind=cover`, {
			multipart: {
				file: { name: 'cover.jpg', mimeType: 'image/jpeg', buffer: Buffer.from(jpeg, 'base64') }
			}
		});
		const added = await post('books', {
			work: {
				title,
				authors: [b.author],
				first_published_year: b.year,
				genres: b.genres,
				description: b.about?.[lang],
				original_language: lang,
				series_name: b.series?.[0][lang],
				series_position: b.series?.[1]
			},
			edition: {
				format: b.shelf === undefined ? 'ebook' : 'print_book',
				page_count: b.pages,
				published_year: b.year,
				publisher: 'Harbour & Quill',
				language: lang
			},
			cover_id: media.id,
			item:
				b.shelf === undefined
					? { kind: 'digital' }
					: {
							kind: 'physical',
							shelf_id: place[b.shelf],
							shelf_position: onShelf[b.shelf]!++,
							condition: 'very_good'
						}
		});
		works.push(added.work_id);
		items.push(added.item_id);
		if (b.read) {
			const [months, who, rating] = b.read;
			await post('readings', {
				work_id: added.work_id,
				status: 'finished',
				started_on: day(months * 30 + 16),
				finished_on: day(months * 30 + 3),
				rating,
				review: months === 1 ? W.thoughts[lang] : null,
				participants: who.map((i) => ({
					person_id: people[i],
					role: who.length > 1 && i < 2 && who.includes(2) ? 'read_aloud' : 'reader'
				}))
			});
		}
	}
	for (const [n, page_no] of [
		[2, 184],
		[14, 61]
	] as const)
		await post('readings', {
			work_id: works[n],
			status: 'reading',
			started_on: day(9 - (n % 5)),
			progress_page: page_no,
			participants: [{ person_id: people[n === 2 ? 0 : 1] }]
		});
	await post('notes', { work_id: works[0], kind: 'quote', text: W.quote[lang], page: '57' });
	await post('loans', {
		item_id: items[6],
		direction: 'out',
		person_id: friend,
		lent_on: day(20),
		due_on: day(-3)
	});
	await post('lists', { name: W.list[lang], work_ids: [works[2], works[13], works[4]] });
	await post('lists', { name: W.bedtime[lang], work_ids: [works[8], works[9], works[10]] });
	await post('wishes', { person_id: me, work_id: works[13], kind: 'read', priority: 2 });

	const file = await addEbook(page, lib, headers, works[0]!, {
		name: 'lighthouse.epub',
		mimeType: 'application/epub+zip',
		buffer: epub(lang, BOOKS[0]!.title[lang], BOOKS[0]!.author, image)
	});
	const changeSet = await propose(page, lib, W.proposal[lang], [
		{ op: 'create', entity: 'creator', ref: 'a', data: { name: 'Leonie Ashcombe' } },
		...[
			t(
				'The Clockmaker’s Garden',
				'Hodinárova záhrada',
				'Der Garten des Uhrmachers',
				'El jardín del relojero'
			),
			t(
				'Seven Rainy Mondays',
				'Sedem daždivých pondelkov',
				'Sieben verregnete Montage',
				'Siete lunes de lluvia'
			)
		].map((title, i) => ({
			op: 'create',
			entity: 'work',
			data: {
				title: title[lang],
				contributors: [{ creator_id: '$ref:a' }],
				genres: [i ? 'short_stories' : 'fiction']
			},
			reason: W.reason[lang],
			confidence: i ? 0.74 : 0.96
		}))
	]);
	return { lib, work: works[0]!, file, bookcase: cases[0]!, changeSet };
}

async function addEbook(
	page: Page,
	lib: string,
	headers: Record<string, string>,
	work: string,
	f: { name: string; mimeType: string; buffer: Buffer }
): Promise<string> {
	const base = `/api/v1/libraries/${lib}/file-imports`;
	const started = await page.request.post(base, {
		headers,
		data: { files: [{ name: f.name, size: f.buffer.length }], work_id: work }
	});
	if (!started.ok()) throw new Error(await started.text());
	const { id } = await started.json();
	await page.request.put(`${base}/${id}/files/0`, {
		headers: { ...headers, 'content-type': 'application/octet-stream' },
		data: f.buffer
	});
	await page.request.post(`${base}/${id}/finish`, { headers });
	for (let i = 0; i < 60; i++) {
		await page.waitForTimeout(250);
		const open = await page.request.get(`/api/v1/libraries/${lib}/files`);
		const files = open.ok() ? await open.json() : [];
		const found = (files.items ?? files)[0];
		if (found) return found.id as string;
	}
	throw new Error('the ebook was not imported');
}

/** Connect as Claude (OAuth with PKCE) and propose changes, as the connector does. */
export async function propose(page: Page, lib: string, title: string, changes: object[]) {
	const redirect = 'https://claude.ai/api/mcp/auth_callback';
	const base = new URL(page.url()).origin;
	const client = await (
		await page.request.post('/register', {
			data: {
				redirect_uris: [redirect],
				client_name: 'Claude',
				token_endpoint_auth_method: 'client_secret_post',
				grant_types: ['authorization_code', 'refresh_token'],
				response_types: ['code']
			}
		})
	).json();
	const verifier = Buffer.from(crypto.getRandomValues(new Uint8Array(32))).toString('base64url');
	const digest = await crypto.subtle.digest('SHA-256', new TextEncoder().encode(verifier));
	const query = new URLSearchParams({
		response_type: 'code',
		client_id: client.client_id,
		redirect_uri: redirect,
		code_challenge: Buffer.from(digest).toString('base64url'),
		code_challenge_method: 'S256',
		state: 'demo',
		resource: `${base}/mcp`
	});
	const consent = await page.request.get(`/authorize?${query}`, { maxRedirects: 0 });
	const key = new URL(consent.headers()['location']!).searchParams.get('request');
	const answer = await page.request.post(`/api/v1/oauth/requests/${key}`, {
		headers: { 'X-CSRF-Token': await csrf(page) },
		data: { approve: true, library_id: lib }
	});
	const code = new URL((await answer.json()).redirect_url).searchParams.get('code')!;
	const tokens = await (
		await page.request.post('/token', {
			form: {
				grant_type: 'authorization_code',
				code,
				redirect_uri: redirect,
				client_id: client.client_id,
				client_secret: client.client_secret,
				code_verifier: verifier,
				resource: `${base}/mcp`
			}
		})
	).json();
	const r = await page.request.post('/mcp', {
		headers: {
			authorization: `Bearer ${tokens.access_token}`,
			accept: 'application/json, text/event-stream',
			'mcp-protocol-version': '2025-11-25'
		},
		data: {
			jsonrpc: '2.0',
			id: 1,
			method: 'tools/call',
			params: { name: 'propose_changes', arguments: { title, changes } }
		}
	});
	const { result } = await r.json();
	if (result.isError) throw new Error(result.content[0].text);
	return result.structuredContent.change_set_id as string;
}
