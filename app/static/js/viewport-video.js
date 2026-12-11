/**
 * ViewportController - Video playback module
 *
 * Swaps the <img> for a <video> element when a video file becomes the
 * current viewport tile. Restores the <img> when navigating away or exiting.
 *
 * Wired via viewport custom events (viewportEnter, viewportNavigate, viewportExit).
 * Load after viewport-core.js.
 */
(function() {
    /**
     * Check if a file is a video
     */
    function isVideoFile(file) {
        return file?.mime_type?.startsWith('video/');
    }

    /**
     * Get the video source URL for a file
     */
    function getVideoSrc(file) {
        // Served by ID with range support, so seeking works
        if (file.id) return `/api/files/${file.id}/content`;
        return null;
    }

    /**
     * Swap <img> for <video> on the current tile
     */
    function activateVideo(tile, file) {
        if (!tile?.element) return;

        const mediaContent = tile.element.querySelector('.media-content');
        if (!mediaContent || tile._videoActive) return;

        const img = mediaContent.querySelector('.tile-image');
        if (!img) return;

        const src = getVideoSrc(file);
        if (!src) return;

        const video = document.createElement('video');
        video.className = 'tile-video';
        video.src = src;
        video.controls = true;
        video.autoplay = true;
        video.loop = false;
        video.playsInline = true;
        video.poster = img.src; // Use current image as poster
        video.preload = 'auto';

        // Stop clicks on video from bubbling to grid/viewport click handlers
        video.addEventListener('click', (e) => e.stopPropagation());

        // Hide img, insert video into .media-content
        img.style.display = 'none';
        mediaContent.appendChild(video);

        // Hide play overlay while video is active
        const overlay = mediaContent.querySelector('.video-play-overlay');
        if (overlay) overlay.style.display = 'none';

        tile._videoActive = true;
        tile._videoElement = video;
    }

    /**
     * Restore <img> and remove <video> from a tile
     */
    function deactivateVideo(tile) {
        if (!tile?.element || !tile._videoActive) return;

        const video = tile._videoElement;
        if (video) {
            video.pause();
            video.removeAttribute('src');
            video.load(); // Release media resources
            video.remove();
        }

        const mediaContent = tile.element.querySelector('.media-content');
        const img = mediaContent?.querySelector('.tile-image');
        if (img) img.style.display = '';

        // Restore play overlay
        const overlay = mediaContent?.querySelector('.video-play-overlay');
        if (overlay) overlay.style.display = '';

        tile._videoActive = false;
        tile._videoElement = null;
    }

    // --- Event wiring ---

    // Track the last video tile so we can deactivate on navigation
    let activeVideoTile = null;

    function handleCurrentFile(detail) {
        const { file, fileId } = detail;

        // Deactivate previous video if any
        if (activeVideoTile) {
            deactivateVideo(activeVideoTile);
            activeVideoTile = null;
        }

        if (!isVideoFile(file)) return;

        // Small delay to let FLIP animation finish positioning the tile
        requestAnimationFrame(() => {
            const vc = window.selectionHandler?.viewportController;
            if (!vc?.isActive) return;

            const tile = vc.tileManager.getTile(fileId);
            if (tile) {
                activateVideo(tile, file);
                activeVideoTile = tile;
            }
        });
    }

    window.addEventListener('viewportEnter', (e) => {
        handleCurrentFile(e.detail);
    });

    window.addEventListener('viewportNavigate', (e) => {
        handleCurrentFile(e.detail);
    });

    window.addEventListener('viewportExit', () => {
        if (activeVideoTile) {
            deactivateVideo(activeVideoTile);
            activeVideoTile = null;
        }
    });
})();
