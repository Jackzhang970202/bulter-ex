# -*- coding: utf-8 -*-
"""Model gateway HTTP API."""
from fastapi import APIRouter, Body, HTTPException, Request

from ..platform import auth
from . import service

router = APIRouter(prefix="/api/gateway", tags=["gateway"])


def _tenant(user):
    return user.get("tenant_id") or "t_default"


def _run(fn, *args, **kwargs):
    try:
        return fn(*args, **kwargs)
    except service.GatewayError as exc:
        raise HTTPException(exc.status, f"{exc.code}: {exc.message}")


@router.get("/providers")
def list_providers(request: Request):
    user = auth.current_user(request)
    return {"items": service.list_providers(_tenant(user))}


@router.post("/providers")
def create_provider(request: Request, payload: dict = Body(default={})):
    user = auth.current_user(request)
    return _run(service.create_provider, _tenant(user),
                payload.get("name") or "", payload.get("kind") or "openai",
                payload.get("base_url") or "", payload.get("protocol") or "",
                payload.get("secret") or "", payload.get("enabled", True))


@router.patch("/providers/{provider_id}")
def update_provider(request: Request, provider_id: str,
                    payload: dict = Body(default={})):
    user = auth.current_user(request)
    return _run(service.update_provider, provider_id, _tenant(user), payload)


@router.delete("/providers/{provider_id}")
def delete_provider(request: Request, provider_id: str):
    user = auth.current_user(request)
    return _run(service.delete_provider, provider_id, _tenant(user))


@router.post("/providers/{provider_id}/test")
def test_provider(request: Request, provider_id: str):
    user = auth.current_user(request)
    return _run(service.test_provider, provider_id, _tenant(user))


@router.get("/models")
def list_models(request: Request, provider_id: str = ""):
    user = auth.current_user(request)
    return {"items": service.list_models(_tenant(user), provider_id)}


@router.post("/providers/{provider_id}/models")
def add_model(request: Request, provider_id: str,
              payload: dict = Body(default={})):
    user = auth.current_user(request)
    return _run(service.add_model, _tenant(user), provider_id,
                payload.get("model") or "", payload.get("label") or "",
                payload.get("capabilities") or None,
                payload.get("context_window") or 0,
                payload.get("max_output") or 0,
                payload.get("price_in") or 0, payload.get("price_out") or 0)


@router.delete("/models/{model_id}")
def delete_model(request: Request, model_id: str):
    user = auth.current_user(request)
    return _run(service.delete_model, _tenant(user), model_id)


@router.get("/budget")
def get_budget(request: Request):
    user = auth.current_user(request)
    return service.budget_status(_tenant(user))


@router.put("/budget")
def set_budget(request: Request, payload: dict = Body(default={})):
    user = auth.current_user(request)
    auth.require(request, "admin")
    return _run(service.set_budget, _tenant(user),
                payload.get("daily_tokens") or 0)


@router.get("/usage")
def usage(request: Request, group_by: str = "model", limit: int = 50):
    user = auth.current_user(request)
    return service.usage_summary(_tenant(user), group_by, limit)
