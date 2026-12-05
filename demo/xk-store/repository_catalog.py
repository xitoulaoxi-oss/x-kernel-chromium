"""Read-only public repository search for GitHub and Gitee."""

from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from http.client import HTTPException
import json
import re
from urllib.parse import urlencode, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener


SOURCES = {
    "GitHub": ("https://api.github.com/search/repositories", "github.com"),
    "Gitee": ("https://gitee.com/api/v5/search/repositories", "gitee.com"),
}
REPOSITORY = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,99}/[A-Za-z0-9_][A-Za-z0-9_.-]{0,99}")
LIMIT = 1024 * 1024
GITEE_WEB = "https://so.gitee.com/v1/search/widget/wong1slagnlmzwvsu5ya"


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


@dataclass(frozen=True)
class Repository:
    platform: str
    name: str
    website = ""
    link_label = "Release ↗"

    def __post_init__(self):
        if self.platform not in SOURCES or not REPOSITORY.fullmatch(self.name):
            raise ValueError("无效的仓库标识")

    @property
    def ref(self):
        return self.platform + ":" + self.name

    @property
    def listing(self):
        return "https://" + SOURCES[self.platform][1] + "/" + self.name + "/releases"

    @property
    def evidence(self):
        return self.platform + " · 公开仓库 · 附件待审核"


def fetch_json(endpoint, params):
    request = Request(endpoint + "?" + urlencode(params), headers={
        "Accept": "application/json", "User-Agent": "xk-store"
    })
    with build_opener(NoRedirect()).open(request, timeout=4) as response:
        body = response.read(LIMIT + 1)
    if len(body) > LIMIT:
        raise ValueError("仓库列表超出大小限制")
    return json.loads(body)


def search_gitee_web(query):
    payload = fetch_json(GITEE_WEB, {"q": query, "from": 0, "size": 5})
    if not isinstance(payload, dict) or not isinstance(payload.get("hits"), dict):
        raise ValueError("Gitee 网页搜索响应无效")
    hits = payload["hits"].get("hits")
    if not isinstance(hits, list):
        raise ValueError("Gitee 网页搜索响应无效")
    rows = []
    for hit in hits[:5]:
        fields = hit.get("fields") if isinstance(hit, dict) else None
        urls = fields.get("url") if isinstance(fields, dict) else None
        if not isinstance(urls, list) or not urls or not isinstance(urls[0], str):
            continue
        target = urlsplit(urls[0])
        if target.scheme == "https" and target.netloc == "gitee.com" and not target.query and not target.fragment:
            rows.append({"full_name": target.path[1:]})
    return rows


def search_platform(platform, query):
    endpoint, _ = SOURCES[platform]
    query = "vscode" if query.casefold() in ("vs code", "visual studio code") else query
    params = {"q": query, "per_page": 5, "page": 1}
    if platform == "GitHub":
        params.update(q=query + " in:name", sort="stars")
        result = fetch_json(endpoint, params)
    else:
        try:
            result = search_gitee_web(query)
        except (OSError, ValueError, HTTPException):
            result = fetch_json(endpoint, params)
    if platform == "GitHub" and isinstance(result, dict):
        result = result.get("items")
    if not isinstance(result, list):
        raise ValueError("仓库搜索响应无效")
    rows = {}
    for record in result[:5]:
        if not isinstance(record, dict) or record.get("private"):
            continue
        name = record.get("full_name")
        if isinstance(name, str) and REPOSITORY.fullmatch(name):
            rows[name.casefold()] = Repository(platform, name)
    return list(rows.values())


def lookup(query):
    query = " ".join(query.split())[:100]
    if len(query) < 2:
        return [], []
    rows, issues = [], []
    with ThreadPoolExecutor(max_workers=len(SOURCES)) as pool:
        queries = [(platform, pool.submit(search_platform, platform, query)) for platform in SOURCES]
        for platform, task in queries:
            try:
                found = task.result()
            except (OSError, ValueError, HTTPException):
                issues.append(f"暂时无法查询 {platform} 仓库。")
                continue
            if not found:
                issues.append(f"{platform} 未找到匹配的仓库。")
            rows.extend(found)
    return rows, issues
