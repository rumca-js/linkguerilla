#!/bin/bash
set -e

echo "Starting LinkGuerilla (app + worker)"
exec poetry run python main.py "$@"
