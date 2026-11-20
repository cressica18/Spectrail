import pytest
from archive import create_tar_archive, compute_checksum
from storage import get_s3_metadata
from sync import prune_old_archives, sync_backup_job

def test_create_tar_archive():
    status, res = create_tar_archive(["file1.txt", "file2.txt"])
    assert status == 200
    assert res["file_count"] == 2

def test_compute_archive_checksum():
    digest = compute_checksum(b"backup-data-payload")
    assert len(digest) == 64

def test_prune_old_archives():
    status, pruned = prune_old_archives([10, 25, 45, 90])
    assert status == 200
    assert pruned == [45, 90]

def test_s3_metadata_verification():
    status, meta = get_s3_metadata("my-backup-bucket", "daily.tar")
    assert status == 200
    assert meta["bucket"] == "my-backup-bucket"

def test_corrupted_checksum_aborts_sync():
    res = sync_backup_job("hash_aaa", "hash_bbb_different")
    # Expected failed status on corrupted checksum
    assert res["status"] == "failed"
