"""ANALYTIC BASELINE — static background assessments of commonly cited strategic interests.

These are analyst-maintained background judgments, NOT facts derived from the sources
collected in an investigation. Reports label them "Analytic baseline (static, not sourced)".
Edit freely to reflect your own analytic line.
"""
BASELINES = {
    "United States": {"en": ["Freedom of navigation and energy-flow stability in the Gulf", "Preventing an Iranian nuclear weapon", "Security of partners and forward-deployed forces", "Limiting Chinese/Russian regional influence"],
                      "ar": ["حرية الملاحة واستقرار تدفقات الطاقة في الخليج", "منع امتلاك إيران سلاحاً نووياً", "أمن الشركاء والقوات المنتشرة", "الحد من النفوذ الصيني والروسي"]},
    "Iran": {"en": ["Regime security and survival", "Sanctions relief and economic access", "Deterrence through missiles, drones and partner networks", "Preserving nuclear latency/leverage"],
             "ar": ["أمن النظام وبقاؤه", "رفع العقوبات والانفتاح الاقتصادي", "الردع عبر الصواريخ والمسيّرات وشبكة الحلفاء", "الحفاظ على ورقة البرنامج النووي"]},
    "Saudi Arabia": {"en": ["Territorial and energy-infrastructure security", "Economic transformation (Vision 2030) requiring regional stability", "Containing Houthi threats", "Balancing US security ties with diversified partnerships"],
                     "ar": ["أمن الأراضي والبنية التحتية للطاقة", "التحول الاقتصادي (رؤية 2030) الذي يتطلب استقراراً إقليمياً", "احتواء تهديد الحوثيين", "الموازنة بين الشراكة الأمنية مع واشنطن وتنويع الشراكات"]},
    "Israel": {"en": ["Preventing Iranian nuclear capability", "Degrading Iran-aligned armed groups", "Regional normalisation", "Freedom of military action"],
               "ar": ["منع القدرة النووية الإيرانية", "إضعاف الجماعات المسلحة المتحالفة مع إيران", "التطبيع الإقليمي", "حرية العمل العسكري"]},
    "United Arab Emirates": {"en": ["Economic hub security and trade flows", "Countering political Islamist movements", "Diversified great-power partnerships"],
                             "ar": ["أمن المركز الاقتصادي وتدفقات التجارة", "مواجهة حركات الإسلام السياسي", "تنويع الشراكات مع القوى الكبرى"]},
    "Qatar": {"en": ["Mediation role as a source of diplomatic leverage", "LNG export security", "Hedging between regional poles"],
              "ar": ["دور الوساطة كمصدر للنفوذ الدبلوماسي", "أمن صادرات الغاز المسال", "التوازن بين الأقطاب الإقليمية"]},
    "Oman": {"en": ["Neutral facilitator/mediator role", "Strait of Hormuz stability"], "ar": ["دور الوسيط المحايد", "استقرار مضيق هرمز"]},
    "China": {"en": ["Energy import security", "Commercial access across Gulf states and Iran", "Avoiding entanglement while expanding influence"],
              "ar": ["أمن واردات الطاقة", "الوصول التجاري إلى دول الخليج وإيران", "تجنب التورط مع توسيع النفوذ"]},
    "Russia": {"en": ["Diluting US influence", "Arms and energy cooperation (incl. OPEC+)", "Partnership with Iran"],
               "ar": ["إضعاف النفوذ الأمريكي", "التعاون في السلاح والطاقة (بما في ذلك أوبك+)", "الشراكة مع إيران"]},
    "Houthis": {"en": ["Regime consolidation in northern Yemen", "Leverage via Red Sea/Bab el-Mandeb threats", "Alignment with Iran-led axis"],
                "ar": ["تعزيز السيطرة في شمال اليمن", "النفوذ عبر تهديد البحر الأحمر وباب المندب", "الاصطفاف مع المحور الذي تقوده إيران"]},
    "Hezbollah": {"en": ["Organisational survival and deterrence vis-à-vis Israel", "Domestic political position in Lebanon"],
                  "ar": ["البقاء التنظيمي والردع تجاه إسرائيل", "الموقع السياسي الداخلي في لبنان"]},
    "Turkey": {"en": ["Regional mediation and influence", "Border security (Syria/Iraq)", "Trade and energy transit role"],
               "ar": ["الوساطة والنفوذ الإقليمي", "أمن الحدود (سوريا/العراق)", "دور العبور التجاري والطاقة"]},
}
