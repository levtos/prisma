"""Why an answer changed: only what differs from the answer before counts (#344)."""

from datetime import UTC, datetime, timedelta

from core_contracts.history_changes import ChangesQuery, Origins, changes_in_memory

START = datetime(2026, 5, 1, 8, tzinfo=UTC)
ORIGINS = Origins(
    {
        "b.title": "source.title",
        "b.artist": "source.artist",
        "b.volume": "source.volume",
        "b.door": "source.door",
    },
    {"b.title": "media_title", "b.artist": "media_artist"},
)


class Recorder:
    def __init__(self):
        self.tables = {
            "contract_state_history": {},
            "source_observation_history": {},
            "history_gap": {},
        }
        self.seq = 0
        self.revision = 1
        self.epoch = "one"

    def heard(self, binding, value, **extra):
        self.seq += 1
        reference = f"v2:{self.epoch}:{self.revision}:ha:{self.seq}:{binding}"
        self.tables["source_observation_history"][reference] = {
            "binding_id": binding,
            "value_normalized": value,
            "normalized": True,
            **extra,
        }
        return reference

    def said(self, minute, value, evidence, status="valid", reasons=()):
        self.seq += 1
        at = (START + timedelta(minutes=minute)).isoformat()
        self.tables["contract_state_history"][f"{self.seq}:c"] = {
            "contract_id": "c",
            "publication_seq": self.seq,
            "published_at": at,
            "epoch_id": self.epoch,
            "registry_revision": self.revision,
            "contract_health": "healthy",
            "fields": {
                "value": {
                    "status": status,
                    "value": value,
                    "quality": "healthy",
                    "evidence": evidence,
                    "reasons": [
                        {"code": code, "input": "x", "source_id": source, "since": at}
                        for code, source in reasons
                    ],
                }
            },
        }

    def causes(self):
        query = ChangesQuery(contract_id="c", since=START, until=START + timedelta(hours=1))
        answer = changes_in_memory(self.tables, query, ORIGINS)
        points = answer["fields"]["value"]["points"]
        return [
            (point["value"], answer["causes"][point["cause"]] if "cause" in point else None)
            for point in points
        ]


def test_a_new_song_is_the_cause_although_the_volume_was_reported_again():
    log = Recorder()
    first = [log.heard("b.title", "Lied A"), log.heard("b.artist", "Band A")]
    log.said(0, 0.5, [*first, log.heard("b.volume", 30)])
    second = [log.heard("b.title", "Lied B"), log.heard("b.artist", "Band B")]
    log.said(3, 0.2, [*second, log.heard("b.volume", 30)])
    assert log.causes()[-1] == (
        0.2,
        [{"kind": "song", "title": "Lied B", "artist": "Band B"}],
    )


def test_a_title_alone_names_the_artist_that_stayed():
    log = Recorder()
    artist = log.heard("b.artist", "Band A")
    log.said(0, 1, [log.heard("b.title", "Lied A"), artist])
    log.said(3, 2, [log.heard("b.title", "Lied B"), artist])
    assert log.causes()[-1][1] == [{"kind": "song", "title": "Lied B", "artist": "Band A"}]


def test_several_causes_are_all_named():
    log = Recorder()
    log.said(0, 1, [log.heard("b.volume", 30), log.heard("b.door", True)])
    log.said(3, 2, [log.heard("b.volume", 40), log.heard("b.door", False)])
    assert log.causes()[-1][1] == [
        {"kind": "source", "source_id": "source.volume"},
        {"kind": "source", "source_id": "source.door"},
    ]


def test_the_first_answer_has_nothing_to_be_compared_with():
    log = Recorder()
    log.said(1, 1, [log.heard("b.volume", 30)])
    # Nothing came before; its only proof is what brought it about.
    assert log.causes() == [(1, [{"kind": "source", "source_id": "source.volume"}])]


def test_the_same_proofs_with_another_answer_mean_that_a_time_was_reached():
    log = Recorder()
    volume = log.heard("b.volume", 30)
    log.said(0, True, [volume])
    log.said(3, False, [volume])
    assert log.causes()[-1] == (False, [{"kind": "time"}])


def test_restart_settings_and_silence_are_told_apart():
    log = Recorder()
    log.said(0, 1, [log.heard("b.volume", 30)])
    log.revision = 2
    log.said(1, 2, [log.heard("b.volume", 30)])
    log.epoch = "two"
    log.said(2, None, [], "unknown", [("input_unavailable", "source.volume")])
    volume = log.heard("b.volume", 30)
    log.said(3, 2, [volume])
    log.said(4, None, [volume], "unknown", [("input_stale", "source.volume")])
    assert [cause for _, cause in log.causes()][1:] == [
        [{"kind": "settings"}],
        [{"kind": "restart"}],
        [{"kind": "source", "source_id": "source.volume"}],
        [{"kind": "silent", "source_id": "source.volume"}],
    ]
