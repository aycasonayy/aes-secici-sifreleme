"""Mevcut metadata ve CLI testlerini içeriklerini değiştirmeden keşfe ekler."""


def load_tests(loader, tests, pattern):
    tests.addTests(loader.loadTestsFromNames([
        "experiments.week3_metadata_test",
        "experiments.test_cli_integrity",
    ]))
    return tests
