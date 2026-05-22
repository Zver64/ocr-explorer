#!/bin/sh
set -e

mkdir -p /app/data /home/appuser/.cache
chown -R appuser:appuser /app/data /home/appuser/.cache

exec gosu appuser "$@"
