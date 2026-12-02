"""App thật cho `test_two_servers_pg.py`: chỉ LLM là giả (như fixture `scripted_agent`). Mỗi lần chạy `submit_my_leave` ghi
một dòng vào SUBMIT_LOG rồi chờ SUBMIT_SECONDS, để hai lần bấm "Đồng ý" ở hai tiến trình chồng lên nhau."""

import dataclasses
import os
import time
from pathlib import Path

from src.agents.graph import build_graph
from src.agents.tools import TOOL_REGISTRY
from src.api import routes
from tests.conftest import GuardedScript, app, echo_generate

tool = TOOL_REGISTRY["submit_my_leave"]


def _slow_submit(ctx, args):
    with Path(os.environ["SUBMIT_LOG"]).open("a") as log:
        log.write(f"{os.getpid()}\n")
    time.sleep(float(os.environ["SUBMIT_SECONDS"]))
    return tool.fn(ctx, args)


TOOL_REGISTRY["submit_my_leave"] = dataclasses.replace(tool, fn=_slow_submit)
routes.agent = build_graph(reason_fn=GuardedScript(), generate_fn=echo_generate)

__all__ = ["app"]
