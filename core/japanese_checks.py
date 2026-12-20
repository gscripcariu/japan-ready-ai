"""Deterministic checks on Japanese business letters.

A model can write fluent Japanese that is still wrong for a first contact: invented
prior relationships, casual endings, leftover English, a 拝啓 without its 敬具, or a
letter too long for a busy buyer. These rules catch what a script can catch. They do
NOT replace the founder's native-level review (see docs/EVIDENCE_POLICY.md).

level "fail"  → blocks QA ("fail" overall) — e.g. an invented relationship.
level "warn"  → shown to the user as a flag to fix before approval.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

JA_CHAR = re.compile(r"[\u3040-\u30ff\u3400-\u9fff\uff66-\uff9f]")
PLACEHOLDER = re.compile(r"【要確認[:：][^】]+】")
MAX_BODY_CHARS = 650  # prompt asks for ≤ 450; allow headroom for names and signature

# Phrases implying a relationship or history we have not verified. Never acceptable in a cold first contact.
INVENTED_RELATIONSHIP = [
    "先日はお世話になりました", "いつもお世話になっております", "以前お会いし", "ご紹介いただき", "ご紹介により",
    "かねてより貴社と", "お取引いただいて", "取引実績のある貴社", "お電話でお話しした",
]
# Commitments a producer must confirm before they appear in writing.
UNCONFIRMED_COMMITMENTS = re.compile(r"(\d[\d,.]*\s*(円|ユーロ|€|%|％|トン|kg|ケース|個|本))|最低価格|独占販売|保証いたします")
CASUAL_ENDINGS = re.compile(r"(?<![でま])(だ|である|だよ|だね)。")


@dataclass(frozen=True)
class LetterIssue:
    code: str
    level: str  # "fail" | "warn"
    message: str


def check_letter(body: str, subject: str = "", allowed_names: tuple[str, ...] = ()) -> list[LetterIssue]:
    issues: list[LetterIssue] = []
    text = PLACEHOLDER.sub("", body)
    for name in allowed_names:
        if name:
            text = text.replace(name, "")

    for phrase in INVENTED_RELATIONSHIP:
        if phrase in body:
            issues.append(LetterIssue("invented_relationship", "fail",
                                      f"Implies a prior relationship we have not verified: 「{phrase}」"))

    if "拝啓" in body and "敬具" not in body.split("拝啓", 1)[1]:
        issues.append(LetterIssue("haikei_keigu", "warn", "「拝啓」 opens the letter but 「敬具」 does not close it."))
    if "敬具" in body and "拝啓" not in body:
        issues.append(LetterIssue("haikei_keigu", "warn", "「敬具」 without 「拝啓」."))

    if len(body) > MAX_BODY_CHARS:
        issues.append(LetterIssue("too_long", "warn",
                                  f"{len(body)} characters — keep a first contact under {MAX_BODY_CHARS}."))

    visible = re.sub(r"\s", "", text)
    if visible:
        ratio = len(JA_CHAR.findall(visible)) / len(visible)
        if ratio < 0.6:
            issues.append(LetterIssue("not_japanese", "warn", f"Only {ratio:.0%} Japanese characters."))
    if re.search(r"(?:[A-Za-z]{2,}[ ,.;:]+){4,}[A-Za-z]{2,}", text):
        issues.append(LetterIssue("english_left", "warn", "Contains an English phrase — translate or remove it."))

    m = UNCONFIRMED_COMMITMENTS.search(body)
    if m:
        issues.append(LetterIssue("unconfirmed_commitment", "warn",
                                  f"States a figure or commitment — confirm with the producer: 「{m.group(0)}」"))
    m = CASUAL_ENDINGS.search(body)
    if m:
        issues.append(LetterIssue("casual_register", "warn", f"Plain-form ending in a business letter: 「{m.group(0)}」"))

    if subject and len(subject) > 60:
        issues.append(LetterIssue("subject_long", "warn", "Subject line over 60 characters."))
    return issues
