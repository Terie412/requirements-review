"""Analysis of declarative, finite requirement contracts. No runtime adapter is imported."""

import sys

if __name__ == "reqreview" and sys.argv[0].endswith("review.py"):
    sys.dont_write_bytecode = True
