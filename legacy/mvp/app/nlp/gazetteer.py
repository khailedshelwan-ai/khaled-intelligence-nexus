"""Curated gazetteer of geopolitical actors (EN/AR aliases).

Deliberately contains only names, aliases, types and coordinates — NO role/title
claims (e.g. "X is foreign minister"), because such facts change and must come from
collected evidence, not from a static list. Extend freely; entries are data, not code.
Coordinates are approximate country centroids / city locations for map display only.
"""
from __future__ import annotations

# (canonical, type, iso2, lat, lon, [aliases incl. demonyms & Arabic])
COUNTRIES = [
    ("United States", "country", "US", 39.8, -98.6, ["US", "U.S.", "USA", "U.S.A.", "America", "American", "Americans", "Washington", "United States of America", "الولايات المتحدة", "أمريكا", "أميركا", "الأمريكية", "الأميركية", "واشنطن"]),
    ("Iran", "country", "IR", 32.4, 53.7, ["Iranian", "Iranians", "Islamic Republic", "Islamic Republic of Iran", "Tehran", "إيران", "الإيرانية", "الإيراني", "طهران"]),
    ("Saudi Arabia", "country", "SA", 23.9, 45.1, ["Saudi", "Saudis", "Kingdom of Saudi Arabia", "KSA", "Riyadh", "السعودية", "المملكة العربية السعودية", "السعودي", "الرياض"]),
    ("Israel", "country", "IL", 31.0, 34.9, ["Israeli", "Israelis", "إسرائيل", "الإسرائيلي", "الإسرائيلية"]),
    ("United Arab Emirates", "country", "AE", 23.4, 53.8, ["UAE", "U.A.E.", "Emirati", "Emiratis", "Abu Dhabi", "الإمارات", "الإمارات العربية المتحدة", "الإماراتي", "أبوظبي", "أبو ظبي"]),
    ("Qatar", "country", "QA", 25.3, 51.2, ["Qatari", "Doha", "قطر", "القطري", "الدوحة"]),
    ("Oman", "country", "OM", 21.5, 55.9, ["Omani", "Muscat", "سلطنة عمان", "عمان العمانية", "مسقط"]),
    ("Kuwait", "country", "KW", 29.3, 47.5, ["Kuwaiti", "الكويت", "الكويتي"]),
    ("Bahrain", "country", "BH", 26.0, 50.6, ["Bahraini", "Manama", "البحرين", "البحريني", "المنامة"]),
    ("Iraq", "country", "IQ", 33.2, 43.7, ["Iraqi", "Iraqis", "Baghdad", "العراق", "العراقي", "العراقية", "بغداد"]),
    ("Syria", "country", "SY", 34.8, 39.0, ["Syrian", "Syrians", "Damascus", "سوريا", "سورية", "السوري", "دمشق"]),
    ("Lebanon", "country", "LB", 33.9, 35.9, ["Lebanese", "Beirut", "لبنان", "اللبناني", "بيروت"]),
    ("Jordan", "country", "JO", 31.2, 36.5, ["Jordanian", "Amman", "الأردن", "الأردني", "عمّان"]),
    ("Egypt", "country", "EG", 26.8, 30.8, ["Egyptian", "Egyptians", "Cairo", "مصر", "المصري", "المصرية", "القاهرة"]),
    ("Yemen", "country", "YE", 15.6, 48.5, ["Yemeni", "Sanaa", "Sana'a", "Aden", "اليمن", "اليمني", "صنعاء", "عدن"]),
    ("Turkey", "country", "TR", 39.0, 35.2, ["Turkish", "Türkiye", "Turkiye", "Ankara", "تركيا", "التركي", "أنقرة"]),
    ("Palestine", "country", "PS", 31.9, 35.2, ["Palestinian", "Palestinians", "West Bank", "فلسطين", "الفلسطيني", "الفلسطينية", "الضفة الغربية"]),
    ("Gaza", "location", "PS", 31.4, 34.4, ["Gaza Strip", "غزة", "قطاع غزة"]),
    ("Russia", "country", "RU", 61.5, 105.3, ["Russian", "Russians", "Moscow", "Kremlin", "روسيا", "الروسي", "الروسية", "موسكو", "الكرملين"]),
    ("China", "country", "CN", 35.9, 104.2, ["Chinese", "Beijing", "PRC", "People's Republic of China", "الصين", "الصيني", "الصينية", "بكين"]),
    ("United Kingdom", "country", "GB", 55.4, -3.4, ["UK", "U.K.", "Britain", "British", "London", "المملكة المتحدة", "بريطانيا", "البريطاني", "لندن"]),
    ("France", "country", "FR", 46.2, 2.2, ["French", "Paris", "فرنسا", "الفرنسي", "باريس"]),
    ("Germany", "country", "DE", 51.2, 10.4, ["German", "Berlin", "ألمانيا", "الألماني", "برلين"]),
    ("Pakistan", "country", "PK", 30.4, 69.3, ["Pakistani", "Islamabad", "باكستان", "الباكستاني"]),
    ("India", "country", "IN", 20.6, 79.0, ["Indian", "New Delhi", "الهند", "الهندي"]),
    ("Afghanistan", "country", "AF", 33.9, 67.7, ["Afghan", "Kabul", "أفغانستان"]),
    ("Libya", "country", "LY", 26.3, 17.2, ["Libyan", "Tripoli", "ليبيا", "الليبي"]),
    ("Sudan", "country", "SD", 12.9, 30.2, ["Sudanese", "Khartoum", "السودان", "السوداني"]),
    ("Ukraine", "country", "UA", 48.4, 31.2, ["Ukrainian", "Kyiv", "Kiev", "أوكرانيا", "الأوكراني"]),
    ("Japan", "country", "JP", 36.2, 138.3, ["Japanese", "Tokyo", "اليابان"]),
    ("South Korea", "country", "KR", 35.9, 127.8, ["Seoul", "كوريا الجنوبية"]),
    ("North Korea", "country", "KP", 40.3, 127.5, ["Pyongyang", "DPRK", "كوريا الشمالية"]),
]

LOCATIONS = [
    ("Strait of Hormuz", "location", None, 26.6, 56.3, ["Hormuz", "مضيق هرمز", "هرمز"]),
    ("Red Sea", "location", None, 20.3, 38.5, ["البحر الأحمر"]),
    ("Persian Gulf", "location", None, 26.9, 51.5, ["Arabian Gulf", "the Gulf", "الخليج العربي", "الخليج الفارسي"]),
    ("Bab el-Mandeb", "location", None, 12.6, 43.4, ["Bab al-Mandab", "باب المندب"]),
    ("Gulf of Oman", "location", None, 24.5, 58.5, ["خليج عمان"]),
    ("Jerusalem", "location", None, 31.77, 35.21, ["القدس"]),
    ("Tel Aviv", "location", "IL", 32.08, 34.78, ["تل أبيب"]),
    ("Dubai", "location", "AE", 25.2, 55.27, ["دبي"]),
    ("Jeddah", "location", "SA", 21.5, 39.2, ["جدة"]),
    ("Fordow", "location", "IR", 34.88, 50.99, ["فوردو"]),
    ("Natanz", "location", "IR", 33.72, 51.73, ["نطنز"]),
    ("Isfahan", "location", "IR", 32.65, 51.67, ["أصفهان"]),
    ("Kharg Island", "location", "IR", 29.25, 50.32, ["جزيرة خرج"]),
]

ORGS = [
    ("Islamic Revolutionary Guard Corps", "military", "IR", ["IRGC", "Revolutionary Guards", "Revolutionary Guard", "الحرس الثوري", "الحرس الثوري الإيراني"]),
    ("Hezbollah", "armed_group", "LB", ["Hizbollah", "Hizballah", "حزب الله"]),
    ("Hamas", "armed_group", "PS", ["حماس", "حركة حماس"]),
    ("Houthis", "armed_group", "YE", ["Houthi", "Ansar Allah", "Ansarallah", "الحوثيون", "الحوثي", "الحوثيين", "أنصار الله"]),
    ("Islamic State", "armed_group", None, ["ISIS", "ISIL", "Daesh", "داعش", "تنظيم الدولة"]),
    ("Al-Qaeda", "armed_group", None, ["al Qaeda", "Al Qaeda", "القاعدة"]),
    ("United Nations", "intergovernmental", None, ["UN", "U.N.", "الأمم المتحدة"]),
    ("UN Security Council", "intergovernmental", None, ["Security Council", "UNSC", "مجلس الأمن"]),
    ("International Atomic Energy Agency", "intergovernmental", None, ["IAEA", "الوكالة الدولية للطاقة الذرية"]),
    ("OPEC", "intergovernmental", None, ["OPEC+", "أوبك", "أوبك+"]),
    ("Gulf Cooperation Council", "intergovernmental", None, ["GCC", "مجلس التعاون الخليجي", "مجلس التعاون"]),
    ("Arab League", "intergovernmental", None, ["League of Arab States", "جامعة الدول العربية", "الجامعة العربية"]),
    ("NATO", "intergovernmental", None, ["North Atlantic Treaty Organization", "حلف الناتو", "الناتو"]),
    ("European Union", "intergovernmental", None, ["EU", "E.U.", "الاتحاد الأوروبي"]),
    ("White House", "government_body", "US", ["البيت الأبيض"]),
    ("US Department of State", "government_body", "US", ["State Department", "Department of State", "الخارجية الأمريكية", "وزارة الخارجية الأمريكية"]),
    ("Pentagon", "government_body", "US", ["Department of Defense", "Defense Department", "Department of War", "البنتاغون", "البنتاجون"]),
    ("US Treasury", "government_body", "US", ["Treasury Department", "Department of the Treasury", "OFAC", "Office of Foreign Assets Control", "وزارة الخزانة الأمريكية"]),
    ("US Central Command", "military", "US", ["CENTCOM", "Central Command", "القيادة المركزية الأمريكية"]),
    ("US Congress", "government_body", "US", ["Congress", "Senate", "House of Representatives", "الكونغرس"]),
    ("Israel Defense Forces", "military", "IL", ["IDF", "Israeli military", "الجيش الإسرائيلي"]),
    ("Mossad", "government_body", "IL", ["الموساد"]),
    ("Saudi Aramco", "company", "SA", ["Aramco", "أرامكو"]),
    ("Supreme National Security Council", "government_body", "IR", ["SNSC", "المجلس الأعلى للأمن القومي"]),
    ("Reuters", "media", None, ["رويترز"]),
    ("Associated Press", "media", None, ["AP", "أسوشيتد برس"]),
    ("Agence France-Presse", "media", None, ["AFP", "فرانس برس"]),
    ("Al Jazeera", "media", "QA", ["قناة الجزيرة"]),
    ("Al Arabiya", "media", "SA", ["قناة العربية"]),
    ("Tasnim News Agency", "media", "IR", ["Tasnim", "تسنيم"]),
    ("IRNA", "media", "IR", ["Islamic Republic News Agency", "إرنا"]),
    ("Saudi Press Agency", "media", "SA", ["SPA", "واس", "وكالة الأنباء السعودية"]),
    ("Brookings Institution", "think_tank", "US", ["Brookings"]),
    ("Center for Strategic and International Studies", "think_tank", "US", ["CSIS"]),
    ("RAND Corporation", "think_tank", "US", ["RAND"]),
    ("Carnegie Endowment for International Peace", "think_tank", "US", ["Carnegie Endowment"]),
    ("Chatham House", "think_tank", "GB", []),
    ("International Crisis Group", "think_tank", None, ["Crisis Group"]),
    ("Washington Institute for Near East Policy", "think_tank", "US", ["Washington Institute"]),
    ("Council on Foreign Relations", "think_tank", "US", ["CFR"]),
    ("Atlantic Council", "think_tank", "US", []),
    ("Foundation for Defense of Democracies", "think_tank", "US", ["FDD"]),
    ("Quincy Institute", "think_tank", "US", []),
    ("AIPAC", "lobby", "US", ["American Israel Public Affairs Committee"]),
]

# Short aliases that are ambiguous in ordinary English text: only matched case-sensitively.
CASE_SENSITIVE = {"US", "UN", "EU", "AP", "SPA", "RAND", "CFR", "FDD", "UK", "IDF", "GCC", "SNSC", "PRC", "KSA", "UAE", "AFP", "DPRK"}


def all_entries():
    for c, t, iso, lat, lon, al in COUNTRIES + LOCATIONS:
        yield {"canonical": c, "type": t, "iso": iso, "lat": lat, "lon": lon, "aliases": al}
    for c, t, iso, al in ORGS:
        yield {"canonical": c, "type": t, "iso": iso, "lat": None, "lon": None, "aliases": al}
