from __future__ import annotations

import json
import os
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlparse

import requests
from dotenv import load_dotenv


class OpenProjectApiError(RuntimeError):
    """Raised when an OpenProject API call fails."""


@dataclass
class AuthConfig:
    mode: str
    token: str | None
    username: str | None
    password: str | None


def load_env() -> None:
    """Load environment variables from .env when available."""
    load_dotenv(override=False)


def extract_id_from_href(href: str) -> str | None:
    """Extract the last URL path segment as an identifier."""
    parsed = urlparse(href)
    segments = [segment for segment in parsed.path.split("/") if segment]
    if not segments:
        return None
    return segments[-1]


class OpenProjectClient:
    def __init__(self, base_url: str, auth: AuthConfig, timeout: int = 30) -> None:
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self.session = requests.Session()
        self.session.headers.update({"Accept": "application/hal+json"})

        if auth.mode == "bearer":
            if not auth.token:
                raise ValueError("OPENPROJECT_API_TOKEN is required for bearer authentication.")
            self.session.headers.update({"Authorization": f"Bearer {auth.token}"})
        elif auth.mode == "basic_apikey":
            if not auth.token:
                raise ValueError("OPENPROJECT_API_TOKEN is required for basic_apikey authentication.")
            self.session.auth = ("apikey", auth.token)
        elif auth.mode == "basic_userpass":
            if not auth.username or not auth.password:
                raise ValueError(
                    "OPENPROJECT_USERNAME and OPENPROJECT_PASSWORD are required for basic_userpass authentication."
                )
            self.session.auth = (auth.username, auth.password)
        else:
            raise ValueError(
                "Unsupported OPENPROJECT_AUTH_MODE. Use bearer, basic_apikey, or basic_userpass."
            )

    def request(
        self,
        method: str,
        path: str,
        *,
        params: dict[str, Any] | None = None,
        body: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        url = f"{self.base_url}{path}"
        headers: dict[str, str] = {}
        data: str | None = None

        if body is not None:
            headers["Content-Type"] = "application/json"
            data = json.dumps(body)

        try:
            response = self.session.request(
                method=method,
                url=url,
                params=params,
                data=data,
                headers=headers,
                timeout=self.timeout,
            )
        except requests.RequestException as exc:
            raise OpenProjectApiError(f"Request failed: {method} {url} ({exc})") from exc

        if response.status_code < 200 or response.status_code >= 300:
            details = response.text
            try:
                payload = response.json()
                error_identifier = payload.get("errorIdentifier")
                message = payload.get("message")
                details = f"errorIdentifier={error_identifier}, message={message}"
            except ValueError:
                pass
            raise OpenProjectApiError(
                f"OpenProject API error: {method} {url} -> {response.status_code}. {details}"
            )

        try:
            return response.json()
        except ValueError as exc:
            raise OpenProjectApiError(f"Invalid JSON response: {method} {url}") from exc

    def list_collection(
        self, path: str, *, initial_params: dict[str, Any] | None = None
    ) -> list[dict[str, Any]]:
        params = dict(initial_params or {})
        params.setdefault("offset", 1)
        params.setdefault("pageSize", 100)

        elements: list[dict[str, Any]] = []
        while True:
            payload = self.request("GET", path, params=params)
            batch = payload.get("_embedded", {}).get("elements", [])
            elements.extend(batch)

            next_href = (
                payload.get("_links", {}).get("nextByOffset", {}) or {}
            ).get("href")
            if not next_href:
                break

            params["offset"] = params["offset"] + params["pageSize"]

        return elements

    def get_all_projects(self) -> list[dict[str, Any]]:
        return self.list_collection("/api/v3/projects", initial_params={"pageSize": 100})

    def find_project_by_identifier(self, identifier: str) -> dict[str, Any] | None:
        for project in self.get_all_projects():
            if project.get("identifier") == identifier:
                return project
        return None

    def create_project(self, identifier: str, name: str, description_raw: str) -> dict[str, Any]:
        body = {
            "identifier": identifier,
            "name": name,
            "description": {"format": "markdown", "raw": description_raw},
            "public": True,
        }
        return self.request("POST", "/api/v3/projects", body=body)

    def get_project_type_href(self, project_id: str) -> str:
        payload = self.request("GET", f"/api/v3/projects/{project_id}/types")
        elements = payload.get("_embedded", {}).get("elements", [])
        if not elements:
            raise OpenProjectApiError(f"No type available for project id={project_id}")
        type_href = elements[0].get("_links", {}).get("self", {}).get("href")
        if not type_href:
            raise OpenProjectApiError(f"Could not resolve type href for project id={project_id}")
        return type_href

    def list_project_work_packages(self, project_id: str) -> list[dict[str, Any]]:
        return self.list_collection(
            f"/api/v3/projects/{project_id}/work_packages", initial_params={"pageSize": 100}
        )

    def create_work_package(
        self,
        project_id: str,
        *,
        type_href: str,
        subject: str,
        description_raw: str,
    ) -> dict[str, Any]:
        body = {
            "subject": subject,
            "description": {"format": "markdown", "raw": description_raw},
            "_links": {
                "type": {"href": type_href},
            },
        }
        return self.request("POST", f"/api/v3/projects/{project_id}/work_packages", body=body)


def build_auth_from_env() -> AuthConfig:
    mode = os.getenv("OPENPROJECT_AUTH_MODE", "bearer").strip()
    return AuthConfig(
        mode=mode,
        token=os.getenv("OPENPROJECT_API_TOKEN"),
        username=os.getenv("OPENPROJECT_USERNAME"),
        password=os.getenv("OPENPROJECT_PASSWORD"),
    )
