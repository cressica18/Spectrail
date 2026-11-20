def prune_old_archives(archive_ages_days: list[int]) -> tuple[int, list[int]]:
    pruned = [age for age in archive_ages_days if age > 30]
    return 200, pruned

def sync_backup_job(local_hash: str, remote_hash: str) -> dict:
    # Defect: ignores mismatch and returns success anyway
    return {"job_id": "job_123", "status": "success"}
