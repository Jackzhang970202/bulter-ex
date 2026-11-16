# Deployment notes

## Docker Compose

`docker compose up -d` uses the existing `Dockerfile` and `/data` volume. The
container healthcheck calls `/readyz`.

## Kubernetes (single replica)

```
kubectl apply -k deploy/k8s
kubectl -n knowlens create secret generic knowlens-env --from-env-file=.env
```

- The deployment uses `Recreate` and a `ReadWriteOnce` volume because the
  local SQLite store has a single writer. Do not scale the replica count.
- Readiness (`/readyz`) checks the database and a writable data directory;
  liveness (`/healthz`) is process-only.
- OIDC/SCIM settings are optional; keep the metrics token secret.

## HA limitation

This build is a single-node deployment. True HA (multiple writers, failover,
Postgres/Redis) is not implemented; a shared SQLite volume with replicas
would corrupt data. Treat the K8s manifest as a controlled single-replica
deployment, not an HA topology.
