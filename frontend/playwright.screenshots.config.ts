/** `npm run screenshots`: the pictures of the website (build the frontend first). */
import base from './playwright.config.ts';

export default {
	...base,
	testMatch: 'screenshots.ts',
	projects: [{ name: 'screenshots', use: { deviceScaleFactor: 2 } }]
};
