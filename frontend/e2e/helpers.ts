import type { Page } from '@playwright/test';

// One shared instance: the first test creates the administrator, later tests sign in.
export const EMAIL = 'eva@example.org';
export const PASSWORD = 'modré nezábudky kvitnú';

export async function signIn(page: Page) {
	await page.goto('/');
	await page.waitForURL(/\/(login|setup|l\/)/);
	if (page.url().includes('/setup')) {
		await page.fill('#code', 'E2E-CODE');
		await page.fill('#name', 'Eva Vzorová');
		await page.fill('#email', EMAIL);
		await page.fill('#password', PASSWORD);
		await page.fill('#password2', PASSWORD);
		await page.getByRole('button', { name: 'Vytvoriť účet' }).click();
		await page.waitForURL(/libraries\/new/);
		await page.fill('#name', 'Testovacia knižnica');
		await page.getByRole('button', { name: 'Vytvoriť knižnicu' }).click();
	} else if (page.url().includes('/login')) {
		await page.fill('#email', EMAIL);
		await page.fill('#password', PASSWORD);
		await page.getByRole('button', { name: 'Prihlásiť sa' }).click();
	}
	await page.waitForURL(/\/l\/[0-9a-f-]+/);
}

/** The CSRF token of the signed-in session, for API calls from a test. */
export async function csrf(page: Page): Promise<string> {
	const res = await page.request.get('/api/v1/auth/session');
	return ((await res.json()) as { csrf_token: string }).csrf_token;
}
