"""Shared offline timing. Keep measurements, estimates and the requested cut distinct."""
import math
import re

HAN = r"[\u3400-\u9fff\uf900-\ufaff\U00020000-\U000323af]"
TOKEN = re.compile(HAN + r"|\d|[^\W\d_]+?(?=" + HAN + r"|[\W\d_]|$)", re.UNICODE)


def number(value, name, positive=False):
    if isinstance(value, bool):
        raise ValueError(name + " 需要秒数或速率")
    try:
        n = float(value)
    except (ValueError, TypeError, OverflowError):
        raise ValueError(name + " 需为数值") from None
    if not math.isfinite(n) or n < 0 or (positive and n == 0):
        raise ValueError(name + " 需为有限" + ("正数" if positive else "非负数"))
    return n


def estimate(beats, seconds, edit_seconds=None, lead_s=0, tail_s=0, rehearsal_s=None):
    """One lane. A continuous read includes pauses. Never infer pace from a deadline.

    Retain legacy cps for relative phrasing. A faster guess alone cannot establish
    a shorter slot. A timed performance may be as fast or slow as it really is.
    """
    seconds = number(seconds, "seconds", True)
    edit = seconds if edit_seconds is None else number(edit_seconds, "edit_seconds", True)
    limit = min(edit, seconds)
    lead, tail = number(lead_s, "lead_s"), number(tail_s, "tail_s")
    rehearsal = number(rehearsal_s, "rehearsal_s", True) if rehearsal_s is not None else None
    items, alerts, holds = [], [], []
    fixed, guessed, neutral = lead + tail, 0., 0.
    turns = total = 0
    for index, b in enumerate(beats):
        words = b["line"]
        if not isinstance(words, str) or not words.strip():
            raise ValueError("对白不能为空")
        units = len(TOKEN.findall(words))
        han = len(re.findall(HAN, words))
        chars = han + len(re.findall(r"\d", words))
        other = (units - chars) / 2.5
        total += units
        gap = number(b.get("pause_before_s", 0), "pause_before_s")
        fixed += gap
        approx = chars / number(b.get("cps", 5), "cps", True) + other
        measured = b.get("spoken_s") is not None
        duration = number(b["spoken_s"], "spoken_s", True) if measured else approx
        if duration <= 0 or not math.isfinite(duration):
            raise ValueError("无法估计读时，使用实际读时 spoken_s")
        if measured:
            fixed += duration
        else:
            guessed += duration
            neutral += chars / 5 + other
        if index and beats[index-1].get("speaker") != b.get("speaker"):
            turns += 1
        items.append(dict(id=b["id"], units=units, han=han, pause_before_s=gap,
                          estimate_s=round(approx, 4), source="measured" if measured else "estimate",
                          duration=duration))

    # Only interpolate unknown spans. Neither a new cut nor a fee quote retimes speech.
    budget = max(neutral, guessed)
    if rehearsal is not None and guessed:
        if rehearsal > fixed:
            budget = rehearsal - fixed
        else:
            holds.append("整段试读扣除明确停顿和已量台词后没有剩余时间，核对录音范围")
    elif guessed < neutral - .001:
        alerts.append(f"按自填语速约 {fixed+guessed:.2f} 秒，常规粗估约 {fixed+neutral:.2f} 秒。快慢关系保留，实际读时可替代粗估")
    clock = lead
    for item in items:
        clock += item["pause_before_s"]
        span = item.pop("duration")
        if item["source"] == "estimate":
            span = span / guessed * budget
            if rehearsal is not None:
                item["source"] = "interpolated"
        item.update(start=round(clock, 4), end=round(clock + span, 4))
        clock += span
    required = max(clock + tail, rehearsal or 0)
    if not math.isfinite(required):
        raise ValueError("对白时间超出可计算范围")
    if required > limit + .001:
        basis = "预排" if guessed and rehearsal is None else "试读与已知留白"
        holds.append(f"{basis}需约 {required:.2f} 秒，入片可用 {limit:g} 秒。按实际试读调整窗口或拆镜，保留原词和气口")
    if guessed and any(i["source"] != "measured" and i["units"] != i["han"] for i in items):
        alerts.append("数字和跨语言文本的读时受实际发音影响")
    return dict(seconds=seconds, edit_seconds=edit, available_s=round(limit, 4),
                lead_s=lead, tail_s=tail, units=total, speaker_changes=turns, items=items,
                required_s=round(required, 4), rehearsal_s=rehearsal, holds=holds, alerts=alerts)
