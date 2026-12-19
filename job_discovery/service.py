"""Authenticated v3 ranking service; separate from legacy localhost demo."""
from collections import Counter
import hmac
import json
import os
import re
import threading
import time
import uuid

from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, PlainTextResponse
from pydantic import Field

from .api import Profile, VersionedRequest
from .queue import RedisJobs, QueueConflict, QueueFull
from .semantic import configured_retriever

MAX_BODY = 2 * 1024 * 1024
BUCKETS = (0.01,0.05,0.1,0.25,0.5,1.0,2.5,5.0,10.0)


class SemanticProfile(Profile):
    resume_text: str = Field(default="",max_length=12000)


class SemanticRequest(VersionedRequest):
    profile: SemanticProfile


class BodyLimit:
    def __init__(self, app):
        self.app = app

    async def __call__(self,scope,receive,send):
        if scope["type"] != "http" or scope["method"] != "POST":
            return await self.app(scope,receive,send)
        chunks, size = [], 0
        while True:
            message = await receive()
            if message["type"] == "http.disconnect":
                return
            body = message.get("body",b"")
            size += len(body)
            if size > MAX_BODY:
                return await JSONResponse({"detail":"Request too large"},status_code=413)(scope,receive,send)
            chunks.append(body)
            if not message.get("more_body"):
                break
        provided = False
        async def buffered():
            nonlocal provided
            if not provided:
                provided = True
                return {"type":"http.request","body":b"".join(chunks),"more_body":False}
            return await receive()
        return await self.app(scope,buffered,send)


class Metrics:
    def __init__(self):
        self.lock = threading.Lock()
        self.counts = Counter()
        self.buckets = Counter()
        self.duration = 0.0

    def observe(self,status,elapsed):
        with self.lock:
            self.counts[str(status//100)+"xx"] += 1
            self.duration += elapsed
            for bucket in BUCKETS:
                if elapsed <= bucket:
                    self.buckets[bucket] += 1

    def render(self,store):
        with self.lock:
            lines = ["# TYPE discovery_requests_total counter"]
            lines += [f'discovery_requests_total{{status_class="{k}"}} {v}' for k,v in sorted(self.counts.items())]
            lines += ["# TYPE discovery_request_duration_seconds histogram"]
            lines += [f'discovery_request_duration_seconds_bucket{{le="{b}"}} {self.buckets[b]}' for b in BUCKETS]
            count = sum(self.counts.values())
            lines += [f'discovery_request_duration_seconds_bucket{{le="+Inf"}} {count}',
                      f"discovery_request_duration_seconds_count {count}",
                      f"discovery_request_duration_seconds_sum {self.duration}"]
        if store:
            try:
                queue = store.metrics()
                lines += ["# TYPE discovery_queue_depth gauge",f'discovery_queue_depth {queue["queued"]}',
                          "# TYPE discovery_worker_jobs_total counter",
                          f'discovery_worker_jobs_total{{status="done"}} {queue["done"]}',
                          f'discovery_worker_jobs_total{{status="failed"}} {queue["failed"]}']
            except Exception:
                lines += ["discovery_queue_available 0"]
        return "\n".join(lines)+"\n"


def create_app(*, keys=None, store=None, retrieve=None, quota=None):
    # Keys are local secrets, never committed. Each credential maps to one principal.
    keys = keys if keys is not None else json.loads(os.getenv("DISCOVERY_API_KEYS","{}"))
    if not isinstance(keys,dict) or any(not isinstance(k,str) or not isinstance(v,str) or len(v)<24
                                       for k,v in keys.items()):
        raise ValueError("Configure principal-to-key mapping; keys must be at least 24 characters")
    if len(set(keys.values())) != len(keys):
        raise ValueError("Keys must be unique")
    if store is None and os.getenv("DISCOVERY_REDIS_URL"):
        store = RedisJobs.from_url(os.environ["DISCOVERY_REDIS_URL"])
    retrieve = retrieve or configured_retriever()
    limit = quota if quota is not None else int(os.getenv("DISCOVERY_RATE_LIMIT","60"))
    if limit < 1:
        raise ValueError("Rate limit must be positive")
    metrics = Metrics()
    local_lock = threading.Lock()
    local_windows = {}
    app = FastAPI(title="AI Job Discovery — ranking service",version="3.0.0")
    app.add_middleware(BodyLimit)
    origins = [o.strip() for o in os.getenv("DISCOVERY_CORS_ORIGINS","").split(",") if o.strip()]
    if origins:
        app.add_middleware(CORSMiddleware,allow_origins=origins,allow_methods=["GET","POST"],
                           allow_headers=["Authorization","Content-Type","Idempotency-Key"])

    @app.exception_handler(RequestValidationError)
    async def validation_error(request,exc):
        # Pydantic's default may echo the submitted resume or listing input.
        return JSONResponse({"detail":"Invalid request","errors":[{"loc":e["loc"],"type":e["type"]}
                            for e in exc.errors()]},status_code=422)

    @app.middleware("http")
    async def instrumentation(request,call_next):
        start = time.perf_counter()
        response = await call_next(request)
        response.headers["Cache-Control"] = "no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"
        if request.url.path.startswith("/api/v3/"):
            metrics.observe(response.status_code,time.perf_counter()-start)
        return response

    def authenticate(authorization: str | None = Header(default=None)):
        if not authorization or not authorization.startswith("Bearer "):
            raise HTTPException(401,"Bearer credential required",headers={"WWW-Authenticate":"Bearer"})
        supplied = authorization[7:]
        principal = next((name for name,token in keys.items()
                          if hmac.compare_digest(supplied.encode(),token.encode())),None)
        if principal is None:
            raise HTTPException(401,"Invalid credential",headers={"WWW-Authenticate":"Bearer"})
        return principal

    def limited(owner: str = Depends(authenticate)):
        try:
            if store:
                allowed = store.rate_allowed(owner,limit)
            else:
                window = int(time.monotonic() // 60)
                with local_lock:
                    old,count = local_windows.get(owner,(-1,0))
                    count = count+1 if old==window else 1
                    local_windows[owner] = (window,count)
                    allowed = count<=limit
        except Exception as exc:
            raise HTTPException(503,"Rate limiter unavailable") from exc
        if not allowed:
            raise HTTPException(429,"Rate limit exceeded",headers={"Retry-After":"60"})
        return owner

    @app.get("/health")
    def health():
        if store:
            try:
                store.redis.ping()
            except Exception:
                raise HTTPException(503,"Queue unavailable")
        return {"status":"ok","queue_enabled":store is not None}

    @app.get("/metrics",response_class=PlainTextResponse)
    def monitoring(owner: str = Depends(authenticate)):
        return PlainTextResponse(metrics.render(store),media_type="text/plain; version=0.0.4; charset=utf-8")

    @app.post("/api/v3/shortlist")
    def shortlist(request: SemanticRequest,owner: str = Depends(limited)):
        try:
            return retrieve([j.model_dump() for j in request.jobs],request.profile.model_dump(),request.limit)
        except ValueError as exc:
            raise HTTPException(422,"Invalid listing batch") from exc
        except Exception as exc:
            raise HTTPException(503,"Ranking unavailable") from exc

    @app.post("/api/v3/jobs",status_code=202)
    def submit(request: SemanticRequest,owner: str = Depends(limited),
               key: str = Header(alias="Idempotency-Key",min_length=1,max_length=80)):
        if not store:
            raise HTTPException(503,"Async queue not configured")
        if not re.fullmatch(r"[A-Za-z0-9._-]+",key):
            raise HTTPException(422,"Invalid idempotency key")
        if len({j.id for j in request.jobs}) != len(request.jobs):
            raise HTTPException(422,"Each listing ID must be unique")
        try:
            job_id,created = store.submit(owner,key,request.model_dump())
        except QueueConflict as exc:
            raise HTTPException(409,"Key already used for different input") from exc
        except QueueFull as exc:
            raise HTTPException(429,"Queue capacity reached",headers={"Retry-After":"30"}) from exc
        except Exception as exc:
            raise HTTPException(503,"Queue unavailable") from exc
        return {"id":job_id,"created":created,"status_url":"/api/v3/jobs/"+job_id}

    @app.get("/api/v3/jobs/{job_id}")
    def status(job_id: uuid.UUID,owner: str=Depends(limited)):
        if not store:
            raise HTTPException(503,"Async queue not configured")
        try:
            result = store.get(owner,str(job_id))
        except Exception as exc:
            raise HTTPException(503,"Queue unavailable") from exc
        if result is None:
            raise HTTPException(404,"Job not found or expired")
        return result

    return app

app = create_app()
