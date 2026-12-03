"""Azure Functions entry point for collecting Sofia GTFS Realtime feeds."""

from __future__ import annotations

import logging
import os
from datetime import datetime, timezone

import azure.functions as func
import requests
from azure.core.exceptions import ResourceExistsError
from azure.storage.blob import BlobServiceClient, ContentSettings


VEHICLE_POSITIONS_URL = "https://gtfs.sofiatraffic.bg/api/v1/vehicle-positions"
TRIP_UPDATES_URL = "https://gtfs.sofiatraffic.bg/api/v1/trip-updates"
DEFAULT_COLLECTION_SCHEDULE = "0 */5 * * * *"
REQUEST_TIMEOUT = (5, 30)

app = func.FunctionApp()


def _create_container_if_needed(container_client) -> None:
    try:
        container_client.create_container()
    except ResourceExistsError:
        pass


def _upload_feed_snapshot(session, container_client, feed_name: str, url: str) -> None:
    response = session.get(url, timeout=REQUEST_TIMEOUT)
    response.raise_for_status()

    if not response.content:
        raise ValueError(f"The {feed_name} endpoint returned an empty response")

    collected_at = datetime.now(timezone.utc)
    timestamp = collected_at.strftime("%Y%m%dT%H%M%S.%fZ")
    blob_name = (
        f"{feed_name}/year={collected_at:%Y}/month={collected_at:%m}/"
        f"day={collected_at:%d}/{timestamp}.pb"
    )

    container_client.upload_blob(
        name=blob_name,
        data=response.content,
        overwrite=False,
        metadata={"feed_name": feed_name, "collected_at_utc": collected_at.isoformat()},
        content_settings=ContentSettings(content_type="application/x-protobuf"),
    )
    logging.info("Archived %s snapshot to blob %s", feed_name, blob_name)


@app.timer_trigger(
    schedule=os.getenv("COLLECTION_SCHEDULE", DEFAULT_COLLECTION_SCHEDULE),
    arg_name="timer",
    run_on_startup=False,
    use_monitor=True,
)
def collect_sofia_gtfs(timer: func.TimerRequest) -> None:
    """Archive vehicle-position and trip-update feed snapshots to Blob Storage."""
    del timer  # The timer payload is not needed; schedule monitoring is handled by the host.

    connection_string = os.getenv("AZURE_STORAGE_CONNECTION_STRING") or os.getenv(
        "AzureWebJobsStorage"
    )
    if not connection_string:
        raise RuntimeError(
            "Set AZURE_STORAGE_CONNECTION_STRING or AzureWebJobsStorage to a storage "
            "account connection string."
        )

    container_name = os.getenv("GTFS_CONTAINER") or os.getenv("BLOB_CONTAINER_NAME", "sofia-gtfs-raw")
    blob_service = BlobServiceClient.from_connection_string(connection_string)
    try:
        container_client = blob_service.get_container_client(container_name)
        _create_container_if_needed(container_client)

        feeds = (
            ("vehicle-positions", VEHICLE_POSITIONS_URL),
            ("trip-updates", TRIP_UPDATES_URL),
        )
        failures: list[str] = []

        with requests.Session() as session:
            session.headers.update({"User-Agent": "sofia-gtfs-collector/1.0"})
            for feed_name, url in feeds:
                try:
                    _upload_feed_snapshot(session, container_client, feed_name, url)
                except Exception:
                    logging.exception("Failed to collect the %s feed", feed_name)
                    failures.append(feed_name)

        if failures:
            failed_feeds = ", ".join(failures)
            raise RuntimeError(
                f"Failed to collect {len(failures)} GTFS feed(s): {failed_feeds}"
            )
    finally:
        blob_service.close()
