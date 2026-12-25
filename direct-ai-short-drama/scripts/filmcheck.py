"""Decode a local deliverable. Optionally reconcile SRT, zero-based cuts and locked picture."""
import argparse
import csv
import json
import math
import sys
from pathlib import Path
import re
from local_media import cli, file, main_stream, probe, ratio, report, run, sha, streams


def require(ok, message):
    if not ok:
        raise ValueError(message)


def integer(value):
    require(str(value).isdigit(), f"帧号须为非负整数，收到 {value!r}")
    return int(value)


def parse_srt(path, seconds, warnings):
    text = file(path).read_text(encoding="utf-8-sig").strip()
    def stamp(s):
        match = re.fullmatch(r"(\d{1,3}):([0-5]\d):([0-5]\d)[,.](\d{3})", s)
        require(match, f"无效 SRT 时间码 {s!r}")
        h, m, sec, ms = map(int, match.groups())
        return (h*3600+m*60+sec)*1000+ms
    rows = []
    require(text, "字幕为空")
    for n, block in enumerate(re.split(r"\n[ \t]*\n+", text), 1):
        lines = block.strip().splitlines()
        if lines and lines[0].strip().isdigit():
            lines.pop(0)
        require(len(lines) >= 2 and "-->" in lines[0], f"SRT 第 {n} 条缺时间或文字")
        a, b = map(stamp, re.split(r"\s*-->\s*", lines[0].strip()))
        words = "".join(lines[1:]).strip()
        require(words and a < b and b <= seconds*1000+1, f"SRT 第 {n} 条为空、倒置或超出片尾")
        if rows:
            require(a >= rows[-1][0], f"SRT 第 {n} 条早于上一条开始")
            if a < rows[-1][1]:
                warnings.append(f"SRT 第 {n} 条与前条重叠，核对是否有意同时呈现")
        rows.append((a, b, words))
    return rows


def timeline(path, rate, count, subtitles):
    path = file(path)
    meta = {}
    if path.suffix.lower() == ".csv":
        with path.open(encoding="utf-8-sig", newline="") as f:
            cuts = list(csv.DictReader(f))
    else:
        meta = json.loads(path.read_text(encoding="utf-8-sig"))
        cuts = meta.get("cuts", meta.get("shots"))
        if "rate" in meta:
            require(ratio(meta["rate"]) == rate, "时间线帧率与视频不一致")
        if "frames" in meta:
            require(integer(meta["frames"]) == count, "时间线总帧数与视频不一致")
    require(isinstance(cuts, list) and cuts, "主时间线为空")
    pos = 0
    for i, c in enumerate(cuts, 1):
        pair = next(((a,b) for a,b in (("start","stop"), ("record_in","record_out"),
                      ("起始帧","出点帧"), ("成片入帧","成片出帧")) if a in c and b in c), None)
        require(pair, f"第 {i} 段缺成片入出帧，请使用剪完后的主轨，勿填源帧")
        a, b = [integer(c[k]) for k in pair]
        require(a == pos and a < b <= count, f"第 {i} 段应从 {pos} 开始，实为 [{a},{b})")
        if "length" in c:
            require(integer(c["length"]) == b-a, f"第 {i} 段长度不符")
        pos = b
    require(pos == count, f"主轨止于 {pos}，成片 {count} 帧")
    for event in meta.get("events", []):
        require(integer(event[1]) < count, "事件超出片尾")
    lines = meta.get("dialogue", meta.get("subtitles"))
    aligned = False
    if subtitles and lines is not None:
        require(len(lines) == len(subtitles), "字幕条数与时间线不一致")
        for n, (ab, sub) in enumerate(zip(lines, subtitles), 1):
            for j in (0,1):
                require(abs(integer(ab[j])*1000/rate-sub[j]) <= 1, f"字幕第 {n} 条时间偏离时间线")
            require("".join(str(ab[2]).split()) == "".join(sub[2].split()), f"字幕第 {n} 条文字不一致")
        aligned = True
    return {"cuts": len(cuts), "events_in_range": len(meta.get("events",[])),
            "srt_compared_to_timeline": aligned}


def packet_signature(path, stream):
    obj = probe(path, "-select_streams", str(stream["index"]), "-show_packets",
                "-show_data_hash", "sha256", "-show_entries", "packet=pts,dts,duration,data_hash")
    unit = ratio(stream["time_base"])
    items = []
    for pkt in obj["packets"]:
        require(pkt.get("data_hash") and "pts" in pkt, "视频包缺哈希或 PTS，无法验证画面锁定")
        times = tuple(int(pkt[k])*unit if k in pkt else None for k in ("pts","dts","duration"))
        items.append((times, pkt["data_hash"]))
    require(items, "未读到视频数据包")
    # Include codec configuration, e.g. AVC SPS/PPS, when exposed.
    cfg = probe(path, "-select_streams", str(stream["index"]), "-show_streams",
                "-show_data_hash", "sha256", "-show_entries", "stream=extradata_hash")["streams"][0]
    return cfg.get("extradata_hash"), items


def test(args):
    path = file(args.video)
    media = streams(path)
    v = main_stream(media,"video")
    a = main_stream(media,"audio")
    require(v, "没有动态视频流")
    require(a or args.allow_silent, "缺音轨。如本来就是无声片，使用 --allow-silent")
    rate = ratio(v["avg_frame_rate"])
    warnings = []
    if v.get("r_frame_rate") and v["r_frame_rate"] != "0/0" and rate != ratio(v["r_frame_rate"]):
        warnings.append("平均帧率与标称帧率不同。若为变帧率，按真实时间戳复核，不用均速假设")
    if args.fps:
        require(rate == ratio(args.fps), f"成片帧率为 {rate}，预期 {args.fps}")
    size = f'{v["width"]}x{v["height"]}'
    if args.size:
        require(size == args.size.lower(), f"尺寸为 {size}，预期 {args.size}")
    cmd = ["-nostdin", "-hide_banner", "-v", "info", "-nostats", "-progress", "pipe:1",
           "-xerror", "-protocol_whitelist", "file,pipe", "-i", path, "-map", f'0:{v["index"]}']
    if a:
        cmd.extend(["-map",f'0:{a["index"]}',"-af","ebur128=peak=true:framelog=verbose"])
    result, log = run("ffmpeg", *cmd, "-fps_mode","passthrough","-f","null","-")
    ticks = re.findall(rb"(?m)^frame=\s*(\d+)", result)
    require(ticks and b"progress=end" in result, "未得到完整解码的帧数")
    count = int(ticks[-1])
    require(count > 0, "视频为空")
    if v.get("nb_frames","N/A") != "N/A":
        require(count == int(v["nb_frames"]), "解码总帧数与封装记录不符")
    if args.frames is not None:
        require(count == args.frames, f"共 {count} 帧，预期 {args.frames}")
    vd = float(v.get("duration",count/rate))
    require(vd > 0 and math.isfinite(vd), "无有效时长")
    if abs(vd-count/rate)>1/float(rate):
        warnings.append("实际时长和平均帧率推算相差超过一帧，请检查时间基")
    data = {"video":path.name, "sha256":sha(path), "decoded_frames":count,
            "seconds":round(vd,6), "fps":str(rate), "size":size, "codec":v["codec_name"],
            "audio":None, "warnings":warnings}
    if a:
        summary = log.rsplit("Summary:",1)[-1]
        sound = {"codec":a["codec_name"], "hz":int(a["sample_rate"]), "channels":a["channels"]}
        for key, pat in (("LUFS",r"\bI:\s+([-.\d]+|-inf)\s+LUFS"),
                         ("dBTP",r"Peak:\s+([-.\d]+|-inf)\s+dBFS")):
            match = re.search(pat, summary)
            if match and math.isfinite(float(match[1])):
                sound[key] = float(match[1])
            else:
                warnings.append(f"{key} 无有效读数，检查是否静音")
        if "LUFS" in sound and sound["LUFS"] <= -69:
            warnings.append("整轨电平极低，核对是否缺声")
        if sound.get("dBTP",-1) >= 0:
            warnings.append("真峰值达到或超过 0 dBTP，请试听失真")
        if a.get("duration") and "start_time" in a and "start_time" in v:
            start = float(a["start_time"])-float(v["start_time"])
            end = start+float(a["duration"])-vd
            sound.update(start_delta_ms=round(start*1000,3), end_delta_ms=round(end*1000,3))
            if max(abs(start),abs(end)) > max(1/float(rate),.026):
                warnings.append("音画开始或结束差距较大，核对剪点和尾音")
        else:
            warnings.append("缺少音轨或画面起止数据，需另查同步")
        data["audio"] = sound
    subs = parse_srt(args.srt,vd,warnings) if args.srt else None
    if subs:
        data["srt_count"] = len(subs)
    if args.timeline:
        data["timeline"] = timeline(args.timeline,rate,count,subs)
    if args.same_picture:
        ref = file(args.same_picture)
        require(ref != path, "需另给修改前的文件，不能自比")
        orig = main_stream(streams(ref),"video")
        keys = ("codec_name","width","height","sample_aspect_ratio","pix_fmt","color_space",
                "color_primaries","color_transfer","color_range","side_data_list")
        require(orig and all(orig.get(k) == v.get(k) for k in keys), "画面参数或旋转信息已变化")
        lhs = packet_signature(ref,orig)
        rhs = packet_signature(path,v)
        require(lhs == rhs, "视频配置、编码数据或包时间戳已变化，不能声称只改了声音")
        data["same_picture"] = {"reference":ref.name,"matching_packets":len(rhs[1])}
    data["technical_result"] = "review" if warnings else "pass"
    data["remaining"] = "另看首中尾、动作与字幕遮挡，听重音、串声、环境、尾音。流校验无法证明表演合格。"
    report(data,args.out)
    return 1 if warnings else 0


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("video")
    for arg in ("size","fps","srt","timeline","same-picture","out"):
        p.add_argument("--"+arg)
    p.add_argument("--frames",type=int)
    p.add_argument("--allow-silent",action="store_true")
    return test(p.parse_args())


if __name__=="__main__":
    sys.exit(cli(main))
