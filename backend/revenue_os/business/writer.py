"""Deterministic script and metadata writer, with optional local or pasted-in AI drafts.

It only arranges facts the owner supplied. Where a fact is missing it leaves a visible 【...】 gap, and the
quality gate refuses to publish anything that still contains one: the system never invents a claim.
"""

from __future__ import annotations

import json
import re

import httpx

from ..config import config
from ..core.safety import clean_text, looks_like_injection, quote_untrusted

GAP = re.compile(r"【[^】]*】")

FORMATS: dict[str, dict] = {
    "problem-solution": {"en": "Problem to solution", "th": "ปัญหาสู่ทางออก",
                         "parts": ["hook", "problem", "point", "point", "point", "cta"]},
    "list": {"en": "Quick list", "th": "รวมข้อควรรู้", "parts": ["hook", "point", "point", "point", "point", "point", "cta"]},
    "tutorial": {"en": "Step by step", "th": "สอนทีละขั้น", "parts": ["hook", "step", "step", "step", "result", "cta"]},
    "before-after": {"en": "Before and after", "th": "ก่อนและหลัง", "parts": ["hook", "before", "point", "point", "after", "cta"]},
    "review": {"en": "Honest review", "th": "รีวิวตรงไปตรงมา",
               "parts": ["hook", "point", "point", "point", "caution", "disclosure", "cta"]},
}

LINES = {
    "th": {
        "hook": ["{topic} เรื่องที่{audience}ควรรู้", "ก่อนเริ่ม{topic} ฟังตรงนี้ก่อน", "{topic} สรุปให้เข้าใจใน {sec} วินาที"],
        "problem": "ปัญหาที่เจอบ่อยคือ {problem}", "point": "ข้อ {n} {point}", "step": "ขั้นที่ {n} {point}",
        "before": "ก่อนหน้านี้ {problem}", "after": "หลังปรับแล้ว {result}", "result": "ผลที่ได้คือ {result}",
        "caution": "ข้อควรระวัง {caution}", "disclosure": "คลิปนี้มีลิงก์แนะนำสินค้า ผู้จัดทำอาจได้รับค่าคอมมิชชัน",
        "cta": "{cta}", "default_cta": "ถ้ามีประโยชน์ กดติดตามไว้ได้เลย", "audience": "คุณ",
        "gap": {"point": "ใส่ข้อเท็จจริงข้อที่ {n}", "problem": "ใส่ปัญหาที่ผู้ชมเจอ", "result": "ใส่ผลลัพธ์จริงที่ตรวจสอบได้",
                "caution": "ใส่ข้อเสียหรือข้อควรระวัง"},
        "aff": "ลิงก์ในโพสต์นี้เป็นลิงก์แอฟฟิลิเอต ผู้จัดทำอาจได้รับค่าคอมมิชชันโดยคุณไม่ต้องจ่ายเพิ่ม"},
    "en": {
        "hook": ["{topic}: what {audience} should know", "Before you start with {topic}, hear this", "{topic} explained in {sec} seconds"],
        "problem": "The usual problem: {problem}", "point": "Number {n}: {point}", "step": "Step {n}: {point}",
        "before": "Before: {problem}", "after": "After: {result}", "result": "The result: {result}",
        "caution": "One caution: {caution}", "disclosure": "This video has affiliate links. We may earn a commission",
        "cta": "{cta}", "default_cta": "Follow along if this was useful", "audience": "you",
        "gap": {"point": "add fact number {n}", "problem": "add the viewer's problem", "result": "add a real, checkable result",
                "caution": "add a drawback or caution"},
        "aff": "Links in this post are affiliate links. We may earn a commission at no extra cost to you."},
}


def _clean_list(v) -> list[str]:
    if isinstance(v, str):
        v = v.splitlines()
    return [t for t in (clean_text(x, 240) for x in (v or [])) if t]


def write_script(*, topic: str, fmt: str, language: str, seconds: int, brief: dict, variant: int = 0) -> list[dict]:
    lang = LINES.get(language, LINES["en"])
    points = _clean_list(brief.get("points"))
    parts = FORMATS[fmt]["parts"]
    slots = [p for p in parts if p in ("point", "step")]
    # Use every fact: grow or shrink the middle to match what was supplied.
    if points and len(points) != len(slots):
        first = next(i for i, p in enumerate(parts) if p in ("point", "step"))
        kind = parts[first]
        rest = [p for p in parts if p not in ("point", "step")]
        parts = rest[:first] + [kind] * min(len(points), 10) + rest[first:]
    if brief.get("affiliate") and "disclosure" not in parts:
        parts = [*parts[:-1], "disclosure", parts[-1]]

    def value(name: str, n: int = 0) -> str:
        if name == "point":
            return points[n - 1] if n <= len(points) else f"【{lang['gap']['point'].format(n=n)}】"
        return clean_text(brief.get(name), 240) or f"【{lang['gap'][name]}】"

    out, n = [], 0
    for kind in parts:
        if kind in ("point", "step"):
            n += 1
            text = lang[kind].format(n=n, point=value("point", n))
        elif kind == "hook":
            text = clean_text(brief.get("hook"), 200) or lang["hook"][variant % len(lang["hook"])].format(
                topic=topic, audience=clean_text(brief.get("audience"), 60) or lang["audience"], sec=seconds)
        elif kind == "cta":
            text = clean_text(brief.get("cta"), 200) or lang["default_cta"]
        elif kind == "disclosure":
            text = lang["disclosure"]
        else:
            field = {"problem": "problem", "before": "problem", "after": "result", "result": "result",
                     "caution": "caution"}[kind]
            text = lang[kind].format(**{field: value(field)})
        out.append({"kind": kind, "text": text})
    return time_script(out, seconds)


def time_script(sections: list[dict], seconds: int) -> list[dict]:
    weights = [max(12, len(s["text"])) for s in sections]
    total = sum(weights) or 1
    for s, w in zip(sections, weights, strict=True):
        s["seconds"] = round(max(1.8, seconds * w / total), 2)
    return sections


def write_metadata(*, title: str, topic: str, language: str, script: list[dict], brief: dict, link: str = "") -> dict:
    lang = LINES.get(language, LINES["en"])
    body = [s["text"] for s in script if s["kind"] not in ("hook", "cta", "disclosure")]
    desc = [title, "", *[f"• {t}" for t in body]]
    if link:
        desc += ["", link]
    if brief.get("affiliate"):
        desc += ["", lang["aff"]]
    words = _clean_list(brief.get("keywords")) or [topic]
    tags = list(dict.fromkeys(re.sub(r"\s+", "", w).strip("#") for w in words))[:15]
    per_platform = {
        "youtube": {"title": title[:100], "caption": "\n".join(desc)[:4900]},
        "facebook": {"title": title[:100], "caption": "\n".join([*desc, "", " ".join(f"#{t}" for t in tags[:5])])},
        "instagram": {"title": "", "caption": "\n".join([*desc, "", " ".join(f"#{t}" for t in tags[:10])])[:2200]},
        "tiktok": {"title": "", "caption": " ".join([title, *([lang["aff"]] if brief.get("affiliate") else []),
                                                     *(f"#{t}" for t in tags[:5])])[:2200]},
        "pinterest": {"title": title[:100], "caption": " ".join([title, *body[:2],
                                                                 *([lang["aff"]] if brief.get("affiliate") else [])])[:500]},
        "linkedin": {"title": title[:100], "caption": "\n".join(desc)[:3000]},
        "shopee": {"title": title[:100], "caption": "\n".join(desc)[:3000]},
    }
    return {"tags": tags, "platforms": per_platform}


# ---- optional AI drafts. The output is data: it is validated and never triggers an action.

def ai_brief(*, topic: str, fmt: str, language: str, seconds: int, brief: dict) -> str:
    """A prompt the owner can paste into any assistant they already use; the reply is pasted back."""
    want = {"title": "...", "script": [{"kind": "hook", "text": "..."}, {"kind": "point", "text": "..."},
                                       {"kind": "cta", "text": "..."}]}
    facts = "\n".join(f"- {p}" for p in _clean_list(brief.get("points"))) or "- (none)"
    return (f"Write a {seconds}-second short-video script in {'Thai' if language == 'th' else 'English'}, "
            f"format: {FORMATS[fmt]['en']}.\nUse only the facts below. Do not invent numbers, results, prices or "
            f"testimonials. Reply with JSON only, shaped like:\n{json.dumps(want, ensure_ascii=False)}\n\n"
            + quote_untrusted(f"Topic: {topic}\nAudience: {brief.get('audience', '')}\nFacts:\n{facts}"))


def parse_ai_draft(text: str, seconds: int) -> dict:
    m = re.search(r"\{.*\}", text, re.S)
    try:
        d = json.loads(m.group(0)) if m else None
    except json.JSONDecodeError as e:
        raise ValueError("the reply is not valid JSON") from e
    if not isinstance(d, dict) or not isinstance(d.get("script"), list) or not 2 <= len(d["script"]) <= 20:
        raise ValueError("the reply must contain a script with 2 to 20 sections")
    allowed = {"hook", "problem", "point", "step", "before", "after", "result", "caution", "disclosure", "cta"}
    script = []
    for x in d["script"]:
        body = clean_text(x.get("text") if isinstance(x, dict) else "", 400)
        if not body:
            raise ValueError("a script section is empty")
        if looks_like_injection(body):
            raise ValueError("the reply contains text that looks like instructions to a machine")
        kind = x.get("kind")
        script.append({"kind": kind if kind in allowed else "point", "text": body})
    return {"title": clean_text(d.get("title"), 100), "script": time_script(script, seconds)}


def local_ai_available() -> bool:
    if not config.llama_url:
        return False
    try:
        return httpx.get(f"{config.llama_url.rstrip('/')}/health", timeout=1.5).is_success
    except httpx.HTTPError:
        return False


def local_ai_draft(prompt: str, seconds: int) -> dict:
    """llama.cpp's own server on this computer. Only loopback addresses are accepted."""
    if httpx.URL(config.llama_url).host not in ("127.0.0.1", "localhost", "::1"):
        raise ValueError("REVENUE_OS_LLAMA_URL must point to this computer")
    r = httpx.post(f"{config.llama_url.rstrip('/')}/v1/chat/completions", timeout=300, json={
        "messages": [{"role": "user", "content": prompt}], "temperature": 0.6, "max_tokens": 1200,
        "response_format": {"type": "json_object"}})
    r.raise_for_status()
    return parse_ai_draft(r.json()["choices"][0]["message"]["content"], seconds)
