def pytest_configure(config):
    # Tests that pin counts measured on the live data files (companies, proposals, limits).
    # A new raise changes those counts, so the daily snapshot runs them as a warning, not as a gate.
    config.addinivalue_line("markers", "live_counts: pins a count measured on the live data files")
