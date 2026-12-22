/// <reference types="node" />
/** Screenshots for the website, from an invented library: `npm run screenshots`. */
import { test, type Page } from '@playwright/test';
import { mkdirSync, writeFileSync } from 'node:fs';
import { seedDemo, type Demo, type Lang } from './demo.ts';
import { csrf, signIn } from './helpers.ts';

const LANGS: Lang[] = ['en', 'sk', 'de', 'es'];
const DESKTOP = { width: 1280, height: 800 };
const PHONE = { width: 390, height: 800 };

const SHOTS: [string, typeof DESKTOP, (d: Demo) => string, 'light' | 'dark'][] = [
	['library', DESKTOP, (d) => `/l/${d.lib}`, 'light'],
	['library-dark', DESKTOP, (d) => `/l/${d.lib}`, 'dark'],
	['book', DESKTOP, (d) => `/l/${d.lib}/works/${d.work}`, 'light'],
	['bookcase', DESKTOP, (d) => `/l/${d.lib}/map/${d.bookcase}`, 'light'],
	['reading', DESKTOP, (d) => `/l/${d.lib}/reading?view=year`, 'light'],
	['stats', DESKTOP, (d) => `/l/${d.lib}/stats`, 'light'],
	['proposal', DESKTOP, (d) => `/l/${d.lib}/proposals/${d.changeSet}`, 'light'],
	['phone-library', PHONE, (d) => `/l/${d.lib}`, 'light'],
	['phone-book', PHONE, (d) => `/l/${d.lib}/works/${d.work}`, 'light'],
	['phone-reader', PHONE, (d) => `/read/${d.lib}/${d.file}`, 'light']
];

/** The page as WebP: Playwright writes only PNG and JPEG, the browser can convert. */
async function save(page: Page, converter: Page, path: string) {
	const png = (await page.screenshot({ animations: 'disabled' })).toString('base64');
	const webp = await converter.evaluate(async (data) => {
		const img = new Image();
		img.src = `data:image/png;base64,${data}`;
		await img.decode();
		const c = document.createElement('canvas');
		c.width = img.width;
		c.height = img.height;
		c.getContext('2d')!.drawImage(img, 0, 0);
		return c.toDataURL('image/webp', 0.86).split(',')[1]!;
	}, png);
	writeFileSync(path, Buffer.from(webp, 'base64'));
}

for (const lang of LANGS)
	test(`screenshots: ${lang}`, async ({ page, context }) => {
		test.setTimeout(180_000);
		await page.emulateMedia({ reducedMotion: 'reduce' });
		await signIn(page);
		await page.request.patch('/api/v1/auth/me', {
			headers: { 'X-CSRF-Token': await csrf(page) },
			data: { locale: lang, display_name: 'Clara' }
		});
		await page.evaluate((l) => localStorage.setItem('polica.locale', l), lang);
		const demo = await seedDemo(page, lang);
		const converter = await context.newPage();
		await converter.goto('about:blank');
		const dir = `../website/assets/screens/${lang}`;
		mkdirSync(dir, { recursive: true });
		for (const [name, size, path, colorScheme] of SHOTS) {
			await page.setViewportSize(size);
			await page.emulateMedia({ colorScheme });
			await page.goto(path(demo));
			await page.waitForLoadState('networkidle');
			// no empty strip where the scrollbar would be
			await page.addStyleTag({ content: 'html { scrollbar-gutter: auto !important }' });
			await page.waitForTimeout(700);
			await save(page, converter, `${dir}/${name}.webp`);
		}
		// the next language signs in with the Slovak texts
		await page.request.patch('/api/v1/auth/me', {
			headers: { 'X-CSRF-Token': await csrf(page) },
			data: { locale: 'sk' }
		});
	});
