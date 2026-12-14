/**
 * Motion helpers. CSS animations are shortened globally for people who prefer
 * reduced motion (app.css); Svelte transitions run in JS, so they ask here.
 */
import { fade, fly, type FadeParams, type FlyParams } from 'svelte/transition';
import { cubicOut } from 'svelte/easing';

const reduced = () =>
	typeof matchMedia !== 'undefined' && matchMedia('(prefers-reduced-motion: reduce)').matches;

/** Slide in from slightly below (bars, toasts): 200 ms, eased out. */
export function rise(node: Element, params: FlyParams = {}) {
	return fly(node, {
		y: 16,
		duration: reduced() ? 0 : 200,
		easing: cubicOut,
		...params
	});
}

export function fadeQuick(node: Element, params: FadeParams = {}) {
	return fade(node, { duration: reduced() ? 0 : 150, ...params });
}
