/** WCAG 2.2 AA checks of every screen by axe, in the light and the dark look. */
import AxeBuilder from '@axe-core/playwright';
import { expect, test, type Page } from '@playwright/test';
import { seedDemo, type Demo } from './demo.ts';
import { signIn } from './helpers.ts';

const SCREENS: [string, (d: Demo) => string][] = [
	['library', (d) => `/l/${d.lib}`],
	['library as a table', (d) => `/l/${d.lib}?view=table`],
	['book', (d) => `/l/${d.lib}/works/${d.work}`],
	['book: readings', (d) => `/l/${d.lib}/works/${d.work}?tab=readings`],
	['book: notes', (d) => `/l/${d.lib}/works/${d.work}?tab=notes`],
	['book: editions', (d) => `/l/${d.lib}/works/${d.work}?tab=editions`],
	['add', (d) => `/l/${d.lib}/add`],
	['add by hand', (d) => `/l/${d.lib}/add?mode=manual`],
	['import from CSV', (d) => `/l/${d.lib}/add/csv`],
	['files', (d) => `/l/${d.lib}/files`],
	['map', (d) => `/l/${d.lib}/map`],
	['bookcase', (d) => `/l/${d.lib}/map/${d.bookcase}`],
	['reading', (d) => `/l/${d.lib}/reading`],
	['loans', (d) => `/l/${d.lib}/loans`],
	['wishes', (d) => `/l/${d.lib}/wishes`],
	['lists', (d) => `/l/${d.lib}/lists`],
	['notes', (d) => `/l/${d.lib}/notes`],
	['statistics', (d) => `/l/${d.lib}/stats`],
	['proposals', (d) => `/l/${d.lib}/proposals`],
	['proposal', (d) => `/l/${d.lib}/proposals/${d.changeSet}`],
	['history', (d) => `/l/${d.lib}/history`],
	['trash', (d) => `/l/${d.lib}/trash`],
	['library settings', (d) => `/l/${d.lib}/settings`],
	['reader', (d) => `/read/${d.lib}/${d.file}`],
	['print view', (d) => `/print/${d.lib}`],
	['account', () => '/settings'],
	['administration', () => '/admin'],
	['about', () => '/about'],
	['new library', () => '/libraries/new']
];

async function problems(page: Page): Promise<string[]> {
	const { violations } = await new AxeBuilder({ page })
		.withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa', 'wcag22aa', 'best-practice'])
		// The owner wants the app not to zoom on phones, like an installed app; the text
		// size follows the browser's setting and the reader has its own.
		.disableRules(['meta-viewport'])
		.analyze();
	return violations.flatMap((v) =>
		v.nodes.map(
			(n) => `${v.id}: ${n.target.join(' ')} – ${n.failureSummary?.split('\n')[1]?.trim()}`
		)
	);
}

test('every screen passes the accessibility checks', async ({ page }) => {
	test.setTimeout(240_000);
	await page.emulateMedia({ reducedMotion: 'reduce' });
	await page.goto('/login');
	await expect(page.getByRole('main')).toBeVisible();
	const found: Record<string, string[]> = {};
	const check = async (name: string) => {
		for (const colorScheme of ['light', 'dark'] as const) {
			await page.emulateMedia({ colorScheme });
			await page.waitForTimeout(300); // colours change gradually
			const list = await problems(page);
			if (list.length) found[`${name}, ${colorScheme}`] = list;
		}
		await page.emulateMedia({ colorScheme: 'light' });
	};
	await check('sign in');
	await signIn(page);
	const demo = await seedDemo(page, 'sk');
	for (const [name, path] of SCREENS) {
		await page.goto(path(demo));
		await page.waitForLoadState('networkidle');
		await check(name);
	}
	expect(found).toEqual({});
});

test('the main things work with the keyboard alone', async ({ page }, info) => {
	test.skip(info.project.name === 'mobile', 'a keyboard belongs to the desktop');
	await signIn(page);
	const { lib, work } = await seedDemo(page, 'sk');
	await page.goto(`/l/${lib}`);
	await expect(page.getByRole('heading', { level: 1 })).toBeVisible();

	// the first Tab offers to skip the menu
	await page.keyboard.press('Tab');
	const skip = page.getByRole('link', { name: 'Preskočiť na obsah' });
	await expect(skip).toBeFocused();
	await expect(skip).toBeInViewport();
	await page.keyboard.press('Enter');
	await expect(page.locator('main')).toBeFocused();

	// a menu opens, moves by arrows and gives the focus back
	await page.goto(`/l/${lib}/works/${work}`);
	const more = page.getByRole('main').getByRole('button', { name: 'Ďalšie možnosti' });
	await more.focus();
	await page.keyboard.press('Enter');
	await page.keyboard.press('ArrowDown');
	await expect(page.getByRole('menuitem').and(page.locator(':focus'))).toHaveCount(1);
	await page.keyboard.press('Escape');
	await expect(more).toBeFocused();

	// tabs move by arrows
	await page.getByRole('tab').first().focus();
	await page.keyboard.press('ArrowRight');
	await expect(page.getByRole('tab').nth(1)).toHaveAttribute('aria-selected', 'true');
});
