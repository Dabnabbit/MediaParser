/**
 * One small inline-SVG icon set, so glyphs look the same on every platform
 * (Unicode symbols fall back to whatever font the OS has, and some render as emoji).
 *
 *   icon('trash')                       -> '<svg class="icon" ...>' string for templates
 *   <span data-icon="chevron"></span>   -> filled in at load for static HTML
 *
 * Icons are 1em square and use currentColor, so existing font-size/colour rules apply.
 */
(function() {
    'use strict';

    const STROKE = 'fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"';
    const SHAPES = {
        chevron: `<path ${STROKE} d="M4 6.5l4 4 4-4"/>`,
        close:   `<path ${STROKE} d="M4 4l8 8M12 4l-8 8"/>`,
        check:   `<path ${STROKE} stroke-width="2" d="M3.5 8.5l3 3 6-7"/>`,
        circle:  `<circle ${STROKE} cx="8" cy="8" r="4.5"/>`,
        similar: `<path ${STROKE} d="M3 6.2c1.7-1.6 3.3-1.6 5 0s3.3 1.6 5 0M3 10.6c1.7-1.6 3.3-1.6 5 0s3.3 1.6 5 0"/>`,
        copies:  `<rect ${STROKE} x="5.5" y="5.5" width="7.5" height="7.5" rx="1.2"/><path ${STROKE} d="M10.5 3H4.2A1.2 1.2 0 0 0 3 4.2v6.3"/>`,
        trash:   `<path ${STROKE} d="M3 4.5h10M6.5 4.5V3h3v1.5M4.5 4.5l.6 8.5h5.8l.6-8.5M6.8 7v3.6M9.2 7v3.6"/>`,
        star:    `<path fill="currentColor" d="M8 1.8l1.9 3.9 4.3.6-3.1 3 .7 4.3L8 11.6l-3.8 2 .7-4.3-3.1-3 4.3-.6z"/>`,
        play:    `<path fill="currentColor" d="M5 3.2v9.6a.6.6 0 0 0 .9.5l7.7-4.8a.6.6 0 0 0 0-1L5.9 2.7a.6.6 0 0 0-.9.5z"/>`,
    };

    function icon(name) {
        const shape = SHAPES[name];
        if (!shape) return '';
        return `<svg class="icon icon-${name}" viewBox="0 0 16 16" width="1em" height="1em" aria-hidden="true" focusable="false">${shape}</svg>`;
    }

    function hydrate(root) {
        (root || document).querySelectorAll('[data-icon]').forEach(el => {
            if (!el.firstElementChild) el.innerHTML = icon(el.dataset.icon);
        });
    }

    window.icon = icon;
    window.hydrateIcons = hydrate;
    hydrate();
})();
