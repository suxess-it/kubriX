# Loki: Distributed Classic deployment

kubriX deploys Loki in distributed (microservices) mode with classic gRPC ingestion.
The kubriX production baseline uses three ingesters (replication factor 3), two
queriers and two query schedulers; other core components remain single-replica.
This is not a fully HA configuration. The Kind overlay reduces those three
component counts and the replication factor to 1, preserving the small test topology.
Zone-aware ingesters stay disabled; the chart's default required ingester pod
anti-affinity needs three eligible nodes for the production baseline. Customer
sizing and full HA remain separate decisions.
No Kafka deployment, ingestion architecture change, schema change or object storage
migration is part of this change.

The gateway, datasource, TSDB v13 schema, S3 configuration and credentials remain
unchanged. The distributed ingester uses persistent storage for its WAL (10 GiB
per ingester by the pinned chart default); the singleton compactor uses persistent storage for
its working directory and existing filesystem delete-request store (10 GiB by
default). The default therefore requests 40 GiB across these PVCs, versus 20 GiB
in Kind. Check the storage class and available capacity before deploying.

## Existing installations: migration required before rollout

Do not apply the new defaults directly to an existing Simple Scalable Deployment
(SSD). Perform the migration while running a Loki 3.x chart that supports the
transitional mode, before upgrading to Loki 4.0. Follow the
[upstream migration guide](https://grafana.com/docs/loki/latest/setup/migrate/ssd-to-distributed/).

1. Inspect the effective Helm values and take a backup of the existing storage
   and configuration. Verify that there is capacity to run both topologies
   concurrently, and preserve the object store, bucket names, schema and tenant
   configuration. Pause unattended upgrades/pruning for the migration and plan a
   rollback before starting.
2. Use a temporary, highest-precedence values overlay with
   `loki.deploymentMode: "SimpleScalable<->Distributed"`, retain the existing
   read/write/backend replica counts and enable the required distributed
   components. Disable zone-aware ingesters for this migration unless separately
   planned. Set `loki.loki.ingester.wal.flush_on_shutdown: true` and use the
   upstream staged cutover procedure; do not delete the old PVCs.
3. Check ring membership, healthy distributed workloads, gateway routing, log
   ingestion and queries spanning both old and newly written data. Follow the
   upstream order for scaling down SSD workloads, allowing ingesters to flush
   before removal. Validate retention and rule evaluation as well.
4. Only after the staged cutover, use `loki.deploymentMode: Distributed` and
   ensure that effective `read`, `write` and `backend` replicas are zero.
   Remove the temporary migration overlay once the final values have been
   verified. Resume normal GitOps reconciliation after validating the result.
   Keep the former PVCs until the migration and rollback window are complete.
   Before scaling down or deleting the old StatefulSets, inspect their effective
   PVC retention policy and set both `whenScaled` and `whenDeleted` to `Retain`
   where needed; the former backend defaults to deleting its PVCs. Verify this
   is applied before proceeding.

These are operational precautions, not a claim that the migration has already
been tested on every kubriX installation.

## Overlay changes

Component-specific overrides must be reviewed because the old workload keys no
longer configure the new pods:

| SSD key | Distributed keys |
| --- | --- |
| `write` | `distributor`, `ingester` |
| `read` | `queryFrontend`, `querier` |
| `backend` | `queryScheduler`, `indexGateway`, `compactor`, `ruler` |

Rework resource requests/limits, replica counts, PDBs, topology spread, storage,
affinity and any per-component arguments instead of copying the previous
resource budget to every new component. Verify environment expansion, object
storage credentials and custom CA mounts on each new workload; common settings
can be expressed through `loki.defaults` in the wrapper values. Keep gateway
and storage overlays unless they independently need correction. If using a
non-SeaweedFS object store, verify that the wrapper's SeaweedFS provisioning is
disabled and that existing credentials, TLS and bucket names are preserved.

## Validation

- Render the Loki chart with default, Kind, HA and representative external S3
  overlays; check that no SSD workloads remain in the final configuration.
- Run the observability cluster test and confirm the gateway and canary are
  healthy. Verify a real log push/query via the gateway (including tenant
  authentication where enabled) and Grafana datasource access.
- Check WAL/PVC provisioning, retention and ruler, and validate workload restarts.
- Test the staged upgrade from SSD separately from a fresh installation; validate
  historical and fresh logs, including continuous ingestion during cutover.
- Measure pod CPU/memory, ingestion and query behavior before and after the
  migration; size HA workloads and verify failure behavior independently.

Related: [Loki deployment-mode discussion](https://github.com/grafana/loki/issues/27308),
[kubriX observability discussion](https://github.com/suxess-it/kubriX/issues/1714).
