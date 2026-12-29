"""Optional speed-up: run SUMO inside Python (libsumo) instead of talking to it over a socket.

Import this before any other project module. If libsumo is missing or does not load, nothing
changes and the normal connection is used. The simulated results are the same either way
(tests/test_teamwork.py checks this when libsumo is there).
"""
import functools
import sys

import sumolib

sumolib.net.readNet = functools.lru_cache(None)(sumolib.net.readNet)  # read the map once

try:
    import libsumo
    import traci.constants
except ImportError:
    FAST = False
else:
    FAST = True
    _start = libsumo.start
    libsumo.start = lambda command, **_: _start(command)
    libsumo.constants = traci.constants
    sys.modules["traci"] = libsumo
