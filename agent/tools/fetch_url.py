from urllib.parse import urlsplit
from urllib.request import Request, urlopen

from lib.approval import Approval
from lib.registry import MAX_OUTPUT, string_parameters, tool


@tool(
    "fetch_url",
    "获取 HTTP 或 HTTPS 网页或接口的文本内容。",
    string_parameters(url="完整的 HTTP 或 HTTPS URL"),
    approval=Approval.ALWAYS,
)
def fetch_url(url: str) -> str:
    address = urlsplit(url)
    if address.scheme not in {"http", "https"} or not address.hostname:
        raise ValueError("请提供完整的 HTTP 或 HTTPS URL。")
    request = Request(url, headers={"User-Agent": "ai-agent"})
    with urlopen(request, timeout=15) as response:
        # 只取返回给模型所需的内容，避免下载整份大响应。
        data = response.read(MAX_OUTPUT * 4 + 1)
        encoding = response.headers.get_content_charset() or "utf-8"
    return data.decode(encoding, errors="replace")
