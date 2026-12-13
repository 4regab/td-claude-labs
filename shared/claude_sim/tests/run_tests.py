"""Run the claude_sim tests. Works in CPython and in Pyodide."""
import os
import sys
import unittest

here = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, here)
suite = unittest.defaultTestLoader.loadTestsFromName("test_claude_sim")
result = unittest.TextTestRunner(verbosity=2, stream=sys.stdout).run(suite)
print("RESULT: %d run, %d failures, %d errors" % (result.testsRun, len(result.failures), len(result.errors)))
if not result.wasSuccessful():
    raise SystemExit(1)
