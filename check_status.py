#!/usr/bin/env python3
"""
Quick status checker for Leadpoet miner
"""

import sys
from pathlib import Path

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent))

from neurons.miner_monitor import print_status

if __name__ == "__main__":
    print_status()

