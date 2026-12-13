#!/usr/bin/env bash
# Sentinya Edge : application de bureau hors ligne (macOS, Linux). Python 3.11+ requis.
cd "$(dirname "$0")" && exec python3 sentinya_edge.py app "$@"
