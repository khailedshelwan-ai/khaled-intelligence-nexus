"""Event/relationship lexicon (EN/AR) with a CAMEO/Goldstein-inspired cooperation score
(-10 = most conflictual, +10 = most cooperative). Scores are a transparent heuristic used
for trend indicators only; they are not a measure of intent."""
from __future__ import annotations

import re

# type, score, english regex, arabic regex
RELATIONS = [
    ("ATTACKED", -10, r"\b(strik(e|es|ing)|struck|attack(ed|s|ing)?|bomb(ed|ing|s)?|shell(ed|ing)|air ?strikes?|missile (strike|attack)s?|drone (strike|attack)s?|fired (missiles|rockets) at|targeted)\b", r"(هجوم|هاجم|ضربة|ضربات|قصف|استهدف|استهداف|غارة|غارات)"),
    ("SEIZED", -7, r"\b(seiz(ed|es|ing)|detain(ed|s)?|arrest(ed|s)?|captur(ed|es))\b", r"(احتجز|احتجاز|اعتقل|صادر|استولى)"),
    ("THREATENED", -6, r"\b(threaten(ed|s|ing)?|warn(ed|s)|vow(ed|s)? to retaliate|ultimatum)\b", r"(هدد|تهدد|تهديد|حذر|حذرت|توعد)"),
    ("SANCTIONED", -6, r"\b(sanction(ed|s|ing)?|blacklist(ed)?|designat(ed|es) .{0,30}terror)", r"(عقوبات|فرض عقوبات|العقوبات)"),
    ("INTERCEPTED", -5, r"\b(intercept(ed|s|ion)?|shot down)\b", r"(اعتراض|اعترض|أسقط)"),
    ("DEPLOYED_FORCES", -4, r"\b(deploy(ed|s|ment)?|dispatch(ed)? (troops|forces|warships)|aircraft carrier|reinforcements?)\b", r"(نشر قوات|حاملة طائرات|تعزيزات)"),
    ("CONDEMNED", -4, r"\b(condemn(ed|s|ation)?|denounc(ed|es)|criticiz(ed|es)|criticis(ed|es)|slammed)\b", r"(أدان|أدانت|ندد|نددت|استنكر|استنكرت|انتقد)"),
    ("ACCUSED", -3, r"\b(accus(ed|es|ing)|blam(ed|es|ing))\b", r"(اتهم|اتهمت|اتهام|حمّل)"),
    ("REJECTED", -3, r"\b(reject(ed|s)|refus(ed|es)|dismiss(ed|es))\b", r"(رفض|رفضت|ترفض|يرفض)"),
    ("APPEALED_TO", 1, r"\b(urg(ed|es|ing)|call(ed|s)? (on|for)|press(ed|es) .{0,20}to|appeal(ed|s) to)\b", r"(دعا|دعت|حث|حثت|طالب|طالبت|ناشد)"),
    ("URGED_RESTRAINT", 2, r"\b(restraint|de-?escalat\w*|calm|ceasefire|cease-fire|truce)\b", r"(ضبط النفس|التهدئة|خفض التصعيد|وقف إطلاق النار|هدنة)"),
    ("COMMUNICATED_WITH", 2, r"\b(phon(ed|e call)|call(ed)? with|spoke (with|to)|talked (with|to)|message to)\b", r"(اتصال|اتصالا|هاتفي|هاتف|رسالة إلى)"),
    ("PRAISED", 3, r"\b(welcom(ed|es)|prais(ed|es)|commend(ed|s))\b", r"(رحب|رحبت|أشاد|أشادت)"),
    ("SUPPORTS", 3, r"\b(support(ed|s)?|back(ed|s)|ally|allied with|stand(s)? with)\b", r"(دعم|يدعم|تدعم|حليف|تضامن)"),
    ("MET_WITH", 4, r"\b(met|meets|meeting with|held talks|hosted|receiv(ed|es) .{0,30}(minister|president|envoy|delegation)|visit(ed|s))\b", r"(التقى|التقت|استقبل|استقبلت|اجتمع|اجتماع|لقاء|زار|زيارة)"),
    ("NEGOTIATED_WITH", 4, r"\b(negotiat(ed|es|ions?|ing)|(held|hold|holding|resum\w+|direct|indirect) talks|talks with)\b", r"(مفاوضات|محادثات|تفاوض|حوار مع)"),
    ("MEDIATED", 5, r"\b(mediat(ed|es|ion|or|ing)|broker(ed|ing)?)\b", r"(وساطة|توسط|وسيط)"),
    ("AGREEMENT_WITH", 6, r"\b(sign(ed|s)? (an? )?(agreement|deal|accord|pact|memorandum)|reach(ed)? (an? )?(agreement|deal)|agreed to)\b", r"(وقع|وقعت|اتفاق|اتفاقية|مذكرة تفاهم)"),
]
COMPILED = [(t, s, re.compile(en, re.I), re.compile(ar)) for t, s, en, ar in RELATIONS]
SCORES = {t: s for t, s, _, _ in RELATIONS}
SCORES["CO_MENTIONED"] = 0
SCORES["ALIGNED_WITH"] = 3

ATTRIBUTION_EN = re.compile(
    r"\b(said|says|told|stated|states|announced|claimed|claims|reported|alleged|alleges|warned|denied|denies|confirmed|confirms|added|insisted|asserted|declared|according to|wrote|tweeted|posted)\b",
    re.I,
)
ATTRIBUTION_AR = re.compile(r"(قال|قالت|يقول|تقول|أعلن|أعلنت|أكد|أكدت|ذكر|ذكرت|أفاد|أفادت|وفقا ل|وفقاً ل|بحسب|حسب|صرح|صرّح|زعم|زعمت|نفى|نفت|أضاف|أضافت|أوضح|أوضحت|كشف|كشفت)")
ACCORDING_TO = re.compile(r"(?:according to|citing|بحسب|وفقا ل|وفقاً ل|حسب)\s+((?:the\s+)?[\w\u0600-\u06FF'’.\- ]{3,60}?)(?:[,،.;]|\s+(?:said|which|who|that|on|in)\b|$)", re.I)

# Framing / narrative lexicon for the Influence-Operations agent (EN/AR)
FRAMES = {
    "aggression_threat": r"\b(aggression|provocation|hostile|threat|menace|reckless)\b|عدوان|استفزاز|عدائي|تهديد|متهور",
    "terrorism_security": r"\b(terror\w*|militant|extremis\w*|proxy|proxies)\b|إرهاب|إرهابي|ميليشيا|متطرف|وكلاء",
    "resistance_sovereignty": r"\b(resistance|sovereignty|self-defen[cs]e|legitimate right)\b|مقاومة|سيادة|دفاع عن النفس|حق مشروع",
    "diplomacy_deescalation": r"\b(diplomac\w*|dialogue|restraint|de-?escalat\w*|negotiat\w*|peace)\b|دبلوماسي|حوار|ضبط النفس|التهدئة|مفاوضات|سلام",
    "economic_energy": r"\b(oil|energy|crude|sanctions|markets?|shipping|tankers?|prices?)\b|نفط|طاقة|عقوبات|أسواق|ملاحة|ناقلات|أسعار",
    "humanitarian": r"\b(civilians?|humanitarian|casualties|killed|displaced|aid)\b|مدنيين|إنساني|ضحايا|قتلى|نازحين|مساعدات",
    "nuclear": r"\b(nuclear|enrichment|uranium|centrifuge\w*|IAEA)\b|نووي|تخصيب|يورانيوم|الطاقة الذرية",
}
FRAMES_RX = {k: re.compile(v, re.I) for k, v in FRAMES.items()}

ESCALATION_RX = re.compile(r"\b(strike|attack|retaliat\w*|escalat\w*|war|missile|drone|troops|mobiliz\w*|threat\w*|warn\w*|seiz\w*|bomb\w*)\b|تصعيد|هجوم|ضربة|حرب|صاروخ|مسيرة|رد انتقامي|تهديد", re.I)
DEESCALATION_RX = re.compile(r"\b(talks|negotiat\w*|restraint|de-?escalat\w*|ceasefire|truce|diplomac\w*|agreement|mediat\w*|dialogue|delay\w*|hold off|pause)\b|مفاوضات|محادثات|ضبط النفس|التهدئة|خفض التصعيد|هدنة|وساطة|حوار|اتفاق", re.I)


MODALITY_RX = re.compile(r"\b(would|could|may|might|if|plan(s|ned|ning)? to|planning|consider(s|ing|ed)?|threaten(s|ed|ing)? to|vow(s|ed)? to|ready to|prepar(ing|es|ed) to|possible|potential|will)\b|قد |سوف|إذا|إن تم|يعتزم|تعتزم|تخطط|يخطط|يدرس|تدرس|محتمل", re.I)


def is_hypothetical(sentence: str, cue_pos: int) -> bool:
    """True if a future/conditional/planning cue precedes the relation cue — the action is
    reported as possible, planned or threatened, not as having happened."""
    return bool(MODALITY_RX.search(sentence[:cue_pos + 1]))


def match_relations(sentence: str) -> list[tuple[str, int, int]]:
    """Return [(rel_type, score, char_pos)] for lexicon hits in the sentence."""
    hits = []
    for t, s, en, ar in COMPILED:
        for rx in (en, ar):
            m = rx.search(sentence)
            if m:
                hits.append((t, s, m.start()))
                break
    return hits
