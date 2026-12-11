/**
 * SelectionHandler - Actions module
 *
 * Bulk API actions: discard, review, tags, duplicate/similar management.
 * Extends SelectionHandler.prototype.
 *
 * Load order: selection-core.js → selection-events.js → selection-actions.js
 */

(function() {
    const proto = SelectionHandler.prototype;

    // ==========================================
    // Discard Actions
    // ==========================================

    proto.confirmDiscard = async function() {
        const count = this.selectedIds.size;
        if (count === 0) return;

        const message = count === 1
            ? 'Discard this file from output?'
            : `Discard ${count} files from output?`;

        const { confirmed } = await showModal({
            title: 'Discard Files',
            body: message,
            confirmText: 'Discard',
            dangerous: true
        });
        if (confirmed) {
            this.discardSelected();
        }
    };

    proto.discardSelected = async function() {
        const fileIds = Array.from(this.selectedIds);
        if (fileIds.length === 0) return;

        try {
            const response = await fetch('/api/files/bulk/discard', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ file_ids: fileIds })
            });

            if (!response.ok) {
                const error = await response.json();
                throw new Error(error.error || 'Failed to discard files');
            }

            const result = await response.json();

            // Reload the list: removing tiles from the DOM alone leaves holes,
            // and the discarded files come back from cached data on scroll
            if (window.resultsHandler) {
                window.resultsHandler.loadSummary();
                window.resultsHandler.loadFiles();
            }

            this.showToast(`Discarded ${result.files_discarded} files`);
            this.clearSelection();

        } catch (error) {
            console.error('Error discarding files:', error);
            window.showToast(`Failed to discard: ${error.message}`, 'error');
        }
    };

    // ==========================================
    // Undiscard / Restore
    // ==========================================

    proto.undiscardSelected = async function() {
        const fileIds = Array.from(this.selectedIds);
        if (fileIds.length === 0) return;

        const message = fileIds.length === 1
            ? 'Restore this file?'
            : `Restore ${fileIds.length} files?`;

        const { confirmed } = await showModal({
            title: 'Restore Files',
            body: message,
            confirmText: 'Restore'
        });
        if (!confirmed) return;

        try {
            const response = await fetch('/api/files/bulk/undiscard', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ file_ids: fileIds })
            });

            if (!response.ok) {
                const error = await response.json();
                throw new Error(error.error || 'Failed to restore files');
            }

            const result = await response.json();

            this.showToast(`Restored ${result.files_undiscarded} files`);

            // Refresh grid and counts
            window.resultsHandler?.loadFiles();
            window.resultsHandler?.loadSummary();
            this.clearSelection();

        } catch (error) {
            console.error('Error restoring files:', error);
            window.showToast(`Failed to restore: ${error.message}`, 'error');
        }
    };

    proto.restoreAllDiscarded = async function() {
        const jobId = window.resultsHandler?.jobId;
        if (!jobId) return;

        try {
            const params = new URLSearchParams({
                mode: 'discarded',
                confidence: 'high,medium,low,none'
            });

            const data = await window.fetchAllJobFiles(jobId, params);
            const fileIds = (data.files || []).map(f => f.id);

            if (fileIds.length === 0) {
                this.showToast('No discarded files to restore');
                return;
            }

            const { confirmed } = await showModal({
                title: 'Restore All',
                body: `Restore all ${fileIds.length} discarded files?`,
                confirmText: 'Restore All'
            });
            if (!confirmed) return;

            const restoreResp = await fetch('/api/files/bulk/undiscard', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ file_ids: fileIds })
            });

            if (!restoreResp.ok) {
                const error = await restoreResp.json();
                throw new Error(error.error || 'Failed to restore files');
            }

            const result = await restoreResp.json();
            this.showToast(`Restored ${result.files_undiscarded} files`);

            window.resultsHandler?.loadFiles();
            window.resultsHandler?.loadSummary();
            this.clearSelection();

        } catch (error) {
            console.error('Restore all failed:', error);
            window.showToast(`Failed to restore: ${error.message}`, 'error');
        }
    };

    // ==========================================
    // Duplicate Management
    // ==========================================

    proto.markNotDuplicate = async function() {
        const fileIds = Array.from(this.selectedIds);
        if (fileIds.length === 0) return;

        const many = fileIds.length !== 1;
        const { confirmed } = await showModal({
            title: 'Not Duplicates',
            body: `Remove ${fileIds.length} file${many ? 's' : ''} from ${many ? 'their' : 'its'} duplicate group? The file${many ? 's are' : ' is'} kept.`,
            confirmText: 'Remove from group',
            dangerous: false
        });
        if (!confirmed) return;

        try {
            const response = await fetch('/api/files/bulk/not-duplicate', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ file_ids: fileIds })
            });

            if (response.ok) {
                window.resultsHandler?.loadFiles();
                this.clearSelection();
            }
        } catch (error) {
            console.error('Failed to mark as not duplicate:', error);
            window.showToast('Failed to update duplicate status', 'error');
        }
    };

    // ==========================================
    // Similar Management
    // ==========================================

    proto.markNotSimilar = async function() {
        const fileIds = Array.from(this.selectedIds);
        if (fileIds.length === 0) return;

        const many = fileIds.length !== 1;
        const { confirmed } = await showModal({
            title: 'Not Similar',
            body: `Remove ${fileIds.length} file${many ? 's' : ''} from ${many ? 'their' : 'its'} similar group? The file${many ? 's are' : ' is'} kept.`,
            confirmText: 'Remove from group',
            dangerous: false
        });
        if (!confirmed) return;

        try {
            const response = await fetch('/api/files/bulk/not-similar', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ file_ids: fileIds })
            });

            if (response.ok) {
                window.resultsHandler?.loadFiles();
                window.resultsHandler?.loadSummary();
                this.clearSelection();
            }
        } catch (error) {
            console.error('Failed to mark as not similar:', error);
            window.showToast('Failed to update similar status', 'error');
        }
    };

    // ==========================================
    // Keep Selected (mode-aware, multi-group)
    // ==========================================

    proto.selectBestFromGroup = async function() {
        const fileIds = Array.from(this.selectedIds);
        if (fileIds.length === 0) return;

        const visibleFiles = window.resultsHandler?.allFiles || [];
        const selectedFiles = visibleFiles.filter(f => this.selectedIds.has(f.id));
        const currentMode = window.filterHandler?.getCurrentMode();

        // Choose group key based on mode
        const groupKey = currentMode === 'similar' ? 'similar_group_id' : 'exact_group_id';

        const groupIds = new Set(
            selectedFiles.filter(f => f[groupKey]).map(f => f[groupKey])
        );

        // Find all files in those groups that are NOT selected
        const toDiscard = visibleFiles.filter(f =>
            f[groupKey] &&
            groupIds.has(f[groupKey]) &&
            !this.selectedIds.has(f.id)
        ).map(f => f.id);

        if (toDiscard.length === 0) {
            window.showToast('No other files in group to discard');
            return;
        }

        // Multi-group confirmation with detailed counts
        const groupCount = groupIds.size;
        let confirmMsg;
        if (groupCount > 1) {
            confirmMsg = `Keep ${fileIds.length} files, discard ${toDiscard.length} others across ${groupCount} groups?`;
        } else {
            confirmMsg = `Keep ${fileIds.length} selected file(s) and discard ${toDiscard.length} other(s) from group?`;
        }

        const { confirmed } = await showModal({
            title: 'Keep Selected',
            body: confirmMsg,
            confirmText: 'Keep Selected',
            dangerous: true
        });
        if (!confirmed) return;

        try {
            const response = await fetch('/api/files/bulk/discard', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ file_ids: toDiscard })
            });

            if (response.ok) {
                window.resultsHandler?.loadFiles();
                window.resultsHandler?.loadSummary();
                this.clearSelection();
            }
        } catch (error) {
            console.error('Failed to select best:', error);
            window.showToast('Failed to discard group files', 'error');
        }
    };

    // ==========================================
    // Bulk Review
    // ==========================================

    proto.bulkReview = async function(action, scope, options = {}) {
        const jobId = window.resultsHandler?.jobId;
        if (!jobId) return;

        let requestBody = { action, scope };
        let confirmMsg = '';
        let count = 0;

        if (scope === 'selection') {
            const fileIds = Array.from(this.selectedIds);
            if (fileIds.length === 0) return;
            requestBody.file_ids = fileIds;
            count = fileIds.length;
            confirmMsg = `${this.getActionLabel(action)} ${count} selected file${count !== 1 ? 's' : ''}?`;

        } else if (scope === 'confidence') {
            const level = options.confidence_level;
            if (!level) return;
            requestBody.confidence_level = level;
            requestBody.mode = window.filterHandler?.currentMode;
            count = options.count || '?';
            confirmMsg = `${this.getActionLabel(action)} all ${count} ${level.toUpperCase()} confidence files?`;

        } else if (scope === 'filtered') {
            const filterParams = window.filterHandler?.getQueryParams();
            if (filterParams) {
                requestBody.filter_params = Object.fromEntries(filterParams.entries());
            }
            count = options.count || window.resultsHandler?.totalFiles || '?';
            confirmMsg = `${this.getActionLabel(action)} ${count} filtered files?`;
        }

        const { confirmed } = await showModal({
            title: 'Bulk Review',
            body: confirmMsg,
            confirmText: 'Confirm'
        });
        if (!confirmed) return;

        try {
            const response = await fetch(`/api/jobs/${jobId}/bulk-review`, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify(requestBody)
            });

            if (!response.ok) {
                const error = await response.json();
                throw new Error(error.error || 'Bulk review failed');
            }

            const result = await response.json();

            window.showToast(`${result.affected_count} files updated`);

            window.resultsHandler?.loadFiles();
            window.resultsHandler?.loadSummary();

            if (scope === 'selection') {
                this.clearSelection();
            }

        } catch (error) {
            console.error('Bulk review failed:', error);
            window.showToast(`Failed to update files: ${error.message}`, 'error');
        }
    };

    proto.getActionLabel = function(action) {
        switch (action) {
            case 'accept_review': return 'Accept & review';
            case 'mark_reviewed': return 'Mark as reviewed';
            case 'clear_review': return 'Clear review from';
            default: return action;
        }
    };
})();

// ==========================================
// Initialize when DOM is ready
// ==========================================

if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', () => {
        window.selectionHandler = new SelectionHandler();
    });
} else {
    window.selectionHandler = new SelectionHandler();
}
