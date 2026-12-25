"""An invented Home Assistant beside the finished image, and the person at its page.

Runs in a container of the same image under the address of the supervisor: Prisma
connects to it as to Home Assistant, and only from here it accepts requests of the page.
One JSON line in, one JSON line out.
"""

import asyncio
import json
import sys

from aiohttp import ClientError, ClientSession, web
from fake_ha import FakeHA

from core_contracts.clock import SystemClock

HEADERS = {"X-Authoring-Protocol": "2", "X-Prisma-Features": "extensions.v1"}


async def report(ha: FakeHA, entity: str, state: str, attributes: dict) -> None:
    now = SystemClock().now_utc().isoformat()
    stamps = dict.fromkeys(("last_changed", "last_updated", "last_reported"), now)
    new = {"state": state, "attributes": attributes, **stamps}
    old, ha.states[entity] = ha.states.get(entity), new
    await ha.emit(
        {
            "kind": "changed",
            "entity_id": entity,
            "old_state": old,
            "new_state": new,
            "time_fired": now,
        }
    )


async def main(app: str) -> None:
    ha = FakeHA(v2=True, record_requests=False)
    outside = web.Application()
    outside.add_subapp("/core", ha.application())
    runner = web.AppRunner(outside)
    await runner.setup()
    await web.TCPSite(runner, "0.0.0.0", 80).start()
    async with ClientSession(headers=HEADERS) as session:
        while line := await asyncio.to_thread(sys.stdin.readline):
            order = json.loads(line)
            answer: dict = {"status": 200, "body": None}
            if order["do"] == "report":
                await report(ha, order["entity"], order["state"], order["attributes"])
            elif order["do"] == "appointments":
                ha.calendars[order["entity"]] = order["events"]
            else:
                body = order["body"]
                method = "GET" if body is None else "POST"
                try:
                    async with session.request(
                        method, f"http://{app}:8099/api/v1/{order['path']}", json=body
                    ) as reply:
                        answer = {"status": reply.status, "body": await reply.json()}
                except (ClientError, ValueError) as error:
                    answer = {"status": 0, "body": type(error).__name__}
            print(json.dumps(answer), flush=True)


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1]))
