"""
Perceptual duplicate detection using Hamming distance on perceptual hashes.

Compares all files with perceptual hashes via O(n²) pairwise comparison.
For household-scale collections (<10K files) this completes in seconds
since each comparison is just integer XOR + bit_count.
"""
from datetime import timezone
from typing import List
import os
import uuid
import logging

logger = logging.getLogger(__name__)

# Sentinel value for incomparable hashes (None/empty/invalid inputs)
INCOMPARABLE_DISTANCE = 999

# Detection thresholds (configurable via env vars)
EXACT_THRESHOLD = int(os.environ.get('EXACT_THRESHOLD', 5))       # Hamming distance 0-N = exact duplicate
SIMILAR_THRESHOLD = int(os.environ.get('SIMILAR_THRESHOLD', 16))  # Hamming distance N+1-M = similar
BURST_THRESHOLD = 2         # Seconds gap for burst detection
PANORAMA_THRESHOLD = 30     # Seconds gap for panorama detection


def hamming_distance(hash1: str, hash2: str) -> int:
    """
    Calculate Hamming distance between two perceptual hash hex strings.

    Uses hardware-accelerated int.bit_count() (Python 3.10+) for fast
    computation of bit differences between hashes.

    Args:
        hash1: First perceptual hash (hex string)
        hash2: Second perceptual hash (hex string)

    Returns:
        Number of differing bits (0-64 for 64-bit hashes)
        Returns 999 for None/empty inputs (indicates incomparable)

    Example:
        >>> hamming_distance('0000000000000000', '0000000000000001')
        1
        >>> hamming_distance('ffffffffffffffff', '0000000000000000')
        64
    """
    # Handle None/empty inputs
    if not hash1 or not hash2:
        return INCOMPARABLE_DISTANCE

    try:
        # Convert hex strings to integers and XOR
        int1 = int(hash1, 16)
        int2 = int(hash2, 16)
        xor_result = int1 ^ int2

        # Count differing bits (hardware-accelerated in Python 3.10+)
        return xor_result.bit_count()
    except (ValueError, AttributeError) as e:
        logger.warning(f"Invalid hash format: {hash1}, {hash2}: {e}")
        return INCOMPARABLE_DISTANCE


def detect_sequence_type(file_a, file_b) -> str:
    """
    Determine relationship type based on timestamp gap.

    Args:
        file_a: First file object with detected_timestamp
        file_b: Second file object with detected_timestamp

    Returns:
        'burst' if gap < 2 seconds (rapid fire shots)
        'panorama' if gap < 30 seconds (panorama or slow sequence)
        'similar' otherwise (general similarity or missing timestamps)
    """
    if not (file_a.detected_timestamp and file_b.detected_timestamp):
        return 'similar'

    # Normalize to naive UTC to avoid mixed tz-aware/naive subtraction errors
    ts_a = file_a.detected_timestamp
    ts_b = file_b.detected_timestamp
    if ts_a.tzinfo is not None:
        ts_a = ts_a.astimezone(timezone.utc).replace(tzinfo=None)
    if ts_b.tzinfo is not None:
        ts_b = ts_b.astimezone(timezone.utc).replace(tzinfo=None)

    gap = abs((ts_a - ts_b).total_seconds())

    if gap < BURST_THRESHOLD:
        return 'burst'
    elif gap < PANORAMA_THRESHOLD:
        return 'panorama'
    else:
        return 'similar'


# Thresholds for average pairwise distance → confidence
EXACT_CONF_HIGH = 1         # avg ≤ 1 → high (byte-identical or near-identical)
EXACT_CONF_MEDIUM = 3       # avg ≤ 3 → medium, else low
SIMILAR_CONF_HIGH = 8       # avg ≤ 8 → high
SIMILAR_CONF_MEDIUM = 13    # avg ≤ 13 → medium, else low


def _compute_similar_group_confidence(members: list) -> str:
    """
    Compute a single confidence level for a similar group.

    Uses plain average of pairwise Hamming distances. Since similar
    pairs have distances 6-20, this naturally spreads across all
    three confidence levels without any weighting.

    Args:
        members: List of file objects in the group

    Returns:
        'high', 'medium', or 'low'
    """
    if len(members) < 2:
        return 'low'

    distances = []
    for i, a in enumerate(members):
        for b in members[i + 1:]:
            if not (a.file_hash_perceptual and b.file_hash_perceptual):
                continue
            distances.append(perceptual_distance(a.file_hash_perceptual, b.file_hash_perceptual))

    if not distances:
        return 'low'

    avg = sum(distances) / len(distances)

    if avg <= SIMILAR_CONF_HIGH:
        return 'high'
    elif avg <= SIMILAR_CONF_MEDIUM:
        return 'medium'
    else:
        return 'low'


def _finalize_similar_groups(files: list):
    """
    Post-process files to compute group-level confidence and type.

    Called after all pairwise merges. Computes a single confidence and
    dominant sequence type shared by all members of each similar group.

    Args:
        files: List of file objects (some may have similar_group_id set)
    """
    from collections import defaultdict

    groups = defaultdict(list)
    for f in files:
        if f.similar_group_id:
            groups[f.similar_group_id].append(f)

    for group_id, members in groups.items():
        # Compute group confidence from all pairwise distances
        confidence = _compute_similar_group_confidence(members)

        # Determine dominant sequence type from pairwise time gaps
        type_counts = defaultdict(int)
        for i, a in enumerate(members):
            for b in members[i + 1:]:
                type_counts[detect_sequence_type(a, b)] += 1
        group_type = max(type_counts, key=type_counts.get) if type_counts else 'similar'

        # Apply to all members
        for f in members:
            f.similar_group_confidence = confidence
            f.similar_group_type = group_type


def _finalize_exact_groups(files: list):
    """
    Post-process files to compute group-level confidence for exact groups.

    Called after all pairwise merges. Groups with no computable perceptual
    distances (e.g. SHA256-only matches without perceptual hashes) default
    to 'high' since byte-identical files are always high confidence.

    Args:
        files: List of file objects (some may have exact_group_id set)
    """
    from collections import defaultdict

    groups = defaultdict(list)
    for f in files:
        if f.exact_group_id:
            groups[f.exact_group_id].append(f)

    for group_id, members in groups.items():
        distances = []
        for i, a in enumerate(members):
            for b in members[i + 1:]:
                if a.file_hash_perceptual and b.file_hash_perceptual:
                    distances.append(perceptual_distance(a.file_hash_perceptual, b.file_hash_perceptual))

        if not distances:
            # No perceptual hashes (SHA256-only groups) → always high
            confidence = 'high'
        else:
            avg = sum(distances) / len(distances)
            if avg <= EXACT_CONF_HIGH:
                confidence = 'high'
            elif avg <= EXACT_CONF_MEDIUM:
                confidence = 'medium'
            else:
                confidence = 'low'

        for f in members:
            f.exact_group_confidence = confidence


def _generate_group_id() -> str:
    """
    Generate a unique group ID for duplicate/similar groups.

    Returns:
        16-character hex string (short but unique enough for household scale)
    """
    return uuid.uuid4().hex[:16]


# One image phash is 16 hex characters; a video hash is several concatenated
FRAME_HASH_LENGTH = 16


def is_multi_frame_hash(hash_value: str) -> bool:
    """True for video hashes (several frame hashes concatenated)."""
    return bool(hash_value) and len(hash_value) > FRAME_HASH_LENGTH


def perceptual_distance(hash1: str, hash2: str) -> int:
    """
    Distance between two perceptual hashes on the single-frame (0-64) scale.

    Image hashes compare directly. Video hashes compare frame by frame and
    report the worst frame, so every sampled frame has to match. Hashes of
    different shapes (image vs video, or differing frame counts) are
    incomparable.
    """
    if not hash1 or not hash2 or len(hash1) != len(hash2):
        return INCOMPARABLE_DISTANCE
    if len(hash1) <= FRAME_HASH_LENGTH:
        return hamming_distance(hash1, hash2)
    if len(hash1) % FRAME_HASH_LENGTH:
        return INCOMPARABLE_DISTANCE
    return max(
        hamming_distance(hash1[i:i + FRAME_HASH_LENGTH], hash2[i:i + FRAME_HASH_LENGTH])
        for i in range(0, len(hash1), FRAME_HASH_LENGTH)
    )


class _DisjointSet:
    """Union-find over list indexes."""

    def __init__(self, size: int):
        self.parent = list(range(size))

    def find(self, i: int) -> int:
        while self.parent[i] != i:
            self.parent[i] = self.parent[self.parent[i]]
            i = self.parent[i]
        return i

    def union(self, a: int, b: int):
        ra, rb = self.find(a), self.find(b)
        if ra != rb:
            self.parent[rb] = ra


def _assign_groups(files: List, pairs: list, attr: str):
    """
    Turn matched pairs into groups, as a proper union.

    Files that already share a group ID (e.g. SHA256 groups set before this
    runs) start out joined. Matching then merges whole groups: if A~B and
    C~D are grouped and B~C matches, all four end up under one ID. Merging
    pair by pair would move only one file and split the others off.

    Args:
        files: All files of the job
        pairs: List of (file_a, file_b) matches
        attr: 'exact_group_id' or 'similar_group_id'
    """
    index = {id(f): n for n, f in enumerate(files)}
    sets = _DisjointSet(len(files))

    # Seed with existing groups
    first_with_id = {}
    for n, f in enumerate(files):
        existing = getattr(f, attr, None)
        if existing:
            if existing in first_with_id:
                sets.union(first_with_id[existing], n)
            else:
                first_with_id[existing] = n

    for file_a, file_b in pairs:
        sets.union(index[id(file_a)], index[id(file_b)])

    components = {}
    for n in range(len(files)):
        components.setdefault(sets.find(n), []).append(n)

    for members in components.values():
        if len(members) < 2:
            continue
        # Keep an existing ID where there is one (SHA256 groups use the hash)
        group_id = next(
            (getattr(files[n], attr) for n in members if getattr(files[n], attr, None)),
            None
        ) or _generate_group_id()
        for n in members:
            setattr(files[n], attr, group_id)


def _compare_all_pairs(files: List):
    """
    Pairwise comparison of all files with perceptual hashes.

    O(n²) but each comparison is just integer XOR + bit_count,
    so this handles thousands of files in seconds.

    Images at distance 0-EXACT_THRESHOLD join exact duplicate groups; up to
    SIMILAR_THRESHOLD they join similar groups. Videos only ever join similar
    groups on a perceptual match: a few sampled frames cannot establish that
    two clips are the same, so "exact" is left to SHA256 for them.

    Args:
        files: List of file objects with file_hash_perceptual

    Side effects:
        Updates exact_group_id/similar_group_id on file objects as matches found
    """
    files = list(files)
    hashable = [f for f in files if f.file_hash_perceptual]

    exact_pairs = []
    similar_pairs = []

    for i, file_a in enumerate(hashable):
        for file_b in hashable[i+1:]:
            distance = perceptual_distance(file_a.file_hash_perceptual, file_b.file_hash_perceptual)

            if distance > SIMILAR_THRESHOLD:
                continue
            if distance <= EXACT_THRESHOLD and not is_multi_frame_hash(file_a.file_hash_perceptual):
                exact_pairs.append((file_a, file_b))
            else:
                similar_pairs.append((file_a, file_b))

    _assign_groups(files, exact_pairs, 'exact_group_id')
    _assign_groups(files, similar_pairs, 'similar_group_id')

    # Compute group-level confidence for exact and similar groups
    _finalize_exact_groups(files)
    _finalize_similar_groups(files)


def detect_perceptual_duplicates(files):
    """
    Main entry point for perceptual duplicate detection.

    Compares all files with perceptual hashes via O(n²) pairwise
    comparison. No timestamp gating — images are grouped purely
    by visual similarity. Timestamps are only used to label
    relationship type (burst/panorama/similar) after grouping.

    Args:
        files: List of File objects from a job

    Side effects:
        Sets exact_group_id, similar_group_id, and related fields on file objects
        Does NOT commit to database - caller must commit
    """
    hashable = [f for f in files if f.file_hash_perceptual]
    logger.info(f"Starting perceptual duplicate detection: {len(hashable)} of {len(files)} files have hashes")

    if len(hashable) < 2:
        logger.info("Fewer than 2 files with perceptual hashes, nothing to compare")
        return

    _compare_all_pairs(files)

    # Count unique groups for summary logging
    exact_groups = {f.exact_group_id for f in files if f.exact_group_id}
    similar_groups = {f.similar_group_id for f in files if f.similar_group_id}

    logger.info(
        f"Perceptual detection complete: {len(exact_groups)} exact groups, "
        f"{len(similar_groups)} similar groups from {len(hashable)} hashable files"
    )
