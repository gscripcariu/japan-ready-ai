"""Japanese Localization — writes a culturally appropriate first-contact proposal.

Only VERIFIED facts about the prospect may be referenced. Anything the writer
would need but does not have becomes a visible placeholder 【要確認：…】 that a
human must fill or delete before sending. Proposals are ALWAYS drafts that
require human approval; the system never sends email.
"""
from __future__ import annotations

import re

from pydantic import BaseModel

from agents.base import HOUSE_RULES, Agent
from core.japanese_checks import check_letter
from core.schemas import (
    CompanyProfile,
    LanguageIssue,
    MatchResult,
    ProductIntelligence,
    Proposal,
    ProspectDossier,
    VerificationStatus,
)

PLACEHOLDER = re.compile(r"【要確認[:：]([^】]+)】")

SYSTEM = HOUSE_RULES + """
Role: Japanese business-communication specialist. Write a first-contact email
in Japanese from a Romanian food producer to a Japanese company.
Style: formal business Japanese (丁寧語/謙譲語), letter structure
(件名, 宛名, 拝啓 + seasonal/opening phrase, self-introduction, reason for
contacting THIS company, product value in 2-3 points, a modest low-pressure ask
such as sending samples or a short online meeting, closing, 敬具, signature).
Rules:
- Reference ONLY the verified facts provided. Never claim prior contact, mutual
  acquaintances, certifications, prices or volumes not provided.
- Where information is missing, insert a placeholder exactly like
  【要確認：description】 so a human fills it in.
- Keep it under 450 Japanese characters in the body.
Also return an accurate English back-translation and 3-5 cultural notes for the
sender (e.g. why the ask is modest, what to attach)."""


class ProposalDraft(BaseModel):
    subject_ja: str
    body_ja: str
    back_translation_en: str
    cultural_notes: list[str]


class Localization(Agent):
    name = "localization"

    def run(self, company: CompanyProfile, intel: ProductIntelligence,
            dossier: ProspectDossier, match: MatchResult) -> Proposal:
        verified = [e.claim for e in dossier.evidence if e.status == VerificationStatus.VERIFIED]
        user = (
            f"SENDER COMPANY: {company.name} ({company.country}) — {company.description}\n"
            f"PRODUCT: {intel.product_name}. Differentiators: {intel.differentiators}. "
            f"Positioning: {intel.japan_positioning}\n"
            f"RECIPIENT: {dossier.prospect.name}\n"
            f"VERIFIED FACTS ABOUT RECIPIENT (use only these): {verified or 'NONE'}\n"
            f"WHY THEY FIT: {match.rationale}"
        )
        model = self.ctx.settings.fireworks_model_localization or None
        draft = self.ctx.llm.generate(
            agent=self.name, system=SYSTEM, user=user, output_model=ProposalDraft, model=model, temperature=0.3,
            mock_factory=lambda: self._mock(company, intel, dossier, verified),
        )
        return Proposal(
            prospect_id=dossier.prospect.id, prospect_name=dossier.prospect.name,
            subject_ja=draft.subject_ja, body_ja=draft.body_ja,
            back_translation_en=draft.back_translation_en, cultural_notes=draft.cultural_notes,
            placeholders_to_fill=find_placeholders(draft.subject_ja + draft.body_ja),
            language_issues=language_issues(draft.body_ja, draft.subject_ja,
                                            (company.name, dossier.prospect.name, intel.product_name)),
        )

    def _mock(self, company: CompanyProfile, intel: ProductIntelligence,
              dossier: ProspectDossier, verified: list[str]) -> ProposalDraft:
        product = intel.product_name
        body = (
            f"{dossier.prospect.name}\n"
            "【要確認：ご担当部署・ご担当者名】様\n\n"
            "拝啓　時下ますますご清栄のこととお慶び申し上げます。\n"
            "突然のご連絡にて失礼いたします。"
            f"ルーマニアの{company.name}にて海外事業を担当しております【要確認：差出人氏名】と申します。\n\n"
            "貴社が【要確認：検証済みの貴社事業に関する事実】に取り組まれていることを拝見し、"
            f"弊社の「{product}」が貴社の取扱商品としてお役に立てるのではないかと考え、ご連絡いたしました。\n\n"
            f"「{product}」は、小規模生産による品質管理とトレーサビリティを特長とする、"
            "ルーマニア産のスペシャルティ食品です。日本市場ではまだ珍しい産地であることも、"
            "お客様への新しいご提案につながるものと存じます。\n\n"
            "つきましては、商品資料およびサンプルをお送りさせていただけますと幸いです。"
            "ご関心をお持ちいただけましたら、15分ほどオンラインにてご説明の機会を頂戴できますでしょうか。\n\n"
            "ご多忙のところ誠に恐縮ではございますが、ご検討のほど何卒よろしくお願い申し上げます。\n\n"
            "敬具\n\n"
            f"{company.name}\n【要確認：署名（氏名・役職・連絡先）】"
        )
        back = (
            f"To {dossier.prospect.name}, [person in charge]. Dear Sir/Madam — I hope this finds your company "
            f"prospering. Please forgive this sudden message. My name is [sender], responsible for international "
            f"business at {company.name} in Romania. Having seen that your company is engaged in [verified fact], "
            f"I am writing because I believe our '{product}' could be useful as one of your products. It is a "
            "Romanian specialty food distinguished by small-batch quality control and traceability; Romania is still "
            "a rare origin in Japan, which may help you offer something new to your customers. May I send product "
            "materials and samples? If you are interested, could I have about 15 minutes online to explain? "
            "Thank you for considering this despite your busy schedule. Sincerely, [signature]"
        )
        notes = [
            "A modest first ask (samples, 15-minute call) suits Japanese B2B norms better than a hard sales pitch.",
            "Attach a one-page Japanese product sheet (spec, shelf life, certifications) — buyers expect it.",
            "Fill every 【要確認】 placeholder with a verified fact or delete the sentence before sending.",
            "Follow up politely after 7–10 business days; silence is common and not a final 'no'.",
        ]
        if not verified:
            notes.insert(0, "No verified facts about this prospect yet — personalise only after research.")
        return ProposalDraft(subject_ja=f"ルーマニア産スペシャルティ食品のご紹介（{company.name}）",
                      body_ja=body, back_translation_en=back, cultural_notes=notes)


def find_placeholders(text: str) -> list[str]:
    return [m.strip() for m in PLACEHOLDER.findall(text)]


def language_issues(body: str, subject: str, names: tuple[str, ...]) -> list[LanguageIssue]:
    return [LanguageIssue(code=i.code, level=i.level, message=i.message)
            for i in check_letter(body, subject, allowed_names=names)]
