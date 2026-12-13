"""Optional Firebase Cloud Messaging HTTP v1 topic dispatcher.

Topic delivery broadcasts to every subscriber and is not private. It remains
inert unless credentials, project, topic and explicit broadcast acknowledgement
are configured. Messages contain historical review alerts, never trade orders.
"""
from __future__ import annotations

from scan_alerts import has_verified_alert_quality

import json
import os
import re


class FCMConfigurationError(RuntimeError):
    pass


class FCMTopicDispatcher:
    def __init__(self, alert_store, service_account_json: str | None = None,
                 project_id: str | None = None, topic: str | None = None,
                 broadcast_ack: bool | None = None, credentials_factory=None, http_post=None):
        self.alert_store = alert_store
        self.service_account_json = service_account_json or os.getenv("FCM_SERVICE_ACCOUNT_JSON")
        self.project_id = project_id or os.getenv("FCM_PROJECT_ID")
        self.topic = topic or os.getenv("FCM_TOPIC")
        self.broadcast_ack = (
            os.getenv("FCM_TOPIC_BROADCAST_ACK", "").lower() == "true"
            if broadcast_ack is None else bool(broadcast_ack)
        )
        self.credentials_factory = credentials_factory
        self.http_post = http_post

    @staticmethod
    def configured(service_account_json=None, project_id=None, topic=None,
                   broadcast_ack=None) -> bool:
        service = service_account_json or os.getenv("FCM_SERVICE_ACCOUNT_JSON")
        project = project_id or os.getenv("FCM_PROJECT_ID")
        destination = topic or os.getenv("FCM_TOPIC")
        acknowledged = (
            os.getenv("FCM_TOPIC_BROADCAST_ACK", "").lower() == "true"
            if broadcast_ack is None else bool(broadcast_ack)
        )
        return bool(
            acknowledged and service and project and destination
            and re.fullmatch(r"[A-Za-z0-9_-]{1,900}", destination)
        )

    def __call__(self, payload: dict) -> None:
        if not self.configured(
            self.service_account_json, self.project_id, self.topic, self.broadcast_ack
        ):
            raise FCMConfigurationError(
                "FCM topic delivery is disabled or broadcast acknowledgement is missing"
            )
        try:
            service_info = json.loads(self.service_account_json)
        except (TypeError, json.JSONDecodeError) as exc:
            raise FCMConfigurationError("FCM service account configuration is invalid") from exc
        if not isinstance(service_info, dict) or not service_info.get("client_email") or not service_info.get("private_key"):
            raise FCMConfigurationError("FCM service account JSON is incomplete")

        alert = self.alert_store.get_alert_by_fingerprint(payload["alert_fingerprint"])
        if alert is None:
            raise ValueError("Referenced scan alert no longer exists")
        if not has_verified_alert_quality(alert):
            raise ValueError("Alert data quality is not verified; notification was blocked")

        if self.credentials_factory is None:
            from google.oauth2 import service_account
            from google.auth.transport.requests import Request
            credentials = service_account.Credentials.from_service_account_info(
                service_info,
                scopes=["https://www.googleapis.com/auth/firebase.messaging"],
            )
            credentials.refresh(Request())
        else:
            credentials = self.credentials_factory(service_info)
            credentials.refresh()

        if self.http_post is None:
            import requests
            http_post = requests.post
        else:
            http_post = self.http_post

        title = f"Historical scan alert: {alert['symbol']}"
        body = (
            f"{alert['signal']} | {alert['severity']} | "
            f"technical score {alert['score']:.0f}/100. Manual review required."
        )
        message = {
            "message": {
                "topic": self.topic,
                "notification": {"title": title, "body": body},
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
        response = http_post(
            f"https://fcm.googleapis.com/v1/projects/{self.project_id}/messages:send",
            headers={
                "Authorization": f"Bearer {credentials.token}",
                "Content-Type": "application/json",
            },
            json=message,
            timeout=10,
        )
        response.raise_for_status()
