# Test module with an unavailable external dependency
import nonexistent_cloud_sdk_module_404_not_found  # noqa: F401


def test_cloud_sync_import():
    assert True
