"""The list must survive restarts, damaged files and other people's code."""

import json
import os
import threading

from nodesnitch.ledger import Ledger
from nodesnitch.who import Owner

ME, OTHER = Owner("pack", "nodes.py:1"), Owner("other", "x.py:2")


def reopen(ledger):
    ledger.save()
    return Ledger(ledger.path)


def test_repeating_something_only_counts_it(tmp_path):
    ledger = Ledger(str(tmp_path / "x" / "ledger.json"))
    assert ledger.note(ME, "network", "a.com", "Contacted a.com", detail="a.com:443")
    assert ledger.note(ME, "network", "a.com", "Contacted a.com", detail="a.com:80") is None
    (fact,) = ledger.facts.values()
    assert (fact.count, fact.details) == (2, ["a.com:443", "a.com:80"])


def test_a_very_long_detail_is_cut(tmp_path):
    ledger = Ledger(str(tmp_path / "ledger.json"))
    fact = ledger.note(ME, "program", "python", "Ran python", detail="python -c " + "x" * 50_000)
    assert len(fact.details[0]) < 2_100
    ledger.note(ME, "program", "python", "Ran python", detail="python -c " + "x" * 50_000)
    assert len(fact.details) == 1


def test_the_first_session_is_the_starting_point(tmp_path):
    ledger = Ledger(str(tmp_path / "ledger.json"))
    ledger.note(ME, "network", "a.com", "Contacted a.com")
    ledger.meet(["pack"])
    ledger.note(ME, "network", "b.com", "Contacted b.com")
    assert not any(fact.new for fact in ledger.facts.values())


def test_what_an_extension_starts_doing_later_is_new(tmp_path):
    ledger = Ledger(str(tmp_path / "ledger.json"))
    ledger.note(ME, "network", "a.com", "Contacted a.com")
    ledger.meet(["pack"])
    ledger = reopen(ledger)
    ledger.note(ME, "network", "a.com", "Contacted a.com")
    ledger.note(ME, "network", "b.com", "Contacted b.com")
    ledger.note(OTHER, "network", "c.com", "Contacted c.com")
    assert {fact.target: (fact.new, fact.needs_a_look) for fact in ledger.facts.values()} == {
        "a.com": (False, False),
        "b.com": (True, True),
        "c.com": (False, False),  # it was installed today
    }


def test_reviewed_facts_stay_reviewed(tmp_path):
    ledger = Ledger(str(tmp_path / "ledger.json"))
    first = ledger.note(ME, "secret", "SSH keys", "Opened your SSH keys", 2)
    ledger.note(ME, "secret", "browser passwords", "Opened your browser passwords", 2)
    ledger.mark_seen([first.id])
    ledger = reopen(ledger)
    ledger.note(ME, "secret", "SSH keys", "Opened your SSH keys", 2)
    assert [fact.target for fact in ledger.facts.values() if fact.needs_a_look] == ["browser passwords"]
    ledger.mark_seen()
    assert not any(fact.needs_a_look for fact in ledger.facts.values())


def test_numbers_are_not_reused_after_a_restart(tmp_path):
    ledger = Ledger(str(tmp_path / "ledger.json"))
    ledger.note(ME, "network", "a.com", "Contacted a.com")
    ledger = reopen(ledger)
    assert ledger.note(ME, "network", "b.com", "Contacted b.com").id == 2


def test_a_damaged_file_starts_again(tmp_path):
    path = tmp_path / "ledger.json"
    for text in ("", "{", "[]", '{"facts": 3, "extensions": []}', '{"facts": [{"id": 1}], "extensions": []}'):
        path.write_text(text)
        assert Ledger(str(path)).facts == {}


def test_new_rules_do_not_pass_for_new_behaviour(tmp_path):
    ledger = Ledger(str(tmp_path / "ledger.json"))
    ledger.meet(["pack"])
    ledger.save()
    content = json.loads((tmp_path / "ledger.json").read_text())
    (tmp_path / "ledger.json").write_text(json.dumps({**content, "format": 0}))
    ledger = Ledger(str(tmp_path / "ledger.json"))
    assert not ledger.note(ME, "network", "a.com", "Contacted a.com").new


def test_closing_waits_for_a_save_that_is_half_way_through(tmp_path, monkeypatch):
    ledger = Ledger(str(tmp_path / "ledger.json"))
    ledger.note(ME, "network", "a.com", "Contacted a.com")
    writing, go_on, replace = threading.Event(), threading.Event(), os.replace

    def slow_replace(*names):
        writing.set()
        go_on.wait(5)
        replace(*names)

    monkeypatch.setattr("nodesnitch.ledger.os.replace", slow_replace)
    background = threading.Thread(target=ledger.save)
    background.start()
    writing.wait(5)
    threading.Timer(0.05, go_on.set).start()
    ledger.save()  # what runs when Python closes
    assert (tmp_path / "ledger.json").exists()
    background.join()


def test_a_save_that_fails_is_tried_again(tmp_path, monkeypatch):
    ledger = Ledger(str(tmp_path / "ledger.json"))
    ledger.note(ME, "network", "a.com", "Contacted a.com")
    with monkeypatch.context() as patch:
        patch.setattr("nodesnitch.ledger.os.replace", lambda *_: (_ for _ in ()).throw(PermissionError))
        ledger.save()
    assert not (tmp_path / "ledger.json").exists()
    ledger.save()
    assert (tmp_path / "ledger.json").exists()


def test_a_folder_that_cannot_be_written_is_not_a_problem(tmp_path):
    (tmp_path / "file").write_text("")
    ledger = Ledger(str(tmp_path / "file" / "ledger.json"))
    ledger.note(ME, "network", "a.com", "Contacted a.com")
    ledger.save()


def test_endless_names_do_not_fill_the_memory(tmp_path, monkeypatch):
    monkeypatch.setattr("nodesnitch.ledger._MAX_FACTS", 3)
    ledger = Ledger(str(tmp_path / "ledger.json"))
    for number in range(9):
        ledger.note(ME, "network", f"{number}.com", "Contacted")
    assert len(ledger.facts) == 3


def test_a_broken_file_name_can_be_saved(tmp_path):
    ledger = Ledger(str(tmp_path / "ledger.json"))
    ledger.note(ME, "read", "~/Pictures/\udcff", "Read files in ~/Pictures/\udcff", detail="~/Pictures/\udcff/a.png")
    assert reopen(ledger).facts.keys() == ledger.facts.keys()
