/**
 * Stage banner: one line above the grid saying which step this is, what is
 * left in it, and the bulk action most people want next.
 *
 * It adds no new behaviour. The buttons call the same FilterHandler methods as
 * the stage menus (which confirm with counts before doing anything); the banner
 * only puts the usual next step where it can be seen. Driven by the app store.
 */
(function() {
    'use strict';

    const el = () => document.getElementById('stage-banner');
    const n = v => Number(v || 0).toLocaleString();

    function describe(mode, c) {
        const high = c.high || 0;
        switch (mode) {
            case 'duplicates':
                return {
                    step: 'Step 1 of 3: duplicates.',
                    text: `${n(c.duplicates)} files are copies of another file. ${n(high)} are near-identical (H); the starred copy in each group is the one suggested to keep.`,
                    primary: high ? { label: 'Keep starred in all H groups', run: f => f.autoResolveByConfidence('duplicates', 'high') } : null,
                };
            case 'similar':
                return {
                    step: 'Step 2 of 3: similar photos.',
                    text: `${n(c.similar)} files look alike (bursts, edits, resizes). Keep one, several or all in each group.`,
                    primary: high ? { label: 'Keep starred in all H groups', run: f => f.autoResolveByConfidence('similar', 'high') } : null,
                    secondary: { label: 'Keep all', run: f => f.keepAllInMode('similar') },
                };
            case 'unreviewed':
                return {
                    step: 'Step 3 of 3: dates.',
                    text: `${n(c.unreviewed)} files need their date confirmed. ${n(high)} have a date several sources agree on (H).`,
                    primary: high ? { label: `Accept all ${n(high)} H dates`, run: f => f._bulkReviewByConfidence('accept_review', 'high') } : null,
                };
            case 'reviewed':
                return {
                    step: 'Reviewed.',
                    text: (c.duplicates || c.similar || c.unreviewed)
                        ? `${n(c.reviewed)} files are ready. Export becomes available when nothing is left in the other stages.`
                        : `${n(c.reviewed)} files are ready. Choose Export in the top bar to write them to the output folder.`,
                };
            case 'discarded':
                return { step: 'Discarded.', text: `${n(c.discards)} files will not be exported. They can be restored until the export is finalized.` };
            case 'failed':
                return { step: 'Failed.', text: `${n(c.failed)} files could not be read and will not be exported.` };
            default:
                return null;
        }
    }

    function render() {
        const root = el();
        if (!root || !window.appStore) return;
        const info = describe(window.appStore.get('mode'), window.appStore.get('counts') || {});
        if (!info) { root.hidden = true; return; }

        root.hidden = false;
        root.querySelector('.stage-banner-step').textContent = info.step;
        root.querySelector('.stage-banner-text').textContent = ' ' + info.text;

        const actions = root.querySelector('.stage-banner-actions');
        actions.replaceChildren();
        for (const [action, cls] of [[info.primary, 'btn btn-primary'], [info.secondary, 'btn btn-secondary']]) {
            if (!action) continue;
            const btn = document.createElement('button');
            btn.type = 'button';
            btn.className = cls;
            btn.textContent = action.label;
            btn.addEventListener('click', () => { if (window.filterHandler) action.run(window.filterHandler); });
            actions.appendChild(btn);
        }
    }

    function init() {
        if (!window.appStore) return;
        window.appStore.subscribe('mode', render);
        window.appStore.subscribe('counts', render);
        render();
    }

    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', init);
    } else {
        init();
    }
})();
