#!/bin/sh
cd "$(dirname "$0")/editor" && exec python3 server.py "$@"
