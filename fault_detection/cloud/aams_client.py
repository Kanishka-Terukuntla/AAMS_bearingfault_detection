"""
fault_detection/cloud/aams_client.py

HTTP wrapper around the AAMS API.
Auth (login, token refresh, 401 retry) is handled by AAMSAuth.
"""

import time

import requests

from fault_detection.app_logging.logger import get_logger
from fault_detection.cloud.auth import AAMSAuth

logger = get_logger(__name__)


class AAMSClient:
    """
    Usage
    -----
    auth   = AAMSAuth(base_url, email, password)
    client = AAMSClient(base_url, auth)

    catalogue = client.fetch_all_bearings()
    details   = client.fetch_bearing_locations(customer_id, machine_id)
    """

    def __init__(
        self,
        base_url: str,
        auth: AAMSAuth,
        timeout: int = 30,
        retry: int = 3,
        retry_delay: float = 2.0,
        verify_ssl: bool = True,
    ):
        self.base_url    = base_url.rstrip("/")
        self.auth        = auth
        self.timeout     = timeout
        self.retry       = retry
        self.retry_delay = retry_delay
        self.verify_ssl  = verify_ssl

        self.session = requests.Session()
        self.session.headers.update({"Accept": "application/json"})

    # ------------------------------------------------------------------
    # Internal GET with auto-auth and retry
    # ------------------------------------------------------------------

    def _get(self, path: str, params: dict | None = None) -> dict:
        url = f"{self.base_url}/{path.lstrip('/')}"

        for attempt in range(1, self.retry + 1):
            self.session.headers.update(self.auth.auth_headers())

            try:
                resp = self.session.get(
                    url, params=params,
                    timeout=self.timeout,
                    verify=self.verify_ssl,
                )

                if resp.status_code == 401 and attempt == 1:
                    logger.warning("Got 401 — refreshing token and retrying …")
                    self.auth.force_refresh()
                    continue

                resp.raise_for_status()
                return resp.json()

            except requests.exceptions.HTTPError as e:
                logger.error("HTTP %s for %s — %s", resp.status_code, url, e)
                raise
            except requests.exceptions.RequestException as e:
                logger.warning(
                    "Attempt %d/%d failed for %s: %s",
                    attempt, self.retry, url, e,
                )
                if attempt == self.retry:
                    raise
                time.sleep(self.retry_delay * attempt)

    # ------------------------------------------------------------------
    # Endpoint 1: GET /ml/bearings  (paginated catalogue)
    # ------------------------------------------------------------------

    def fetch_bearings_page(self, page: int = 1, page_size: int = 200) -> dict:
        return self._get("/ml/bearings", params={"page": page, "pageSize": page_size})

    def fetch_all_bearings(self, page_size: int = 200) -> list[dict]:
        first       = self.fetch_bearings_page(page=1, page_size=page_size)
        total_pages = first.get("totalPages", 1)
        all_data    = list(first.get("data", []))

        logger.info(
            "Catalogue: %d bearings across %d pages",
            first.get("total", 0), total_pages,
        )

        for page in range(2, total_pages + 1):
            logger.info("  fetching page %d / %d …", page, total_pages)
            resp = self.fetch_bearings_page(page=page, page_size=page_size)
            all_data.extend(resp.get("data", []))

        logger.info("Catalogue complete: %d records", len(all_data))
        return all_data

    # ------------------------------------------------------------------
    # Endpoint 2: GET /customers/{cid}/bearing-locations
    # ------------------------------------------------------------------

    def fetch_bearing_locations(
        self, customer_id: str, machine_id: str
    ) -> list[dict]:
        path = f"/customers/{customer_id}/bearing-locations"
        resp = self._get(path, params={"machineId": machine_id})

        if isinstance(resp, list):
            return resp
        return resp.get("data", resp.get("bearingLocations", []))
    def fetch_bearing_master(self, bearing_id: str) -> dict:
        return self._get(f"/bearings/{bearing_id}")