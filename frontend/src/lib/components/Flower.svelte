<script lang="ts">
	// Forget-me-not: five rounded petals with a butter-yellow centre.
	let {
		size = 24,
		tone = 'petal',
		class: klass = ''
	}: { size?: number; tone?: 'petal' | 'soft' | 'muted'; class?: string } = $props();
	const petal = $derived(
		tone === 'petal'
			? 'var(--c-petal)'
			: tone === 'soft'
				? 'var(--c-petal-soft)'
				: 'var(--c-outline)'
	);
</script>

<svg width={size} height={size} viewBox="0 0 24 24" class={klass} aria-hidden="true">
	<circle cx="12" cy="6.2" r="3.4" fill={petal} />
	<circle cx="17.5" cy="10.2" r="3.4" fill={petal} />
	<circle cx="15.4" cy="16.7" r="3.4" fill={petal} />
	<circle cx="8.6" cy="16.7" r="3.4" fill={petal} />
	<circle cx="6.5" cy="10.2" r="3.4" fill={petal} />
	<circle cx="12" cy="12" r="2.7" fill="var(--c-accent)" />
</svg>
