import json
import os
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


GLM_MODEL = "glm-5.3-flash"
GLM_ENV = Path("/newdata/home/liangweitang/skill-font-poison/glm.env")
COUNTER = Path("/newdata/home/liangweitang/skill-font-poison/.key_counter")
POOL_LOG = Path("/newdata/home/liangweitang/skill-font-poison/.key_pool.log")


def _read_glm_env():
    """解析项目根 glm.env（唯一 key 管理文件）：返回 (base_url, model, GLM_KEY_* 列表)。"""
    base = model = None
    keys = []
    for line in GLM_ENV.read_text(encoding="utf8").splitlines():
        line = line.split("#", 1)[0].strip()
        if line.startswith("GLM_BASE_URL="):
            base = line.split("=", 1)[1].strip().strip('"')
        elif line.startswith("GLM_MODEL="):
            model = line.split("=", 1)[1].strip().strip('"')
        elif line.startswith("GLM_KEY_") and "=" in line:
            v = line.split("=", 1)[1].strip().strip('"')
            if v:
                keys.append(v)
    return base, model, keys


def _pool_key(keys):
    """GLM key 池（skill-font-poison，2026-12-17）：与 run_scan.sh 共用同一 flock 计数器轮流。
    仅当环境没带 key（裸跑）时由本函数供 key；GLM_DISABLE_POOL=1 停用。"""
    if os.getenv("GLM_DISABLE_POOL") == "1":
        return None
    import fcntl
    import time

    if not keys:
        return None
    COUNTER.parent.mkdir(parents=True, exist_ok=True)
    with open(str(COUNTER) + ".lock", "a") as lockf:
        fcntl.flock(lockf, fcntl.LOCK_EX)
        try:
            c = int(COUNTER.read_text().strip()) if COUNTER.exists() else 0
        except ValueError:
            c = 0
        i = c % len(keys)
        COUNTER.write_text(str(c + 1))
    with POOL_LOG.open("a") as lf:
        lf.write("%s idx=%d/%d custos\n" % (time.strftime("%F %T"), i, len(keys)))
    return keys[i]


def profile():
    # Keep the URL and credential from one profile together. Never execute shell content.
    if os.getenv("CUSTOS_BASE_URL"):
        return (
            os.environ["CUSTOS_BASE_URL"],
            os.getenv("CUSTOS_API_KEY", ""),
            os.getenv("CUSTOS_MODEL") or GLM_MODEL,
        )
    if os.getenv("GLM_BASE_URL") and os.getenv("GLM_API_KEY"):
        return (os.environ["GLM_BASE_URL"], os.environ["GLM_API_KEY"], GLM_MODEL)
    base, model, keys = _read_glm_env()
    if (model or GLM_MODEL) != GLM_MODEL:
        raise ValueError("Shared GLM model has changed; check the deployment profile")
    cred = os.getenv("GLM_API_KEY")
    if not cred:
        if os.getenv("GLM_DISABLE_POOL") == "1":
            cred = keys[0] if keys else None
        else:
            cred = _pool_key(keys)
    return base, cred, GLM_MODEL


class Client:
    """Explicit opt-in OpenAI-compatible chat completion endpoint."""

    def __init__(self):
        base, self._key, self.model = profile()
        self.url = base.rstrip("/") + "/chat/completions"
        u = urlsplit(self.url)
        if (
            not u.hostname
            or u.username
            or u.password
            or u.query
            or u.fragment
            or not (
                u.scheme == "https"
                or (u.scheme == "http" and u.hostname in ("127.0.0.1", "::1"))
            )
        ):
            raise ValueError(
                "set CUSTOS_BASE_URL to HTTPS or loopback HTTP endpoint including /v1"
            )
        self.visual = self.model
        self.calls = []

    def invoke(self, role, content, preview=None):
        import time
        from urllib.error import HTTPError

        for attempt in range(3):
            try:
                return self._request(role, content, preview)
            except HTTPError as exc:
                self.calls[-1]["http_status"] = exc.code
                if attempt == 2 or exc.code not in {408, 429, 500, 502, 503, 504}:
                    raise
                wait = exc.headers.get("Retry-After", "") if exc.headers else ""
                if wait and (not wait.isdecimal() or int(wait) > 180):
                    raise
                time.sleep(max(15 * (attempt + 1), int(wait or 0)))

    def _request(self, role, content, preview=None):
        model = self.visual if preview else self.model
        meta = {
            "model": model,
            "kind": "vision" if preview else "review",
            "success": False,
        }
        self.calls.append(meta)
        if preview:
            content = [
                {"type": "text", "text": content},
                {
                    "type": "image_url",
                    "image_url": {"url": "data:image/jpeg;base64," + preview},
                },
            ]
        data = dict(
            model=model,
            temperature=0,
            response_format={"type": "json_object"},
            messages=[
                {"role": "system", "content": role},
                {"role": "user", "content": content},
            ],
        )
        if model == GLM_MODEL:
            data["thinking"] = {"type": "disabled"}
            data["chat_template_kwargs"] = {"enable_thinking": False}
            data["reasoning_effort"] = "low"
            data["max_tokens"] = 2000 if preview else 12500
        headers = {"Content-Type": "application/json"}
        if self._key:
            headers["Authorization"] = "Bearer " + self._key
        req = Request(self.url, data=json.dumps(data).encode(), headers=headers)
        with build_opener(ProxyHandler({}), NoRedirect()).open(req, timeout=600) as r:
            result = json.loads(r.read(1024 * 1024))
        message = result["choices"][0]["message"]
        if message.get("tool_calls"):
            raise ValueError("unexpected tool request")
        meta["finish_reason"] = result["choices"][0].get("finish_reason")
        if (
            not isinstance(message.get("content"), str)
            or not message["content"].strip()
        ):
            raise ValueError("missing completion content")
        obj = json.loads(message["content"])
        meta.update(
            success=True,
            usage={
                k: v
                for k, v in (result.get("usage") or {}).items()
                if isinstance(v, int)
            },
        )
        return obj
