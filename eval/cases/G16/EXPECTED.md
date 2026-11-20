# EXPECTED.md — Golden Outcomes for Cloud Backup (G16)

| Requirement | Expected Status | Reason Code | Justification |
|---|---|---|---|
| **REQ-001** | `Verified` | - | Covered by `test_create_tar_archive`. Creates tar archive with 200. Test passes. |
| **REQ-002** | `Verified` | - | Covered by `test_compute_archive_checksum`. Computes 64-char sha256. Test passes. |
| **REQ-003** | `Verified` | - | Covered by `test_prune_old_archives`. Prunes archives older than 30 days with 200. Test passes. |
| **REQ-004** | `Verified` | - | Covered by `test_s3_metadata_verification`. Returns bucket metadata with 200. Test passes. |
| **REQ-005** | `Failed` | - | Covered by `test_corrupted_checksum_aborts_sync`. Defect: sync_backup_job marks status success despite checksum mismatch. |
| **REQ-006** | `Unverified` | `UNV_NO_COVERING_TEST` | `replicate_cross_region` exists in `storage.py`, but no test asserts on replication audit logs. |
| **REQ-007** | `Unverified` | `UNV_NOT_TESTABLE` | Ambiguous clause ('operate seamlessly', 'recover robustly'). |
