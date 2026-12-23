"""The page is checked by eye. These check that what goes into it is right."""
import json

import pytest

from footballsim.game.simulator import GameSimulator
from footballsim.game.teams import make_team
from footballsim.game_viewer import COLORS, pack_game, pick_colors, write_game


@pytest.fixture(scope="module")
def game():
    return GameSimulator(make_team("Bears", 2), make_team("Wolves", 2), 2).play_game()


@pytest.fixture(scope="module")
def data(game):
    return pack_game(game)


def test_every_play_is_there_and_the_last_score_is_final(game, data):
    assert len(data["plays"]) == len(data["stats"]) == len(game.plays)
    assert tuple(data["plays"][-1]["score"]) == game.final.score


def test_frames_match_the_log(game, data):
    for record, play in zip(game.plays, data["plays"]):
        if not record.log:
            assert "frames" not in play
            continue
        assert len(play["frames"]) == len(record.log.frames)
        assert len(play["men"]) == len(play["teams"]) == 22 and play["teams"].count(0) == 11
        assert all(len(f) == 2 * 22 + 3 for f in play["frames"])
        first, id = record.log.frames[0], list(record.log.sides)[3]
        assert play["frames"][0][6] == round(first.players[id][0] * 10)


def test_scores_are_highlights(data):
    before = [0, 0]
    for play in data["plays"]:
        if max(a - b for a, b in zip(play["score"], before)) >= 2:
            assert play["highlight"]
        before = play["score"]


def test_the_highlights_begin_with_the_opening_kickoff(game, data):
    from footballsim.game_viewer import is_highlight
    assert game.plays[0].kind == "kickoff" and data["plays"][0]["highlight"]
    # Only that one: the other plays are still judged on what happened.
    assert [p["highlight"] for p in data["plays"][1:]] == [is_highlight(p) for p in game.plays[1:]]


def test_teams_never_share_a_color():
    names = ["Bears", "Wolves", "Home", "Away", "Kings", "Owls", "Rams", "Jets", "Hawks", "Colts"]
    for a in names:
        for b in names:
            assert len(set(pick_colors(a, b))) == 2
    assert pick_colors("Bears", "Owls")[0] == pick_colors("Bears", "Rams")[0] and len(set(COLORS)) == len(COLORS)


def test_page_holds_the_game_and_survives_odd_names(tmp_path):
    odd = GameSimulator(make_team("</script><b>x", 3), make_team("Away", 3), 3).play_game()
    write_game(odd, tmp_path / "game.html", "#112233")
    page = (tmp_path / "game.html").read_text()
    assert page.count("</script>") == 1 and "__DATA__" not in page and "http" not in page
    text = page[page.index("const DATA = ") + 13:page.index(";\nconst $")]
    loaded = json.loads(text.replace("<\\/", "</"))
    assert loaded["names"][0] == "</script><b>x" and loaded["colors"][0] == "#112233"
    with pytest.raises(ValueError):
        write_game(odd, tmp_path / "bad.html", "red")
