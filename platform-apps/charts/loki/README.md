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

Do not apply the new defaults directly to a running Simple Scalable Deployment
(SSD). Migrate while still on Loki 3.x, before upgrading to Loki 4.0.
With the same S3 store, buckets, TSDB schema and tenant configuration, there is
no need to copy existing log data between object stores.

### Standard migration (maintenance window)

1. **Disable auto-sync on the bootstrap application (`sx-bootstrap-app`)
   first, then on `sx-loki`.** Verify neither application can automatically
   reconcile the old workloads during the migration. Save the current values,
   back up S3 and the existing PVCs, and prepare the final customer overlay
   (including any HA settings and new component resource overrides).

2. **Prepare every existing SSD write pod for graceful shutdown.** The pinned
   chart 22.6.1 defaults to `loki.loki.ingester.wal.flush_on_shutdown: true`;
   verify the effective configuration. To explicitly flush and unregister on
   shutdown without a configuration rollout, use the
   [Loki prepare-shutdown API](https://grafana.com/docs/loki/latest/reference/loki-http-api/#prepare-ingester-shutdown)
   on each write pod individually. For example, port-forward `loki-write-0`:

   ```bash
   kubectl -n loki port-forward pod/loki-write-0 3100:3100
   # In a second terminal:
   curl -fsS -X POST http://localhost:3100/ingester/prepare_shutdown
   curl -fsS http://localhost:3100/ingester/prepare_shutdown
   ```

   The GET must return `set`. Repeat for every actual write pod (three in the
   former Prime HA topology). Do not proceed if preparation fails.

3. **Start the maintenance window and stop SSD.** Pause incoming writes or
   ensure that log producers can reliably buffer writes during the outage.
   Before scaling down, check the existing StatefulSets' PVC retention
   policies; the old backend defaults to deleting PVCs on scale-down/deletion.
   Preserve both old write and backend PVCs for rollback, e.g.:

   ```bash
   for sts in loki-write loki-backend; do
     kubectl -n loki patch statefulset "$sts" --type merge \
       -p '{"spec":{"persistentVolumeClaimRetentionPolicy":{"whenScaled":"Retain","whenDeleted":"Retain"}}}'
   done
   ```

   Verify the policies and backups. Gracefully scale down the write StatefulSet,
   allow all ingesters to flush to S3, and verify successful shutdown without
   flush errors or forced termination. Stop the migration if flushing cannot be
   confirmed. Only then scale down read and backend.
   Confirm workload names on the actual cluster before executing each command:

   ```bash
   kubectl -n loki scale statefulset loki-write --replicas=0
   # Wait for and verify successful write-pod shutdown before continuing.
   kubectl -n loki scale deployment loki-read --replicas=0
   kubectl -n loki scale statefulset loki-backend --replicas=0
   ```

   Preserve the old compactor's local retention markers and filesystem delete
   request store; assess and transfer any outstanding state to the new compactor
   as needed before allowing the new compactor to process retention. New ingester/compactor PVCs
   are created automatically; the old WAL PVCs need not be reattached after a
   successful flush.

4. **Make the final distributed kubriX revision available to the customer
   cluster.** The upstream PR may already have been merged; the important
   boundary is the customer rollout. Keep S3, schema, credentials, tenant
   authentication and gateway configuration unchanged. Ensure the final
   deployment mode is `Distributed` and SSD replicas are zero. If a manual
   bootstrap sync is needed to update the application revision, ensure it does
   not re-enable Loki auto-sync prematurely.

5. **Manually sync `sx-loki` with pruning after reviewing the diff.** Verify
   all new components and PVCs, gateway readiness, historical logs (including
   logs immediately before shutdown), a test log push/query, retention and rules.
   Resume log producers and re-enable normal Loki and bootstrap auto-sync only
   after validation. Keep the old PVCs until the rollback window has ended.
   If rolling back, account for the persisted prepare-shutdown markers (clear
   via the DELETE API on recovered write pods) before resuming normal operation.

### Alternative: migration without planned downtime

For customers requiring continuous ingestion and queries, follow the
[upstream staged SSD-to-distributed migration guide](https://grafana.com/docs/loki/latest/setup/migrate/ssd-to-distributed/).
Use the temporary `SimpleScalable<->Distributed` deployment mode, keep the old
SSD replicas while starting the new components, validate both paths, then remove
SSD. Plan capacity for both topologies, enable graceful flush and preserve old
PVCs before shutdown; the same storage and compactor-state precautions apply.

Both procedures require staging validation before production use.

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
- Test the standard maintenance-window migration separately from a fresh
  installation; validate historical and fresh logs, flush and rollback. For the
  optional staged migration, also validate continuous ingestion during cutover.
- Measure pod CPU/memory, ingestion and query behavior before and after the
  migration; size HA workloads and verify failure behavior independently.

Related: [Loki deployment-mode discussion](https://github.com/grafana/loki/issues/27308),
[kubriX observability discussion](https://github.com/suxess-it/kubriX/issues/1714).
