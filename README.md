# Sofia GTFS Collector

An Azure Functions timer-triggered collector for Sofia's public GTFS Realtime vehicle-position and trip-update feeds. Each successful response is archived as a raw Protocol Buffers (`.pb`) snapshot in Azure Blob Storage, ready for later processing in Azure Databricks.

## What it collects

The function polls these public endpoints every five minutes by default:

- Vehicle positions: <https://gtfs.sofiatraffic.bg/api/v1/vehicle-positions>
- Trip updates: <https://gtfs.sofiatraffic.bg/api/v1/trip-updates>

The response body is stored without decoding it. Blobs are written under paths such as `vehicle-positions/year=2026/month=12/day=03/20261203T171500.123456Z.pb`; each blob also has `feed_name` and `collected_at_utc` metadata. The collection time is the time the response was received, not an arrival-time observation.

The example configuration writes to `gtfs-raw`. A storage account with hierarchical namespace enabled can also be used as the backing account for an Azure Data Lake Storage Gen2 lake.

## Configure

Use Python 3.12 and Azure Functions Core Tools v4. The Function App uses the Python v2 programming model and runs on the Functions v4 host.

Configure these application settings:

| Setting | Purpose |
| --- | --- |
| `AzureWebJobsStorage` | Storage connection used by the Functions host for timer monitoring. |
| `AZURE_STORAGE_CONNECTION_STRING` | Destination storage connection string. It can be the same account as `AzureWebJobsStorage`. If omitted, the function uses `AzureWebJobsStorage`. |
| `GTFS_CONTAINER` | Destination container, e.g. `gtfs-raw`. If unset, the collector uses the legacy `BLOB_CONTAINER_NAME` setting or, if neither is set, `sofia-gtfs-raw`. |
| `COLLECTION_SCHEDULE` | Optional six-field NCRONTAB schedule; defaults to `0 */5 * * * *` (every five minutes). |

Keep real storage credentials in local settings or Azure Function App settings; do not commit them.

## Run locally

Create the Conda environment and install the pinned dependencies:

```powershell
conda create --name sofia-gtfs python=3.12 pip -y
conda activate sofia-gtfs
python -m pip install -r requirements.txt
```

Copy `local.settings.example.json` to `local.settings.json`. The example uses Azurite (`UseDevelopmentStorage=true`), so start Azurite before launching the Functions host. Alternatively, replace both storage settings with a development storage account connection string. Then run:

```powershell
func start
```

The timer does not run immediately on startup; with the default schedule, wait for the next five-minute boundary. To collect more frequently during local development, set `COLLECTION_SCHEDULE` in `local.settings.json` to a faster schedule and restart the host.

## Deploy

Create a Python 3.12 Azure Function App on the Functions v4 runtime, configure `AzureWebJobsStorage` and (if different) `AZURE_STORAGE_CONNECTION_STRING`, then publish from this directory:

```powershell
func azure functionapp publish <function-app-name>
```

The app setting for the destination storage account should grant blob write access. For the initial setup, a storage connection string is supported; keep it in Azure configuration rather than in source control.
