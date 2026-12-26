def pytest_configure(config):
    # Tests that depend on the live data files (counts of companies, proposals, limits; a team entry for every company;
    # a stored proposal for every movement). A new raise changes them, so the daily snapshot runs them as a warning, not as a gate.
    config.addinivalue_line("markers", "live_counts: depends on the live data files; a warning in the daily snapshot, never a gate")
