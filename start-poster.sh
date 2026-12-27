#!/bin/sh
cd "$(dirname "$0")/poster" && exec python3 server.py "$@"
