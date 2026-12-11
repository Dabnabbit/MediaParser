/**
 * ViewportDetailsPanel - Details panel for viewport examination mode
 *
 * Shows file information, timestamps, tags, and actions in a slide-out panel.
 * Integrates with timestampHandler and tagsHandler for full functionality.
 * Responds to viewport events to update content.
 */

class ViewportDetailsPanel {
    constructor() {
        this.panel = null;
        this.currentFile = null;
        this.currentMode = null;  // Track current filter mode for context-aware actions
        this.isVisible = false;

        // Create panel element
        this.createPanel();
        this.initEventListeners();
    }

    /**
     * Create the panel DOM structure
     */
    createPanel() {
        this.panel = document.createElement('aside');
        this.panel.className = 'viewport-details-panel';
        this.panel.innerHTML = `
            <header class="vp-panel-header">
                <h3>File Details</h3>
                <button class="vp-panel-close" title="Close panel">&times;</button>
            </header>
            <div class="vp-panel-content">
                <!-- File info section -->
                <section class="vp-detail-section">
                    <h4>File</h4>
                    <dl class="vp-detail-list">
                        <dt>Name</dt>
                        <dd id="vp-filename" class="vp-filename">-</dd>
                        <dt>Size</dt>
                        <dd id="vp-filesize">-</dd>
                        <dt>Type</dt>
                        <dd id="vp-mimetype">-</dd>
                        <dt>Dimensions</dt>
                        <dd id="vp-dimensions">-</dd>
                    </dl>
                </section>

                <!-- Status section -->
                <section class="vp-detail-section">
                    <h4>Status</h4>
                    <div id="vp-status-badges" class="vp-status-badges">
                        <span id="vp-badge-confidence" class="vp-badge">-</span>
                    </div>
                </section>

                <!-- Duplicate info (shown only in duplicates mode) -->
                <section class="vp-detail-section vp-duplicate-info" id="vp-duplicate-section" style="display: none;">
                    <h4>Duplicate Group</h4>
                    <div class="vp-duplicate-context">
                        <span id="vp-duplicate-position">1 of 3</span>
                        <p class="vp-duplicate-quality" id="vp-duplicate-quality"></p>
                    </div>
                </section>

                <!-- Similar info (shown only in similar mode) -->
                <section class="vp-detail-section vp-similar-info" id="vp-similar-section" style="display: none;">
                    <h4>Similar Group</h4>
                    <div class="vp-similar-context">
                        <span id="vp-similar-position">1 of 3</span>
                        <div class="vp-similar-meta">
                            <span class="similar-type-badge" id="vp-similar-type">burst</span>
                            <span class="similar-confidence" id="vp-similar-confidence">high confidence</span>
                        </div>
                    </div>
                </section>

                <!-- Timestamp section - populated by timestampHandler -->
                <section class="vp-detail-section" id="vp-timestamp-section">
                    <h4>Timestamp</h4>
                    <div id="vp-timestamp-container">
                        <p class="vp-placeholder">Loading timestamp sources...</p>
                    </div>
                </section>

                <!-- Tags section - populated by tagsHandler -->
                <section class="vp-detail-section" id="vp-tags-section">
                    <h4>Tags</h4>
                    <div id="vp-tags-container" class="vp-tags">
                        <p class="vp-placeholder">No tags</p>
                    </div>
                </section>
            </div>

            <footer class="vp-panel-actions" id="vp-panel-actions">
                <!-- Actions are dynamically populated based on mode -->
            </footer>
        `;

        document.body.appendChild(this.panel);

        // Cache element references
        this.elements = {
            closeBtn: this.panel.querySelector('.vp-panel-close'),
            filename: this.panel.querySelector('#vp-filename'),
            filesize: this.panel.querySelector('#vp-filesize'),
            mimetype: this.panel.querySelector('#vp-mimetype'),
            dimensions: this.panel.querySelector('#vp-dimensions'),
            statusBadges: this.panel.querySelector('#vp-status-badges'),
            timestampContainer: this.panel.querySelector('#vp-timestamp-container'),
            tagsContainer: this.panel.querySelector('#vp-tags-container'),
            duplicateSection: this.panel.querySelector('#vp-duplicate-section'),
            duplicatePosition: this.panel.querySelector('#vp-duplicate-position'),
            duplicateQuality: this.panel.querySelector('#vp-duplicate-quality'),
            similarSection: this.panel.querySelector('#vp-similar-section'),
            similarPosition: this.panel.querySelector('#vp-similar-position'),
            similarType: this.panel.querySelector('#vp-similar-type'),
            similarConfidence: this.panel.querySelector('#vp-similar-confidence'),
            actionsFooter: this.panel.querySelector('#vp-panel-actions'),
        };
    }

    /**
     * Initialize event listeners
     */
    initEventListeners() {
        // Close button
        this.elements.closeBtn?.addEventListener('click', () => {
            // Go through the controller so the carousel layout shifts back too
            const controller = window.selectionHandler?.viewportController;
            if (controller?.hideDetailsPanel) {
                controller.hideDetailsPanel();
            } else {
                this.hide();
                window.dispatchEvent(new CustomEvent('viewportToggleDetails', {
                    detail: { visible: false }
                }));
            }
        });

        // Listen for viewport events
        window.addEventListener('viewportEnter', (e) => {
            this.currentMode = window.filterHandler?.getCurrentMode() || 'unreviewed';
            this.loadFile(e.detail.file);
            this.show();
        });

        window.addEventListener('viewportNavigate', (e) => {
            this.loadFile(e.detail.file);
        });

        // Hide panel when viewport exits
        window.addEventListener('viewportExit', () => {
            this.hide();
            this.reset();
        });

        // Toggle panel visibility
        window.addEventListener('viewportToggleDetails', (e) => {
            if (e.detail.visible) {
                this.show();
                if (e.detail.file) {
                    this.loadFile(e.detail.file);
                }
            } else {
                this.hide();
            }
        });

        // Listen for filter mode changes
        window.addEventListener('filterChange', (e) => {
            this.currentMode = e.detail?.mode || window.filterHandler?.getCurrentMode();
        });
    }

    /**
     * Show the panel
     */
    show() {
        this.isVisible = true;
        this.panel.classList.add('visible');
        document.body.classList.add('viewport-details-open');
    }

    /**
     * Hide the panel
     */
    hide() {
        this.isVisible = false;
        this.panel.classList.remove('visible');
        document.body.classList.remove('viewport-details-open');
    }

    /**
     * Toggle panel visibility
     */
    toggle() {
        if (this.isVisible) {
            this.hide();
        } else {
            this.show();
        }
    }

    /**
     * Reset panel to default state
     */
    reset() {
        this.currentFile = null;
        this.elements.filename.textContent = '-';
        this.elements.filesize.textContent = '-';
        this.elements.mimetype.textContent = '-';
        this.elements.dimensions.textContent = '-';
        this.elements.timestampContainer.innerHTML = '<p class="vp-placeholder">No timestamp data</p>';
        this.elements.tagsContainer.innerHTML = '<p class="vp-placeholder">No tags</p>';
        this.elements.duplicateSection.style.display = 'none';
        this.elements.similarSection.style.display = 'none';
        this.elements.actionsFooter.innerHTML = '';

        // Reset handlers
        if (window.timestampHandler) {
            window.timestampHandler.reset();
        }
        if (window.tagsHandler) {
            window.tagsHandler.reset();
        }
    }

    /**
     * Load file data into the panel
     * @param {Object} file - File data object
     */
    async loadFile(file) {
        if (!file) return;

        // Only the most recent request may update the panel. During fast
        // navigation an older response can arrive last and would otherwise
        // make the panel (and its actions) point at a file that is not shown.
        const requestSeq = this._loadSeq = (this._loadSeq || 0) + 1;

        // If we only have basic data, fetch full details
        // Check for timestamp_options since that's not included in file listings
        if (!file.timestamp_options && file.id) {
            try {
                const response = await fetch(`/api/files/${file.id}`);
                if (response.ok) {
                    const listed = file;
                    file = await response.json();
                    if (file.is_recommended === undefined) file.is_recommended = !!listed.is_recommended;
                }
            } catch (error) {
                console.error('Error fetching file details:', error);
            }
        }

        if (requestSeq !== this._loadSeq) return;

        this.currentFile = file;
        this.renderFileDetails();

        // Notify timestamp handler (only in unreviewed/reviewed modes)
        const showTimestamp = this.currentMode === 'unreviewed' || this.currentMode === 'reviewed';
        const timestampSection = this.panel.querySelector('#vp-timestamp-section');
        if (timestampSection) {
            timestampSection.style.display = showTimestamp ? '' : 'none';
        }
        if (showTimestamp && window.timestampHandler) {
            window.timestampHandler.setContainer(this.elements.timestampContainer);
            window.timestampHandler.loadForFile(file);
        }

        // Notify tags handler
        if (window.tagsHandler) {
            window.tagsHandler.setContainer(this.elements.tagsContainer);
            window.tagsHandler.loadForFile(file);
        }
    }

    /**
     * Render file details in the panel
     */
    renderFileDetails() {
        const file = this.currentFile;
        if (!file) return;

        // Basic info
        this.elements.filename.textContent = file.original_filename || '-';
        this.elements.filename.title = file.original_filename || '';
        this.elements.filesize.textContent = this.formatFileSize(file.file_size_bytes);
        this.elements.mimetype.textContent = file.mime_type || '-';
        this.elements.dimensions.textContent = this.formatDimensions(file);

        // Status badges
        this.renderStatusBadges(file);

        // Duplicate info (if in duplicates mode)
        this.renderDuplicateInfo(file);

        // Similar info (if in similar mode)
        this.renderSimilarInfo(file);

        // Hide tags section for failed files
        const tagsSection = this.panel.querySelector('#vp-tags-section');
        if (tagsSection) {
            tagsSection.style.display = (this.currentMode === 'failed') ? 'none' : '';
        }

        // Action buttons (context-aware)
        this.renderActionButtons(file);
    }

    /**
     * Render status badges
     */
    renderStatusBadges(file) {
        const badges = [];
        const mode = this.currentMode;
        const isFailed = !!file.processing_error || mode === 'failed';

        // Confidence — skip for failed files (not meaningful)
        if (!isFailed) {
            let confidence;
            if (mode === 'duplicates') {
                confidence = file.exact_group_confidence || file.confidence || 'none';
            } else if (mode === 'similar') {
                confidence = file.similar_group_confidence || file.confidence || 'none';
            } else {
                confidence = file.confidence || 'none';
            }
            badges.push(`<span class="vp-badge confidence-${confidence}">${confidence.toUpperCase()}</span>`);
        }

        // Failed — show error reason
        if (isFailed) {
            badges.push('<span class="vp-badge failed">Failed</span>');
            if (file.processing_error) {
                badges.push(`<div class="vp-error-reason">${window.escapeHtml(file.processing_error)}</div>`);
            }
        }

        // Reviewed
        if (file.reviewed_at) {
            badges.push('<span class="vp-badge reviewed">Reviewed</span>');
        }

        // Discarded
        if (file.discarded) {
            badges.push('<span class="vp-badge discarded">Discarded</span>');
        }

        // Duplicate
        if (file.exact_group_id || file.is_duplicate) {
            badges.push('<span class="vp-badge duplicate">Duplicate</span>');
        }

        // Similar
        if (file.similar_group_id || file.is_similar) {
            badges.push('<span class="vp-badge similar">Similar</span>');
        }

        this.elements.statusBadges.innerHTML = badges.join('');
    }

    /**
     * Render duplicate group information
     */
    renderDuplicateInfo(file) {
        const section = this.elements.duplicateSection;
        const isDuplicateMode = this.currentMode === 'duplicates';
        const isDuplicate = file.exact_group_id || file.is_duplicate;

        if (!isDuplicateMode || !isDuplicate) {
            section.style.display = 'none';
            return;
        }

        section.style.display = '';

        // Get position info from viewport controller
        const vpState = window.selectionHandler?.viewportController?.getState();
        if (vpState) {
            this.elements.duplicatePosition.textContent =
                `${vpState.currentIndex + 1} of ${vpState.total} in group`;
        }

        // Quality info
        const isRecommended = !!file.is_recommended;

        if (isRecommended) {
            this.elements.duplicateQuality.innerHTML =
                '<span class="vp-recommended">Recommended to keep</span> (highest quality)';
        } else {
            // Show quality metrics
            const metrics = [];
            if (file.width && file.height) {
                metrics.push(`${file.width}×${file.height}`);
            }
            if (file.file_size_bytes) {
                metrics.push(this.formatFileSize(file.file_size_bytes));
            }
            this.elements.duplicateQuality.textContent = metrics.join(' • ') || '';
        }
    }

    /**
     * Render similar group information
     */
    renderSimilarInfo(file) {
        const section = this.elements.similarSection;
        const isSimilarMode = this.currentMode === 'similar';
        const isSimilar = file.similar_group_id || file.is_similar;

        if (!isSimilarMode || !isSimilar) {
            section.style.display = 'none';
            return;
        }

        section.style.display = '';

        // Get position info from viewport controller
        const vpState = window.selectionHandler?.viewportController?.getState();
        if (vpState) {
            this.elements.similarPosition.textContent =
                `${vpState.currentIndex + 1} of ${vpState.total} in group`;
        }

        // Group type badge
        const groupType = file.similar_group_type || 'similar';
        this.elements.similarType.textContent = groupType;
        this.elements.similarType.setAttribute('data-type', groupType);

        // Confidence
        const confidence = file.similar_group_confidence || 'medium';
        this.elements.similarConfidence.textContent = `${confidence} confidence`;
    }

    /**
     * Render context-aware action buttons
     */
    renderActionButtons(file) {
        const footer = this.elements.actionsFooter;
        const isReviewed = !!file.reviewed_at;
        const isDiscarded = !!file.discarded;
        const isDuplicate = file.exact_group_id || file.is_duplicate;
        const isSimilar = file.similar_group_id || file.is_similar;
        const mode = this.currentMode;

        let html = '';

        if (mode === 'duplicates' && isDuplicate) {
            // Duplicate mode actions
            if (!isDiscarded) {
                html += `
                    <button class="btn btn-success vp-action" id="vp-keep-duplicate">
                        <span>Keep This, Discard Others</span> <kbd>K</kbd>
                    </button>
                    <button class="btn btn-secondary vp-action" id="vp-not-duplicate">
                        <span>Not a Duplicate</span> <kbd>N</kbd>
                    </button>
                    <div class="vp-action-divider"></div>
                    <button class="btn btn-danger vp-action" id="vp-discard">
                        <span>Discard</span> <kbd>D</kbd>
                    </button>
                `;
            } else {
                html += `
                    <button class="btn btn-secondary vp-action" id="vp-undiscard">
                        <span>Restore</span> <kbd>R</kbd>
                    </button>
                `;
            }
        } else if (mode === 'similar' && isSimilar) {
            // Similar mode actions
            if (!isDiscarded) {
                html += `
                    <button class="btn btn-success vp-action" id="vp-keep-similar">
                        <span>Keep This, Discard Others</span> <kbd>K</kbd>
                    </button>
                    <button class="btn btn-secondary vp-action" id="vp-keep-all-similar">
                        <span>Keep All</span> <kbd>A</kbd>
                    </button>
                    <button class="btn btn-secondary vp-action" id="vp-not-similar">
                        <span>Not Similar</span> <kbd>N</kbd>
                    </button>
                    <div class="vp-action-divider"></div>
                    <button class="btn btn-danger vp-action" id="vp-discard">
                        <span>Discard</span> <kbd>D</kbd>
                    </button>
                `;
            } else {
                html += `
                    <button class="btn btn-secondary vp-action" id="vp-undiscard">
                        <span>Restore</span> <kbd>R</kbd>
                    </button>
                `;
            }
        } else if (mode === 'discarded') {
            // Discarded mode - only restore action
            html += `
                <button class="btn btn-secondary vp-action" id="vp-undiscard">
                    <span>Restore</span> <kbd>R</kbd>
                </button>
            `;
        } else if (mode === 'failed') {
            // Failed mode - view only, no actions
        } else {
            // Standard review mode actions
            if (!isDiscarded && !isReviewed) {
                html += `
                    <button class="btn btn-primary vp-action" id="vp-confirm">
                        <span>Confirm & Next</span> <kbd>Enter</kbd>
                    </button>
                `;
            }
            if (!isDiscarded && isReviewed) {
                html += `
                    <button class="btn btn-primary vp-action" id="vp-save-date">
                        <span>Save Date</span> <kbd>Enter</kbd>
                    </button>
                    <button class="btn btn-secondary vp-action" id="vp-unreview">
                        Clear Review
                    </button>
                `;
            }
            if (!isDiscarded) {
                html += `
                    <div class="vp-action-divider"></div>
                    <button class="btn btn-danger vp-action" id="vp-discard">
                        <span>Discard</span> <kbd>D</kbd>
                    </button>
                `;
            }
            if (isDiscarded) {
                html += `
                    <button class="btn btn-secondary vp-action" id="vp-undiscard">
                        <span>Restore</span> <kbd>R</kbd>
                    </button>
                `;
            }
        }

        footer.innerHTML = html;

        // Attach event listeners
        this.attachActionListeners();
    }

    /**
     * Attach event listeners to action buttons
     */
    attachActionListeners() {
        const footer = this.elements.actionsFooter;

        footer.querySelector('#vp-confirm')?.addEventListener('click', () => this.confirmAndNext());
        footer.querySelector('#vp-unreview')?.addEventListener('click', () => this.unreviewFile());
        footer.querySelector('#vp-save-date')?.addEventListener('click', () => this.saveReviewedDate());
        footer.querySelector('#vp-discard')?.addEventListener('click', () => this.discardFile());
        footer.querySelector('#vp-undiscard')?.addEventListener('click', () => this.undiscardFile());
        footer.querySelector('#vp-keep-duplicate')?.addEventListener('click', () => this.keepDuplicate());
        footer.querySelector('#vp-not-duplicate')?.addEventListener('click', () => this.markNotDuplicate());
        footer.querySelector('#vp-keep-similar')?.addEventListener('click', () => this.keepSimilar());
        footer.querySelector('#vp-keep-all-similar')?.addEventListener('click', () => this.keepAllSimilar());
        footer.querySelector('#vp-not-similar')?.addEventListener('click', () => this.markNotSimilar());
    }

    // ==========================================
    // Actions
    // ==========================================

    /**
     * After a file action (confirm, unreview, discard, restore), update the tile,
     * remove it from the navigation set, advance to the next file, and refresh counts.
     * @param {Object} tileUpdates - Partial file data to merge into the tile
     * @returns {boolean} false if viewport was exited (caller should return early)
     */
    applyAndAdvance(tileUpdates) {
        const viewportController = window.selectionHandler?.viewportController;

        // Update the tile's cached data and badge
        const tile = viewportController?.tileManager?.getTile(this.currentFile.id);
        if (tile) {
            tile.updateFile(tileUpdates);
        }

        // Remove from nav set and advance (or exit if none left)
        if (viewportController) {
            const navFiles = viewportController.navigationFiles.filter(id => id !== this.currentFile.id);
            if (navFiles.length > 0) {
                viewportController.updateNavigationSet(navFiles);
                const newFile = viewportController.getCurrentFile();
                if (newFile) this.loadFile(newFile);
            } else {
                this.exitViewportAndRefresh();
                return false;
            }
        }

        window.resultsHandler?.loadSummary();
        return true;
    }

    /**
     * Save a changed date on a file that is already reviewed. The file stays
     * reviewed and stays on screen.
     */
    async saveReviewedDate() {
        if (!this.currentFile) return;
        const file = this.currentFile;
        const selected = window.timestampHandler?.getSelectedTimestamp();
        if (!selected?.value) {
            window.showToast('Choose or enter a date first', 'error');
            return;
        }
        const btn = this.elements.actionsFooter.querySelector('#vp-save-date');
        if (btn) btn.disabled = true;
        try {
            const response = await fetch(`/api/files/${file.id}/review`, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ final_timestamp: selected.value, source: selected.source })
            });
            if (!response.ok) throw new Error('Failed to save date');
            const updated = await response.json();
            file.reviewed_at = updated.reviewed_at;
            file.final_timestamp = updated.final_timestamp;
            const data = window.selectionHandler?.viewportController?.tileManager?.allFileData?.get(file.id);
            if (data) {
                data.reviewed_at = updated.reviewed_at;
                data.final_timestamp = updated.final_timestamp;
            }
            window.showToast('Date saved', 'success');
        } catch (error) {
            console.error('Error saving date:', error);
            window.showToast('Failed to save date', 'error');
        } finally {
            if (btn) btn.disabled = false;
        }
    }

    async confirmAndNext() {
        if (!this.currentFile) return;

        const btn = this.elements.actionsFooter.querySelector('#vp-confirm');
        if (btn) {
            btn.disabled = true;
            btn.textContent = 'Saving...';
        }

        try {
            const selectedTimestamp = window.timestampHandler?.getSelectedTimestamp();
            const timestampToSave = selectedTimestamp || {
                value: this.currentFile.detected_timestamp,
                source: this.currentFile.timestamp_source || 'detected'
            };

            const response = await fetch(`/api/files/${this.currentFile.id}/review`, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({
                    final_timestamp: timestampToSave.value,
                    source: timestampToSave.source
                })
            });

            if (!response.ok) throw new Error('Failed to save review');

            const updated = await response.json();
            this.currentFile.reviewed_at = updated.reviewed_at;
            this.currentFile.final_timestamp = updated.final_timestamp;

            if (!this.applyAndAdvance({ reviewed_at: updated.reviewed_at, final_timestamp: updated.final_timestamp })) return;

        } catch (error) {
            console.error('Error confirming:', error);
            window.showToast('Failed to save review', 'error');
        } finally {
            if (btn) {
                btn.disabled = false;
                btn.textContent = 'Confirm & Next';
            }
        }
    }

    async unreviewFile() {
        if (!this.currentFile) return;

        const btn = this.elements.actionsFooter.querySelector('#vp-unreview');
        if (btn) btn.disabled = true;

        try {
            const response = await fetch(`/api/files/${this.currentFile.id}/review`, {
                method: 'DELETE'
            });

            if (!response.ok) throw new Error('Failed to unreview');

            this.currentFile.reviewed_at = null;
            this.currentFile.final_timestamp = null;

            if (!this.applyAndAdvance({ reviewed_at: null, final_timestamp: null })) return;

        } catch (error) {
            console.error('Error unreviewing:', error);
            window.showToast('Failed to unreview', 'error');
        } finally {
            if (btn) btn.disabled = false;
        }
    }

    /**
     * Narrow a navigation set to the files in the current file's group.
     * With a multi-file selection the navigation set is the selection, which
     * can span several groups; "discard others" must never reach beyond one.
     */
    _groupMembers(allIds, field) {
        const groupId = this.currentFile?.[field];
        const data = window.selectionHandler?.viewportController?.tileManager?.allFileData;
        if (!groupId || !data) return [this.currentFile.id];
        return allIds.filter(id => data.get(id)?.[field] === groupId);
    }

    async discardFile() {
        if (!this.currentFile) return;
        // Captured now: the confirmation names this file, so act on this file
        const fileId = this.currentFile.id;

        const btn = this.elements.actionsFooter.querySelector('#vp-discard');
        const { confirmed } = await showModal({
            title: 'Discard File',
            body: `Discard "${window.escapeHtml(this.currentFile.original_filename)}"?`,
            confirmText: 'Discard',
            dangerous: true,
            anchor: btn
        });
        if (!confirmed) return;

        if (btn) btn.disabled = true;

        try {
            const response = await fetch(`/api/files/${fileId}/discard`, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' }
            });

            if (!response.ok) throw new Error('Failed to discard');

            this.currentFile.discarded = true;

            if (!this.applyAndAdvance({ discarded: true })) return;

        } catch (error) {
            console.error('Error discarding:', error);
            window.showToast('Failed to discard', 'error');
        } finally {
            if (btn) btn.disabled = false;
        }
    }

    async undiscardFile() {
        if (!this.currentFile) return;

        const btn = this.elements.actionsFooter.querySelector('#vp-undiscard');
        if (btn) btn.disabled = true;

        try {
            const response = await fetch(`/api/files/${this.currentFile.id}/discard`, {
                method: 'DELETE',
                headers: { 'Content-Type': 'application/json' }
            });

            if (!response.ok) throw new Error('Failed to restore');

            this.currentFile.discarded = false;

            if (!this.applyAndAdvance({ discarded: false })) return;

        } catch (error) {
            console.error('Error restoring:', error);
            window.showToast('Failed to restore', 'error');
        } finally {
            if (btn) btn.disabled = false;
        }
    }

    async keepDuplicate() {
        if (!this.currentFile) return;

        const viewportController = window.selectionHandler?.viewportController;
        if (!viewportController) return;

        // Get all files in the navigation set (the duplicate group)
        const allIds = this._groupMembers(viewportController.navigationFiles, 'exact_group_id');
        const currentId = this.currentFile.id;
        const othersToDiscard = allIds.filter(id => id !== currentId);

        if (othersToDiscard.length === 0) {
            // Only one file, nothing to discard
            this.exitViewportAndRefresh();
            return;
        }

        const btn = this.elements.actionsFooter.querySelector('#vp-keep-duplicate');
        const { confirmed } = await showModal({
            title: 'Keep Duplicate',
            body: `Keep "${window.escapeHtml(this.currentFile.original_filename)}" and discard ${othersToDiscard.length} other file(s)?`,
            confirmText: 'Keep This',
            dangerous: true,
            anchor: btn
        });
        if (!confirmed) return;
        if (btn) {
            btn.disabled = true;
            btn.textContent = 'Keeping...';
        }

        try {
            // Discard all other files in the group
            const response = await fetch('/api/files/bulk/discard', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({
                    file_ids: othersToDiscard,
                    reason: 'duplicate_resolution'
                })
            });

            if (!response.ok) throw new Error('Failed to discard duplicates');

            // Also clear the kept file's duplicate status
            await fetch('/api/files/bulk/not-duplicate', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ file_ids: [currentId] })
            });

            // Advance to next group (or exit and switch mode if none remain)
            this.advanceToNextGroup();

        } catch (error) {
            console.error('Error keeping duplicate:', error);
            window.showToast(`Failed to resolve duplicates: ${error.message}`, 'error');
        } finally {
            if (btn) {
                btn.disabled = false;
                btn.textContent = 'Keep This, Discard Others';
            }
        }
    }

    async markNotDuplicate() {
        if (!this.currentFile) return;
        const fileId = this.currentFile.id;

        const filename = this.currentFile.original_filename;
        const btn = this.elements.actionsFooter.querySelector('#vp-not-duplicate');
        const { confirmed } = await showModal({
            title: 'Not a Duplicate',
            body: `Remove "${window.escapeHtml(filename)}" from the duplicate group?`,
            confirmText: 'Remove',
            anchor: btn
        });
        if (!confirmed) return;
        if (btn) {
            btn.disabled = true;
            btn.textContent = 'Removing...';
        }

        try {
            const response = await fetch('/api/files/bulk/not-duplicate', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ file_ids: [fileId] })
            });

            if (!response.ok) throw new Error('Failed to remove from duplicate group');

            // Update navigation - remove this file from the set
            const viewportController = window.selectionHandler?.viewportController;
            if (viewportController) {
                const newNavFiles = viewportController.navigationFiles.filter(
                    id => id !== fileId
                );

                if (newNavFiles.length <= 1) {
                    // 0 or 1 file left — group is resolved
                    if (newNavFiles.length === 1) {
                        // Last file can't be a "duplicate" alone — clear its group
                        await fetch('/api/files/bulk/not-duplicate', {
                            method: 'POST',
                            headers: { 'Content-Type': 'application/json' },
                            body: JSON.stringify({ file_ids: newNavFiles })
                        });
                    }
                    // Advance to next duplicate group (or auto-switch mode)
                    this.advanceToNextGroup();
                } else {
                    // 2+ files remain — continue within the group
                    viewportController.updateNavigationSet(newNavFiles);
                    const newFile = viewportController.getCurrentFile();
                    if (newFile) this.loadFile(newFile);
                }
            }

        } catch (error) {
            console.error('Error removing from duplicate group:', error);
            window.showToast(`Failed to remove from duplicate group: ${error.message}`, 'error');
        } finally {
            if (btn) {
                btn.disabled = false;
                btn.textContent = 'Not a Duplicate';
            }
        }
    }

    async keepSimilar() {
        if (!this.currentFile) return;

        const viewportController = window.selectionHandler?.viewportController;
        if (!viewportController) return;

        // Get similar group context
        const groupId = this.currentFile.similar_group_id;
        if (!groupId) {
            console.warn('No similar_group_id found on file');
            return;
        }

        // Get all files in the navigation set (the similar group)
        const allIds = this._groupMembers(viewportController.navigationFiles, 'similar_group_id');
        const currentId = this.currentFile.id;
        const othersToDiscard = allIds.filter(id => id !== currentId);

        if (othersToDiscard.length === 0) {
            // Only one file, nothing to discard
            this.exitViewportAndRefresh();
            return;
        }

        const btn = this.elements.actionsFooter.querySelector('#vp-keep-similar');
        const { confirmed } = await showModal({
            title: 'Keep Similar',
            body: `Keep "${window.escapeHtml(this.currentFile.original_filename)}" and discard ${othersToDiscard.length} other file(s)?`,
            confirmText: 'Keep This',
            dangerous: true,
            anchor: btn
        });
        if (!confirmed) return;
        if (btn) {
            btn.disabled = true;
            btn.textContent = 'Keeping...';
        }

        try {
            // Use similar group resolution endpoint
            const response = await fetch(`/api/similar-groups/${groupId}/resolve`, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({
                    keep_file_ids: [currentId]
                })
            });

            if (!response.ok) throw new Error('Failed to resolve similar group');

            const result = await response.json();
            console.log('Similar group resolved:', result);

            // Advance to next group (or exit and switch mode if none remain)
            this.advanceToNextGroup();

        } catch (error) {
            console.error('Error keeping similar file:', error);
            window.showToast(`Failed to resolve similar group: ${error.message}`, 'error');
        } finally {
            if (btn) {
                btn.disabled = false;
                btn.textContent = 'Keep This, Discard Others';
            }
        }
    }

    async keepAllSimilar() {
        if (!this.currentFile) return;

        const groupId = this.currentFile.similar_group_id;
        if (!groupId) {
            console.warn('No similar_group_id found on file');
            return;
        }

        const btn = this.elements.actionsFooter.querySelector('#vp-keep-all-similar');
        const { confirmed } = await showModal({
            title: 'Keep All Similar',
            body: 'Keep all files in this similar group?',
            confirmText: 'Keep All',
            anchor: btn
        });
        if (!confirmed) return;
        if (btn) {
            btn.disabled = true;
            btn.textContent = 'Keeping All...';
        }

        try {
            const response = await fetch(`/api/similar-groups/${groupId}/keep-all`, {
                method: 'POST'
            });

            if (!response.ok) throw new Error('Failed to keep all similar files');

            const result = await response.json();
            console.log('All similar files kept:', result);

            // Advance to next group (or exit and switch mode if none remain)
            this.advanceToNextGroup();

        } catch (error) {
            console.error('Error keeping all similar files:', error);
            window.showToast(`Failed to keep all: ${error.message}`, 'error');
        } finally {
            if (btn) {
                btn.disabled = false;
                btn.textContent = 'Keep All';
            }
        }
    }

    async markNotSimilar() {
        if (!this.currentFile) return;
        const fileId = this.currentFile.id;

        const filename = this.currentFile.original_filename;
        const btn = this.elements.actionsFooter.querySelector('#vp-not-similar');
        const { confirmed } = await showModal({
            title: 'Not Similar',
            body: `Remove "${window.escapeHtml(filename)}" from the similar group?`,
            confirmText: 'Remove',
            anchor: btn
        });
        if (!confirmed) return;
        if (btn) {
            btn.disabled = true;
            btn.textContent = 'Removing...';
        }

        try {
            const response = await fetch('/api/files/bulk/not-similar', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ file_ids: [fileId] })
            });

            if (!response.ok) throw new Error('Failed to remove from similar group');

            // Update navigation - remove this file from the set
            const viewportController = window.selectionHandler?.viewportController;
            if (viewportController) {
                const newNavFiles = viewportController.navigationFiles.filter(
                    id => id !== fileId
                );

                if (newNavFiles.length <= 1) {
                    // 0 or 1 file left — group is resolved
                    if (newNavFiles.length === 1) {
                        // Last file can't be "similar" alone — clear its group
                        await fetch('/api/files/bulk/not-similar', {
                            method: 'POST',
                            headers: { 'Content-Type': 'application/json' },
                            body: JSON.stringify({ file_ids: newNavFiles })
                        });
                    }
                    // Advance to next similar group (or auto-switch mode)
                    this.advanceToNextGroup();
                } else {
                    // 2+ files remain — continue within the group
                    viewportController.updateNavigationSet(newNavFiles);
                    const newFile = viewportController.getCurrentFile();
                    if (newFile) this.loadFile(newFile);
                }
            }

        } catch (error) {
            console.error('Error removing from similar group:', error);
            window.showToast(`Failed to remove from similar group: ${error.message}`, 'error');
        } finally {
            if (btn) {
                btn.disabled = false;
                btn.textContent = 'Not Similar';
            }
        }
    }

    /**
     * Navigate to next file in viewport
     */
    navigateToNext() {
        const viewportController = window.selectionHandler?.viewportController;
        if (viewportController?.hasNext()) {
            viewportController.next();
        }
    }

    /**
     * Exit viewport and refresh the grid
     */
    exitViewportAndRefresh() {
        const viewportController = window.selectionHandler?.viewportController;
        if (viewportController) {
            viewportController.exit();
        }
        window.resultsHandler?.loadFiles();
        window.resultsHandler?.loadSummary();
    }

    /**
     * After resolving a group, advance to the next group in the current mode.
     * If no more groups remain, exit viewport and auto-switch mode.
     */
    async advanceToNextGroup() {
        try {
            await this._advanceToNextGroup();
        } catch (error) {
            console.error('Error advancing to next group:', error);
        } finally {
            // Must never stay set: results.js skips its viewportExit refresh while it is
            this._advancingGroup = false;
        }
    }

    async _advanceToNextGroup() {
        const viewportController = window.selectionHandler?.viewportController;
        const currentMode = window.filterHandler?.getCurrentMode();

        // Flag: tell results.js viewportExit handler to skip its own logic
        this._advancingGroup = true;

        // Fetch updated counts directly — avoid resultsHandler.loadSummary() which
        // auto-switches mode when count=0, triggering a grid rebuild while viewport is active
        const jobId = window.resultsHandler?.jobId;
        try {
            const summaryResp = await fetch(`/api/jobs/${jobId}/summary`);
            if (summaryResp.ok) {
                const summary = await summaryResp.json();
                window.filterHandler?.updateCounts(summary);
            }
        } catch (e) { /* counts stay stale, exit path handles it */ }

        // Check if there are remaining groups in the current mode
        const counts = window.filterHandler?.counts;
        const hasMoreInCurrentMode =
            (currentMode === 'duplicates' && counts?.duplicates > 0) ||
            (currentMode === 'similar' && counts?.similar > 0);

        if (hasMoreInCurrentMode && viewportController?.isActive) {
            // Fetch updated file list without rebuilding the grid
            const filterParams = window.filterHandler?.getQueryParams() || new URLSearchParams();
            let data = null;
            try {
                data = await window.fetchAllJobFiles(jobId, filterParams);
            } catch (error) {
                console.error('Error loading next group:', error);
            }
            if (data) {
                const files = data.files || [];

                // Inject file data into TileManager so ensureTile() can create tiles
                const tileManager = viewportController.tileManager;
                files.forEach(file => tileManager.allFileData.set(file.id, file));

                // Also update resultsHandler for consistency
                if (window.resultsHandler) {
                    window.resultsHandler.allFiles = files;
                    window.resultsHandler.totalFiles = data.total || 0;
                }

                // Find next group
                let nextGroupFiles;
                if (currentMode === 'duplicates') {
                    const first = files.find(f => f.exact_group_id);
                    if (first) {
                        nextGroupFiles = files.filter(f => f.exact_group_id === first.exact_group_id);
                    }
                } else if (currentMode === 'similar') {
                    const first = files.find(f => f.similar_group_id);
                    if (first) {
                        nextGroupFiles = files.filter(f => f.similar_group_id === first.similar_group_id);
                    }
                }

                if (nextGroupFiles?.length > 0) {
                    // Swap navigation set in-place — triggers FLIP animation
                    viewportController.updateNavigationSet(nextGroupFiles.map(f => f.id));

                    // Update details panel with new current file
                    const newFile = viewportController.getCurrentFile();
                    if (newFile) this.loadFile(newFile);

                    this._advancingGroup = false;
                    return;
                }
            }
        }

        // No more groups — exit viewport and auto-switch mode
        if (!viewportController?.isActive && !viewportController?.isTransitioning) {
            // Already exited
        } else {
            await new Promise(resolve => {
                const onExit = () => {
                    window.removeEventListener('viewportExit', onExit);
                    resolve();
                };
                window.addEventListener('viewportExit', onExit);
                if (viewportController) viewportController.exit();
            });
        }

        this._advancingGroup = false;

        // Reload files and auto-switch mode
        // autoSelectMode fires filterChange → loadFiles when the mode changes.
        // Also call loadFiles explicitly in case the mode didn't change.
        if (window.filterHandler) {
            window.filterHandler.autoSelectMode();
        }
        await window.resultsHandler?.loadFiles();
    }

    // ==========================================
    // Utilities
    // ==========================================

    formatFileSize(bytes) {
        if (!bytes) return '-';
        const units = ['B', 'KB', 'MB', 'GB'];
        let size = bytes;
        let unitIndex = 0;
        while (size >= 1024 && unitIndex < units.length - 1) {
            size /= 1024;
            unitIndex++;
        }
        return `${size.toFixed(1)} ${units[unitIndex]}`;
    }

    formatDimensions(file) {
        if (file.width && file.height) {
            return `${file.width} × ${file.height}`;
        }
        return '-';
    }

    formatTimestamp(ts) {
        if (!ts) return '-';
        try {
            const date = new Date(ts);
            return date.toLocaleString();
        } catch {
            return ts;
        }
    }

    escapeHtml(str) {
        return window.escapeHtml(str);
    }
}

// The panel follows the workflow mode; FilterHandler is the one that changes it.
appStore.bindReadOnly(ViewportDetailsPanel.prototype, 'currentMode', 'mode');

// Initialize when DOM is ready
if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', () => {
        window.viewportDetailsPanel = new ViewportDetailsPanel();
    });
} else {
    window.viewportDetailsPanel = new ViewportDetailsPanel();
}
