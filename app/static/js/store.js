/**
 * App store: one place for state that several handlers share.
 *
 * Before this, each handler kept its own copy (the review job id lived in
 * ResultsHandler and FilterHandler, the mode in FilterHandler and the details
 * panel, strict workflow in FilterHandler, the settings toggle and
 * localStorage) and they drifted apart. Handlers now expose those fields as
 * accessors over this store, so there is a single value to read and write.
 *
 *   appStore.get('mode')
 *   appStore.set({ mode: 'similar' })            // notifies subscribers of changed keys
 *   const off = appStore.subscribe('mode', (value, previous) => { ... })
 *
 * Loaded before every handler (see base.html). Plain script, no build step.
 */
(function() {
    'use strict';

    const STRICT_KEY = 'strictWorkflow';

    function readStrict() {
        try {
            return localStorage.getItem(STRICT_KEY) !== 'false';
        } catch (e) {
            return true;
        }
    }

    const state = {
        reviewJobId: null,          // the import job being reviewed
        mode: 'unreviewed',         // current workflow stage / view
        strictMode: readStrict(),   // later stages locked until earlier ones are empty
        counts: {},                 // file counts per mode, as last reported by the server
        selection: new Set(),       // ids of the selected files (one Set, shared by every view)
        viewerActive: false,        // the viewer is open over the grid
    };

    const subscribers = new Map();  // key -> Set<fn>

    const appStore = {
        get(key) {
            return state[key];
        },

        /**
         * Apply a patch. Subscribers run after the whole patch is applied, once
         * per changed key. Objects are compared by identity: pass a new object.
         */
        set(patch) {
            const changed = [];
            for (const key of Object.keys(patch)) {
                if (!(key in state)) {
                    console.warn(`appStore: unknown key "${key}"`);
                    continue;
                }
                const previous = state[key];
                if (previous === patch[key]) continue;
                state[key] = patch[key];
                changed.push([key, patch[key], previous]);
            }
            for (const [key, value, previous] of changed) {
                if (key === 'strictMode') {
                    try { localStorage.setItem(STRICT_KEY, String(value)); } catch (e) { /* private mode */ }
                }
                const fns = subscribers.get(key);
                if (!fns) continue;
                for (const fn of [...fns]) {
                    try {
                        fn(value, previous);
                    } catch (err) {
                        console.error(`appStore: subscriber for "${key}" failed`, err);
                    }
                }
            }
        },

        /**
         * Tell subscribers that a value was changed in place (a Set or object
         * mutated rather than replaced), which set() cannot see.
         */
        touch(key) {
            const fns = subscribers.get(key);
            if (!fns) return;
            for (const fn of [...fns]) {
                try {
                    fn(state[key], state[key]);
                } catch (err) {
                    console.error(`appStore: subscriber for "${key}" failed`, err);
                }
            }
        },

        subscribe(key, fn) {
            if (!subscribers.has(key)) subscribers.set(key, new Set());
            subscribers.get(key).add(fn);
            return () => subscribers.get(key)?.delete(fn);
        },

        /**
         * Define `obj[prop]` as a read/write view of a store key.
         */
        bind(obj, prop, key) {
            Object.defineProperty(obj, prop, {
                configurable: true,
                get() { return state[key]; },
                set(value) { appStore.set({ [key]: value }); },
            });
        },

        /**
         * Define `obj[prop]` as a read-only view: assignments are ignored, so a
         * handler that only mirrors the value cannot overwrite it.
         */
        bindReadOnly(obj, prop, key) {
            Object.defineProperty(obj, prop, {
                configurable: true,
                get() { return state[key]; },
                set() { /* owned elsewhere */ },
            });
        },
    };

    window.appStore = appStore;
})();
