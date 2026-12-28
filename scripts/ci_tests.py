"""Run whole unittest classes on two fresh interpreters; verify every assigned ID started."""
from collections import Counter
import os
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parent.parent
MAX_JOBS = 2


def iter_tests(suite):
    for item in suite:
        if isinstance(item, unittest.TestSuite):
            yield from iter_tests(item)
        else:
            yield item


def class_key(test):
    cls = type(test)
    return f"{cls.__module__}.{cls.__qualname__}"


def load(names, root):
    """Load like `python3 -m unittest NAMES`; return (tests in load order, loader errors)."""
    if root not in sys.path:
        sys.path.insert(0, root)
    loader = unittest.TestLoader()
    tests = list(iter_tests(loader.loadTestsFromNames(names)))
    return tests, list(loader.errors)


def partition(pairs, jobs):
    """pairs: [(class key, test id)]. Return a list of shards, each a list of class keys. Deterministic."""
    counts = Counter(key for key, _ in pairs)
    n = max(1, min(MAX_JOBS, jobs, len(counts)))
    shards = [[] for _ in range(n)]
    sizes = [0] * n
    for key, count in sorted(counts.items(), key=lambda kv: (-kv[1], kv[0])):
        i = min(range(n), key=lambda j: (sizes[j], j))
        shards[i].append(key)
        sizes[i] += count
    return shards


class Result(unittest.TextTestResult):
    """Text result that also counts the ID of every test it starts."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.started = Counter()

    def startTest(self, test):
        self.started[test.id()] += 1
        super().startTest(test)


def worker(names, keys):
    """Load the modules fresh, run only the given classes; return (passed, Counter of started IDs)."""
    os.chdir(ROOT)
    tests, errors = load(names, str(ROOT))
    keep = set(keys)
    suite = unittest.TestSuite(t for t in tests if class_key(t) in keep)
    result = unittest.TextTestRunner(resultclass=Result).run(suite)
    return result.wasSuccessful() and not errors, result.started


def main():
    from concurrent.futures import ProcessPoolExecutor
    import multiprocessing

    names = sys.argv[1:]
    if not names:
        sys.exit("usage: python3 -I scripts/ci_tests.py MODULE...")
    os.chdir(ROOT)
    tests, errors = load(names, str(ROOT))
    if errors or not tests:
        print("\n".join(errors) or "no tests found")
        return 1
    pairs = [(class_key(t), t.id()) for t in tests]
    shards = partition(pairs, MAX_JOBS)
    if Counter(key for shard in shards for key in shard) != Counter(set(key for key, _ in pairs)):
        return 1
    ctx = multiprocessing.get_context("spawn")  # fresh interpreters, so workers really reload the modules
    with ProcessPoolExecutor(max_workers=len(shards), mp_context=ctx) as pool:
        results = list(pool.map(worker, [names] * len(shards), shards))
    ok = True
    for i, (keys, (passed, started)) in enumerate(zip(shards, results)):
        assigned = set(keys)
        expected = Counter(tid for key, tid in pairs if key in assigned)
        if not passed or started != expected:
            print(f"[w{i}] FAILED (passed={passed}, started {sum(started.values())} of {sum(expected.values())})")
            ok = False
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
