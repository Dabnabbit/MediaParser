"""Tests for HEIC support, video hashing and perceptual group merging."""
import shutil
from types import SimpleNamespace

import pytest

from app.lib.perceptual import (
    INCOMPARABLE_DISTANCE,
    _compare_all_pairs,
    perceptual_distance,
)


def make_file(name, phash, exact=None, similar=None):
    return SimpleNamespace(
        original_filename=name, detected_timestamp=None, file_hash_perceptual=phash,
        exact_group_id=exact, exact_group_confidence=None,
        similar_group_id=similar, similar_group_confidence=None, similar_group_type=None,
    )


def flip_bits(hex_hash, count):
    """Return hex_hash with its lowest `count` bits flipped."""
    return format(int(hex_hash, 16) ^ ((1 << count) - 1), f'0{len(hex_hash)}x')


BASE = 'a5a5a5a5a5a5a5a5'


class TestPerceptualDistance:
    def test_images_use_plain_hamming(self):
        assert perceptual_distance(BASE, flip_bits(BASE, 3)) == 3

    def test_video_uses_worst_frame(self):
        a = BASE * 3
        b = BASE + flip_bits(BASE, 2) + flip_bits(BASE, 20)
        assert perceptual_distance(a, b) == 20

    def test_image_and_video_are_incomparable(self):
        assert perceptual_distance(BASE, BASE * 3) == INCOMPARABLE_DISTANCE


class TestGroupMerging:
    def test_chain_of_matches_forms_one_group(self):
        # a~b and c~d pair up first; b~c must then merge both pairs, not move one file
        a = make_file('a', BASE)
        b = make_file('b', flip_bits(BASE, 4))
        c = make_file('c', flip_bits(BASE, 8))
        d = make_file('d', flip_bits(BASE, 12))
        files = [a, c, b, d]

        _compare_all_pairs(files)

        ids = {f.exact_group_id for f in files}
        assert len(ids) == 1 and None not in ids

    def test_two_sha_groups_joined_by_perceptual_match_share_one_id(self):
        a1 = make_file('a1', BASE, exact='sha-a')
        a2 = make_file('a2', None, exact='sha-a')        # no perceptual hash
        b1 = make_file('b1', flip_bits(BASE, 2), exact='sha-b')
        b2 = make_file('b2', None, exact='sha-b')
        files = [a1, a2, b1, b2]

        _compare_all_pairs(files)

        assert {f.exact_group_id for f in files} == {'sha-a'}

    def test_unrelated_files_stay_ungrouped(self):
        a = make_file('a', BASE)
        b = make_file('b', flip_bits(BASE, 40))
        _compare_all_pairs([a, b])
        assert a.exact_group_id is None and b.exact_group_id is None
        assert a.similar_group_id is None and b.similar_group_id is None

    def test_matching_videos_are_similar_never_exact(self):
        a = make_file('a.mp4', BASE * 3)
        b = make_file('b.mp4', BASE * 3)
        _compare_all_pairs([a, b])
        assert a.exact_group_id is None and b.exact_group_id is None
        assert a.similar_group_id and a.similar_group_id == b.similar_group_id

    def test_videos_sharing_only_an_opening_frame_are_not_grouped(self):
        other = flip_bits(BASE, 40)
        a = make_file('a.mp4', BASE + BASE + BASE)
        b = make_file('b.mp4', BASE + other + other)
        _compare_all_pairs([a, b])
        assert a.similar_group_id is None and b.similar_group_id is None


class TestHeic:
    def test_heic_thumbnail_preview_and_hash(self, tmp_path):
        pillow_heif = pytest.importorskip('pillow_heif')
        from PIL import Image
        from app.lib.hashing import calculate_perceptual_hash
        from app.lib.thumbnail import generate_thumbnail

        src = tmp_path / 'IMG_0001.HEIC'
        img = Image.new('RGB', (640, 480))
        for x in range(640):
            for y in range(0, 480, 8):
                img.putpixel((x, y), (x % 256, y % 256, 128))
        img.save(src, format='HEIF')

        thumb = generate_thumbnail(src, tmp_path / 'thumbs', file_id=7)
        assert thumb is not None and thumb.is_file()
        preview = tmp_path / 'thumbs' / '7_preview.jpg'
        assert preview.is_file()
        with Image.open(preview) as p:
            assert p.format == 'JPEG' and p.size == (640, 480)

        phash = calculate_perceptual_hash(src)
        assert phash is not None and len(phash) == 16


@pytest.mark.skipif(shutil.which('ffmpeg') is None or shutil.which('ffprobe') is None,
                    reason='ffmpeg/ffprobe not installed')
class TestVideoHash:
    def make_video(self, path, source):
        import subprocess
        subprocess.run(
            ['ffmpeg', '-y', '-loglevel', 'error', '-f', 'lavfi', '-i', source,
             '-t', '3', '-pix_fmt', 'yuv420p', str(path)],
            check=True, timeout=60,
        )

    def test_video_hash_covers_three_frames(self, tmp_path):
        from app.lib.hashing import calculate_perceptual_hash

        clip = tmp_path / 'clip.mp4'
        self.make_video(clip, 'testsrc=size=320x240:rate=10')

        phash = calculate_perceptual_hash(clip)
        assert phash is not None and len(phash) == 48

    def test_different_videos_are_far_apart(self, tmp_path):
        from app.lib.hashing import calculate_perceptual_hash
        from app.lib.perceptual import SIMILAR_THRESHOLD

        a, b = tmp_path / 'a.mp4', tmp_path / 'b.mp4'
        self.make_video(a, 'testsrc=size=320x240:rate=10')
        self.make_video(b, 'mandelbrot=size=320x240:rate=10')

        distance = perceptual_distance(calculate_perceptual_hash(a), calculate_perceptual_hash(b))
        assert distance > SIMILAR_THRESHOLD

    def test_unreadable_video_has_no_hash(self, tmp_path):
        from app.lib.hashing import calculate_perceptual_hash

        broken = tmp_path / 'broken.mp4'
        broken.write_bytes(b'not a video')
        assert calculate_perceptual_hash(broken) is None
