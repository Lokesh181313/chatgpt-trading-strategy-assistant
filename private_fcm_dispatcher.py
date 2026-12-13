"""Direct-to-device Firebase Cloud Messaging dispatcher."""
from __future__ import annotations

import json
import os

from scan_alerts import has_verified_alert_quality


class PrivateFCMDispatcher:
    def __init__(self, alert_store, device_registry, http_post=None,
                 credentials_factory=None, service_account_json=None,
                 project_id=None):
        self.alert_store = alert_store
        self.device_registry = device_registry
        self.http_post = http_post
        self.credentials_factory = credentials_factory
        self.service_account_json = service_account_json or os.getenv("FCM_SERVICE_ACCOUNT_JSON")
        self.project_id = project_id or os.getenv("FCM_PROJECT_ID")

    def _credentials(self):
        if not self.service_account_json or not self.project_id:
            raise RuntimeError("Private FCM is not configured")
        info = json.loads(self.service_account_json)
        if not isinstance(info, dict) or info.get("project_id") != self.project_id:
            raise RuntimeError("Firebase service-account project does not match FCM project")
        if self.credentials_factory:
            creds = self.credentials_factory(info)
            creds.refresh()
            return creds
        from google.oauth2 import service_account
        from google.auth.transport.requests import Request
        creds = service_account.Credentials.from_service_account_info(
            info, scopes=["https://www.googleapis.com/auth/firebase.messaging"]
        )
        creds.refresh(Request())
        return creds

    def send(self, token: str, alert: dict):
        creds = self._credentials()
        if self.http_post is None:
            import requests
            post = requests.post
        else:
            post = self.http_post
        payload = {
            "message": {
                "token": token,
                "notification": {
                    "title": f"Market alert: {alert['symbol']}",
                    "body": f"{alert['signal']} | {alert['severity']} | historical technical score {alert['score']:.0f}/100. Review required.",
                },
                "data": {
                    "alert_fingerprint": alert["fingerprint"],
                    "symbol": alert["symbol"],
                    "signal": alert["signal"],
                    "severity": alert["severity"],
                    "score": str(alert["score"]),
                    "data_freshness": "HISTORICAL",
                    "status": "REVIEW_REQUIRED",
                },
            }
        }
        response = post(
            f"https://fcm.googleapis.com/v1/projects/{self.project_id}/messages:send",
            headers={
                "Authorization": f"Bearer {creds.token}",
                "Content-Type": "application/json",
            },
            json=payload,
            timeout=10,
        )
        response.raise_for_status()

    def dispatch(self, outbox_row: dict, notification_store) -> dict:
        alert = self.alert_store.get_alert_by_fingerprint(outbox_row["alert_fingerprint"])
        if alert is None:
            raise ValueError("Referenced scan alert no longer exists")
        if not has_verified_alert_quality(alert):
            raise ValueError("Alert data quality is not verified; notification was blocked")
        devices = self.device_registry.get_tokens_for_user(outbox_row["user_id"])
        if not devices:
            return {"status": "NOT_CONFIGURED", "sent_devices": 0}
        sent = failed = 0
        for device in devices:
            device_id = device["device_id"]
            previous = notification_store.device_delivery(outbox_row["id"], device_id)
            if previous and previous["status"] == "SENT":
                continue
            try:
                self.send(device["token"], alert)
            except Exception as exc:
                notification_store.mark_device(
                    outbox_row["id"], device_id, "RETRY_WAIT", type(exc).__name__
                )
                failed += 1
            else:
                notification_store.mark_device(outbox_row["id"], device_id, "SENT")
                sent += 1
        return {
            "status": "RETRY_WAIT" if failed else "SENT",
            "sent_devices": sent,
            "failed_devices": failed,
        }
