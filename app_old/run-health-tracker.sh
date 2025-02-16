#!/bin/bash

# Change to the script directory
cd "$(dirname "$0")"

# Run the container and capture its output
/usr/bin/docker compose up --abort-on-container-exit --exit-code-from apple-health-tracker 2>&1

# Clean up any stopped containers
/usr/bin/docker compose down --remove-orphans 2>&1 