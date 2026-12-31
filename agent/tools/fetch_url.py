from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

from ._registry import MAX_OUTPUT, _params, tool


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args: object, **kwargs: object) -> None:
        # 只请求用户确认过的地址，重定向作为工具错误回传。
        return None


@tool(
    "fetch_url",
    "经用户确认后获取 HTTP 或 HTTPS 文本，遇到重定向时返回错误。",
    _params(url="完整的 HTTP 或 HTTPS URL"),
)
def fetch_url(url: str) -> str:
    address = urlsplit(url)
    if address.scheme not in {"http", "https"} or not address.hostname:
        raise ValueError("请提供完整的 HTTP 或 HTTPS URL。")
    answer = input(f"\n[需要确认] 获取网页：{url!r}\n允许？(y/n) ")
    if answer.strip().lower() != "y":
        return "用户拒绝获取该网页"

    request = Request(url, headers={"User-Agent": "ai-agent"})
    opener = build_opener(NoRedirect())
    with opener.open(request, timeout=15) as response:
        # 只取返回给模型所需的内容，避免下载整份大响应。
        data = response.read(MAX_OUTPUT * 4 + 1)
        encoding = response.headers.get_content_charset() or "utf-8"
    try:
        return data.decode(encoding, errors="replace")
    except LookupError:
        return data.decode("utf-8", errors="replace")
