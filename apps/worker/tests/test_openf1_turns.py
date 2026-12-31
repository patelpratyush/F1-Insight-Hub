import httpx
import pytest
from f1_worker.sources.openf1 import OpenF1Client
from f1_worker.sources.openf1_telemetry import OpenF1TelemetryLoader
from f1_worker.sources.openf1_turns import Turns


class OpenF1:
    """Its limits for requests without an account, on a clock that only our waiting moves."""

    def __init__(self, answer_s: float = 0.0) -> None:
        self.now, self.answer_s = 1000.0, answer_s
        self.asked: list[float] = []
        self.refuse_next: list[float] = []

    async def sleep(self, seconds: float) -> None:
        self.now += seconds

    async def reply(self) -> httpx.Response:
        self.asked.append(self.now)
        self.now += self.answer_s
        for limit, seconds in ((3, 1), (30, 60)):
            assert sum(self.asked[-1] - t < seconds for t in self.asked) <= limit
        if self.refuse_next:
            wait = self.refuse_next.pop(0)
            return httpx.Response(429, headers={"retry-after": str(wait)})
        return httpx.Response(200, json=[])

    def turns(self) -> Turns:
        return Turns(clock=lambda: self.now, sleep=self.sleep)


@pytest.mark.parametrize("answer_s", [0.0, 0.15, 5.0])
async def test_both_limits_hold_however_fast_the_answers_are(answer_s: float) -> None:
    openf1 = OpenF1(answer_s)
    turns = openf1.turns()
    for _ in range(100):
        assert (await turns.ask(openf1.reply)).status_code == 200


async def test_retries_count_and_everything_waits_as_long_as_asked() -> None:
    openf1 = OpenF1()
    turns = openf1.turns()
    for n in range(60):
        if n % 7 == 0:
            openf1.refuse_next = [7.0, 3.0]
        assert (await turns.ask(openf1.reply)).status_code == 200
    first, second, third = openf1.asked[:3]
    assert second - first >= 7 and third - second >= 3
    openf1.refuse_next = [1.0] * 9
    assert (await turns.ask(openf1.reply)).status_code == 429  # gives up, visibly


async def test_jobs_share_one_queue() -> None:
    """The laps job and the telemetry job in turns, as in one run."""
    openf1 = OpenF1()
    turns = openf1.turns()

    async def handler(_request: httpx.Request) -> httpx.Response:
        return await openf1.reply()

    http = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    laps, telemetry = OpenF1Client(http, turns=turns), OpenF1TelemetryLoader(http, turns=turns)
    for _ in range(12):
        for name in ("drivers", "laps", "pit", "stints"):
            await laps.records(name, 1)
            await telemetry._get(f"{name}?session_key=1")
    assert len(openf1.asked) == 96
