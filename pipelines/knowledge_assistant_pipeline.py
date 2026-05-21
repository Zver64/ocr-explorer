"""
title: Local Knowledge Assistant RAG
author: local
description: Routes Open WebUI chat messages through the local knowledge assistant RAG backend.
requirements: requests
"""

from __future__ import annotations

import os
from typing import Any

import requests
from pydantic import BaseModel, Field


class Pipeline:
    class Valves(BaseModel):
        backend_base_url: str = Field(
            default=os.getenv("KNOWLEDGE_ASSISTANT_BACKEND_URL", "http://backend:8000"),
            description="Base URL for the local knowledge assistant backend.",
        )
        top_k: int = Field(default=8, description="Number of chunks to retrieve from RAG.")
        request_timeout: int = Field(default=180, description="Backend request timeout in seconds.")

    def __init__(self) -> None:
        self.name = "Knowledge RAG"
        self.valves = self.Valves()

    def pipe(
        self,
        user_message: str,
        model_id: str,
        messages: list[dict[str, Any]],
        body: dict[str, Any],
    ) -> str:
        del model_id, messages, body
        endpoint = f"{self.valves.backend_base_url.rstrip('/')}/chat"
        try:
            response = requests.post(
                endpoint,
                json={"message": user_message, "filters": {}, "top_k": self.valves.top_k},
                timeout=self.valves.request_timeout,
            )
            response.raise_for_status()
        except requests.RequestException as exc:
            detail = None
            if isinstance(exc, requests.HTTPError) and exc.response is not None:
                try:
                    detail = exc.response.json().get("detail")
                except ValueError:
                    detail = exc.response.text
            return f"RAG backend error: {detail or exc}"

        payload = response.json()
        answer = payload.get("answer") or ""
        sources = payload.get("sources") or []
        if not sources:
            return answer

        source_lines = ["\n\nSources:"]
        for index, source in enumerate(sources, start=1):
            page = f", page {source['page']}" if source.get("page") else ""
            score = f", score {source['score']:.3f}" if isinstance(source.get("score"), (int, float)) else ""
            source_lines.append(
                f"{index}. {source.get('file_name', 'Unknown file')}{page}{score}\n"
                f"   {source.get('path', '')}"
            )
        return f"{answer}{chr(10).join(source_lines)}"
