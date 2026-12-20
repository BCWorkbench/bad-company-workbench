# Bad Company Workbench - double-click to start (uses Python 2.7 or 3).
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from fbwb.app import main

main()
