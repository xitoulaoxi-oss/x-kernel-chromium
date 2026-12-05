"""Look up verified publisher records in Flathub's public directory."""

from dataclasses import dataclass
import json
import re
from urllib.request import HTTPRedirectHandler, Request, build_opener

from official import read_signed


DIRECTORY = "https://flathub.org/apps/collection/verified"
SEARCH_API = "https://flathub.org/api/v2/search"
SEARCH_LABEL = "查公开目录"
UNAVAILABLE = "暂时无法查询 Flathub 验证目录。"
NO_RESULTS = "公开目录中未找到匹配的记录。"
APP_ID = re.compile(r"[A-Za-z0-9_-]+(?:\.[A-Za-z0-9_-]+){2,}")
DOMAIN_LABEL = r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?"
DOMAIN = re.compile(rf"(?:{DOMAIN_LABEL}\.)+[a-z]{{2,63}}")
RESERVED_ENDINGS = (".arpa", ".example", ".internal", ".invalid", ".local", ".localhost", ".onion", ".test")
RESPONSE_LIMIT = 2 * 1024 * 1024


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


@dataclass(frozen=True)
class VerifiedApp:
    app_id: str
    name: str
    arm64: bool
    method: str
    website: str
    cached_on: str = ""
    link_label = "验证记录 ↗"

    @property
    def listing(self):
        return "https://flathub.org/apps/" + self.app_id

    @property
    def evidence(self):
        method = {
            "website": "域名验证",
            "manual": "人工验证",
            "login_provider": "账号验证",
        }.get(self.method, "发布者验证")
        arch = "Flathub 提供 ARM64 包" if self.arm64 else "Flathub 未列出 ARM64 包"
        cached = f" · 离线快照 {self.cached_on}" if self.cached_on else ""
        return f"Flathub · {method} · {arch}{cached}"


def lookup_snapshot(query):
    try:
        record = read_signed("flathub-verified")
    except (OSError, ValueError, KeyError):
        return []
    needle = query.strip().casefold()
    return [
        VerifiedApp(item["app_id"], item["name"], item["arm64"], item["method"], item["website"],
                    record["reviewed_on"])
        for item in record["apps"]
        if any(needle in text.casefold() for text in (item["app_id"], item["name"], item["website"]))
    ]


def lookup(query):
    query = query.strip()[:100]
    if not query:
        return []
    body = json.dumps({
        "query": query,
        "filters": [{"filterType": "verification_verified", "value": "true"}],
        "hits_per_page": 20,
    }).encode("utf-8")
    request = Request(SEARCH_API, data=body, headers={
        "Content-Type": "application/json",
        "Accept": "application/json",
        "User-Agent": "xk-store",
    })
    with build_opener(NoRedirect()).open(request, timeout=6) as response:
        data = response.read(RESPONSE_LIMIT + 1)
    if len(data) > RESPONSE_LIMIT:
        raise ValueError("Flathub response is too large")
    payload = json.loads(data)
    if not isinstance(payload, dict) or not isinstance(payload.get("hits"), list):
        raise ValueError("Invalid Flathub search response")

    found = {}
    needle = query.casefold()
    exact_id = APP_ID.fullmatch(query)
    for hit in payload["hits"][:20]:
        if not isinstance(hit, dict) or hit.get("verification_verified") is not True:
            continue
        app_id = hit.get("app_id")
        name = hit.get("name")
        if (not isinstance(app_id, str) or len(app_id) > 200 or not APP_ID.fullmatch(app_id)
                or not isinstance(name, str) or not name.strip()):
            continue
        method = hit.get("verification_method")
        domain = hit.get("verification_website")
        domain = domain.lower() if isinstance(domain, str) else ""
        if (method != "website" or len(domain) > 253
                or not DOMAIN.fullmatch(domain) or domain.endswith(RESERVED_ENDINGS)):
            domain = ""
        searchable = (app_id, name, domain, hit.get("developer_name"))
        # The API ranks related apps too. Require a local match before showing evidence.
        if exact_id:
            matches = needle == app_id.casefold()
        else:
            matches = any(isinstance(value, str) and needle in value.casefold() for value in searchable)
        if not matches:
            continue
        arches = hit.get("arches")
        found[app_id] = VerifiedApp(app_id, name[:140],
                                    isinstance(arches, list) and "aarch64" in arches,
                                    method if isinstance(method, str) else "",
                                    "https://" + domain + "/" if domain else "")
    return sorted(found.values(), key=lambda app: (needle not in (app.name.casefold(), app.app_id.casefold()),
                                                  not app.arm64, app.name.casefold()))
