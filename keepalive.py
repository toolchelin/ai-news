"""게시판 데이터베이스가 멈추지 않게 글 하나를 읽는다. 게시판을 안 쓰면 아무것도 하지 않는다."""

import urllib.request

from build import board_settings, load_yaml
from collect import ROOT

if __name__ == "__main__":
    board = board_settings(load_yaml(ROOT / "site.yaml"))
    if board:
        request = urllib.request.Request(f"{board['url']}/rest/v1/posts?select=id&limit=1")
        request.add_unredirected_header("apikey", board["key"])
        with urllib.request.urlopen(request, timeout=30) as response:
            print("게시판 응답", response.status)
