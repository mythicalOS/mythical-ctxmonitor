"""The statusline's usage-limit segment, end to end against the real script.

Claude Code sends `.rate_limits.five_hour` and `.rate_limits.seven_day` independently;
either may be absent. The weekly figure must render on its own, and each figure carries a
label (`5h` / `7d`) so a weekly percentage can never be read as the five-hour one.
"""
import json
import os
import re
import subprocess

from conftest import BIN

STATUSLINE = os.path.join(BIN, "statusline-command.sh")
ANSI = re.compile(r"\x1b\[[0-9;]*m|\x1b\]8;;[^\a]*\a")

RED, YELLOW, ORANGE, SOFT_GREEN = "\x1b[0;31m", "\x1b[0;33m", "\x1b[38;5;208m", "\x1b[92m"


def render(tmp_path, rate_limits):
    payload = {"model": {"display_name": "Test"}, "workspace": {"current_dir": str(tmp_path)}}
    if rate_limits is not None:
        payload["rate_limits"] = rate_limits
    env = dict(os.environ, HOME=str(tmp_path))
    out = subprocess.run(["bash", STATUSLINE], input=json.dumps(payload), text=True,
                         env=env, cwd=str(tmp_path), capture_output=True, timeout=60)
    assert out.returncode == 0, out.stderr
    return out.stdout


def plain(s):
    return ANSI.sub("", s)


def rate_segment(s):
    """The rendered '⚡ ...' segment with colour codes intact, or None."""
    m = re.search(r"(?:\x1b\[[0-9;]*m)?⚡.*?(?= \x1b\[2m \| |\n|$)", s)
    return m.group(0) if m else None


def win(pct, resets=1738425600):
    return {"used_percentage": pct, "resets_at": resets}


def test_weekly_only_is_shown_with_its_label(tmp_path):
    out = render(tmp_path, {"seven_day": win(63.4)})
    assert "⚡ 7d:63%" in plain(out)
    assert "5h" not in plain(out)


def test_five_hour_only(tmp_path):
    out = render(tmp_path, {"five_hour": win(42)})
    assert "⚡ 5h:42%" in plain(out)
    assert "7d" not in plain(out)


def test_both_windows_show_both_labelled(tmp_path):
    out = render(tmp_path, {"five_hour": win(42), "seven_day": win(63)})
    assert "⚡ 5h:42% 7d:63%" in plain(out)


def test_neither_window_shows_nothing(tmp_path):
    for rl in (None, {}, {"spend_limit": {"used_percentage": 10, "resets_at": 1}}):
        out = render(tmp_path, rl)
        assert "⚡" not in out, rl


def test_non_numeric_values_are_treated_as_absent(tmp_path):
    for bad in ("abc", "", None, True, [], {"x": 1}):
        out = render(tmp_path, {"five_hour": win(bad), "seven_day": win(bad)})
        assert "⚡" not in out, bad
    # one bad window does not hide the other
    out = render(tmp_path, {"five_hour": win("n/a"), "seven_day": win(12)})
    assert "⚡ 7d:12%" in plain(out) and "5h" not in plain(out)


def test_weekly_has_its_own_colour_steps(tmp_path):
    cases = [(10, SOFT_GREEN), (55, YELLOW), (80, ORANGE), (95, RED)]
    for pct, colour in cases:
        seg = rate_segment(render(tmp_path, {"seven_day": win(pct)}))
        assert seg is not None, pct
        assert seg.startswith(colour + "⚡ 7d:"), (pct, seg)


def test_five_hour_colour_steps_unchanged(tmp_path):
    cases = [(10, SOFT_GREEN), (55, ORANGE), (75, YELLOW), (95, RED)]
    for pct, colour in cases:
        seg = rate_segment(render(tmp_path, {"five_hour": win(pct)}))
        assert seg.startswith(colour + "⚡ 5h:"), (pct, seg)
