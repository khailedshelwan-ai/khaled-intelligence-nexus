"""Report vocabulary (EN/AR)."""
SECTIONS = {
    "en": ["Executive Summary", "Key Intelligence Findings", "Research Scope and Methodology", "Sources and Evidence",
           "Entity and Relationship Analysis", "Chronological Timeline", "Geopolitical and Strategic Context", "Key Actors and Interests",
           "Competing Hypotheses", "Information Gaps", "Strategic Assessment", "Risk Matrix", "Alternative Scenarios",
           "Indicators to Monitor", "Forecast and Confidence Assessment", "Source References and Appendices"],
    "ar": ["الملخص التنفيذي", "النتائج الاستخبارية الرئيسية", "نطاق البحث والمنهجية", "المصادر والأدلة", "تحليل الكيانات والعلاقات",
           "التسلسل الزمني", "السياق الجيوسياسي والاستراتيجي", "الفاعلون الرئيسيون ومصالحهم", "الفرضيات المتنافسة", "فجوات المعلومات",
           "التقييم الاستراتيجي", "مصفوفة المخاطر", "السيناريوهات البديلة", "مؤشرات للمراقبة", "التوقعات وتقييم الثقة", "مراجع المصادر والملاحق"],
}
LABELS = {
    "en": {"verified_fact": "VERIFIED FACT", "reported_claim": "REPORTED CLAIM", "contested": "CONTESTED", "assessment": "ASSESSMENT",
           "hypothesis": "HYPOTHESIS", "unknown": "UNKNOWN", "low": "low confidence", "moderate": "moderate confidence", "high": "high confidence"},
    "ar": {"verified_fact": "حقيقة مؤكدة", "reported_claim": "ادعاء منقول", "contested": "متنازع عليه", "assessment": "تقييم تحليلي",
           "hypothesis": "فرضية", "unknown": "غير معروف", "low": "ثقة منخفضة", "moderate": "ثقة متوسطة", "high": "ثقة عالية"},
}
T = {
    "en": {
        "title": "Strategic Intelligence Report", "query": "Investigation question", "generated": "Generated (UTC)", "classification": "Classification: UNCLASSIFIED // OPEN SOURCE",
        "auto_note": "Machine-generated from collected open sources by a rule-based multi-agent pipeline. Every factual statement cites [S#] sources listed in Section 16. Analytic judgments are labelled and are not facts.",
        "scope": "This assessment is based on {n} sources ({new} newly retrieved, {kb} historical knowledge-base records) from {orig} independent origin groups, published {d0} to {d1}.",
        "facts_head": "Corroborated facts", "claims_head": "Notable reported claims", "contested_head": "Contested claims",
        "lead_hyp": "Leading hypothesis (ACH): {h} — assessed as {lik} ({conf}).", "escalation": "Reporting trend: {d}.",
        "rt": "Principal red-team caveat: {c}", "none": "None identified in the collected material.",
        "also": "also", "indep": "independent origins", "via": "found via", "prov_retrieved": "retrieved this run", "prov_kb": "historical KB record",
        "published": "published", "retrieved": "retrieved", "grade": "grade", "origin": "origin", "unknown_date": "date unknown",
        "pub_proxy": "(publication date used as proxy)", "baseline": "Analytic baseline (static, not sourced)", "observed": "Observed in collected sources",
        "llm_head": "LLM-assisted key judgments (citations validated)",
    },
    "ar": {
        "title": "تقرير استخباري استراتيجي", "query": "سؤال التحقيق", "generated": "تاريخ الإنشاء (UTC)", "classification": "التصنيف: غير سري // مصادر مفتوحة",
        "auto_note": "تقرير مولَّد آلياً من مصادر مفتوحة جُمعت فعلياً عبر منظومة وكلاء متعددين قائمة على القواعد. كل معلومة مستندة إلى مصادر [S#] المدرجة في القسم 16. الأحكام التحليلية موسومة وليست حقائق.",
        "scope": "يستند هذا التقييم إلى {n} مصدراً ({new} جديدة و{kb} من قاعدة المعرفة التاريخية) من {orig} مجموعة منشأ مستقلة، نُشرت بين {d0} و{d1}.",
        "facts_head": "حقائق مؤكدة بمصادر مستقلة", "claims_head": "ادعاءات منقولة بارزة", "contested_head": "ادعاءات متنازع عليها",
        "lead_hyp": "الفرضية المرجحة (تحليل الفرضيات المتنافسة): {h} — تقدير: {lik} ({conf}).", "escalation": "اتجاه التغطية: {d}.",
        "rt": "أبرز تحفظ من الفريق الأحمر: {c}", "none": "لم يُرصد شيء في المواد المجمعة.",
        "also": "وأيضاً", "indep": "منشأ مستقل", "via": "عبر", "prov_retrieved": "جُمع في هذا التشغيل", "prov_kb": "سجل تاريخي من قاعدة المعرفة",
        "published": "نُشر", "retrieved": "جُمع", "grade": "درجة الموثوقية", "origin": "المنشأ", "unknown_date": "التاريخ غير معروف",
        "pub_proxy": "(تاريخ النشر كبديل)", "baseline": "خط أساس تحليلي (ثابت، غير مستند لمصادر التحقيق)", "observed": "ما رُصد في المصادر المجمعة",
        "llm_head": "أحكام رئيسية بمساعدة نموذج لغوي (تم التحقق من الاستشهادات)",
    },
}
LIKELIHOOD_AR = {"almost no chance": "شبه مستحيل", "very unlikely": "مستبعد جداً", "unlikely": "مستبعد", "roughly even chance": "احتمال متكافئ تقريباً",
                 "likely": "مرجح", "very likely": "مرجح جداً", "almost certain": "شبه مؤكد"}
