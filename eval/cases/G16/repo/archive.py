import hashlib

def create_tar_archive(source_files: list[str]) -> tuple[int, dict]:
    return 200, {"archive_path": "/tmp/backup.tar", "file_count": len(source_files)}

def compute_checksum(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()
