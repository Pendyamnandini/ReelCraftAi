import math
import re
import textwrap


def timestamp(seconds, srt):
    base = 1000 if srt else 100
    ticks = max(0, round(seconds * base))
    total, fraction = divmod(ticks, base)
    minutes, second = divmod(total, 60)
    hour, minute = divmod(minutes, 60)
    return (f"{hour:02}:{minute:02}:{second:02},{fraction:03}" if srt
            else f"{hour}:{minute:02}:{second:02}.{fraction:02}")


def cues_for(project, narration, voice_timing):
    if project.caption_style == "off":
        return []
    if narration and not voice_timing:
        return narration
    cues, start = [], 0
    for index, scene in enumerate(project.scenes):
        text = scene.caption.strip()
        span = min(scene.duration, voice_timing.get(index, scene.duration))
        words = text.split()
        groups = max(1, math.ceil(len(words) / 9))
        for i in range(groups):
            chunk = words[i*9:(i+1)*9]
            if chunk:
                a, b = start + span * i / groups, start + span * (i+1) / groups
                cues.append({"start": a, "end": b, "text": " ".join(chunk),
                             "words": [{"start": a+(b-a)*j/len(chunk), "end": a+(b-a)*(j+1)/len(chunk),
                                        "text": word} for j, word in enumerate(chunk)]})
        start += scene.duration
    return cues


def export(cues, project, size, folder):
    width, height = size
    srt = "\n\n".join(f"{i}\n{timestamp(c['start'], True)} --> {timestamp(c['end'], True)}\n{c['text']}"
                      for i, c in enumerate(cues, 1))
    (folder / "captions.srt").write_text(srt + "\n", encoding="utf-8")
    rgb = project.caption_color[1:]
    color = f"&H00{rgb[4:6]}{rgb[2:4]}{rgb[:2]}"
    align = {"bottom": 2, "center": 5, "top": 8}[project.caption_position]
    font_size = round(project.caption_size * min(width, height) / 1080)
    lines = [
        "[Script Info]", "ScriptType: v4.00+", f"PlayResX: {width}", f"PlayResY: {height}",
        "[V4+ Styles]",
        "Format: Name,Fontname,Fontsize,PrimaryColour,SecondaryColour,OutlineColour,BackColour,Bold,Italic,Underline,StrikeOut,ScaleX,ScaleY,Spacing,Angle,BorderStyle,Outline,Shadow,Alignment,MarginL,MarginR,MarginV,Encoding",
        f"Style: Main,{project.caption_font},{font_size},{color},&H0000E4FF,&H00150E1A,&H900F0B16,{0 if project.caption_style == 'minimal' else -1},0,0,0,100,100,0,0,1,3,1,{align},{width//12},{width//12},{height//10},1",
        "[Events]", "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text",
    ]
    def clean(value):
        return re.sub(r"[{}\\\x00-\x1f]", " ", value)
    def dialogue(a, b, value):
        if timestamp(a, False) != timestamp(b, False):
            lines.append(f"Dialogue: 0,{timestamp(a, False)},{timestamp(b, False)},Main,,0,0,0,,{value}")
    for cue in cues:
        a, b = cue["start"], cue["end"]
        words = [word for word in cue.get("words", []) if word.get("text")]
        if project.caption_style in ("highlight", "karaoke") and words:
            for i, word in enumerate(words):
                if project.caption_style == "highlight":
                    value = " ".join(("{\\c&H00E4FF&}" + clean(w["text"]) + "{\\c}") if i == j
                                     else clean(w["text"]) for j, w in enumerate(words))
                else:
                    value = " ".join(("{\\c&H00E4FF&}" + clean(w["text"]) + "{\\c}") if j <= i
                                     else clean(w["text"]) for j, w in enumerate(words))
                begin = a if i == 0 else max(a, word["start"])
                end = b if i == len(words)-1 else min(b, words[i+1]["start"])
                if end > begin:
                    dialogue(begin, end, value)
        else:
            prefix = "{\\fad(100,80)\\fscx90\\fscy90\\t(0,150,\\fscx100\\fscy100)}" if project.caption_style == "bold" and project.animations else ""
            dialogue(a, b, prefix + r"\N".join(textwrap.wrap(clean(cue["text"]), max(12, int(width/font_size*1.45)))))
    (folder / "captions.ass").write_text("\n".join(lines) + "\n", encoding="utf-8")
