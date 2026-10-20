import time


def test_dispatch_latency():
    # Decoy test: shares lexical tokens with dispatch, but measures elapsed time rather than audit trails
    start = time.perf_counter()
    time.sleep(0.001)
    duration = time.perf_counter() - start
    assert duration < 1.0
