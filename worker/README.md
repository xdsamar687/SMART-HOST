# SMART-WORKER

Initial control-service scaffold for SMART HOST.

## Railway setup

- Connect this same repository to a separate Railway service named `SMART-WORKER`.
- Set the service Root Directory to `/worker`.
- Railway will build using `worker/Dockerfile`.
- Add a strong random `WORKER_SHARED_SECRET` environment variable.
- Do not expose internal control endpoints publicly unless protected by the shared secret.

## Current status

This scaffold provides a health endpoint and an authenticated status endpoint only.
It does **not** clone repositories, execute customer code, or run Python/Node.js bots yet.

A production bot runner must execute each user's code in a separate isolated sandbox/container with CPU, memory, process, disk, time, and network limits. Do not mount the host Docker socket into this public-facing service or execute untrusted bot code in this process.
