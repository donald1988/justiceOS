"""Seeds legal systems, languages and countries.

Launch status is a product/compliance decision, deliberately conservative:
- AVAILABLE: only the US (the one validated legal pack, per docs/legal-packs.md).
- BETA: countries whose primary language the web app already ships (en/fr/es), so a firm can
  run its practice there today; jurisdiction-specific rules/deadlines/templates are flagged as
  not validated.
- WAITLIST: everything else — accounts allowed, workspaces blocked, demand is recorded.
Operators change these in the Django admin; no deploy needed.
"""

from django.db import migrations

LEGAL_SYSTEMS = [
    (
        "COMMON_LAW",
        "Common law",
        "Precedent-based system derived from English law.",
        {"fr": "Common law", "es": "Derecho anglosajón (common law)"},
    ),
    (
        "CIVIL_LAW",
        "Civil law",
        "Codified system derived from Roman and Napoleonic law.",
        {"fr": "Droit civil", "es": "Derecho civil"},
    ),
    (
        "MIXED",
        "Mixed / bijural",
        "Combines two or more traditions (e.g. common and civil law, or customary/religious law).",
        {"fr": "Système mixte / bijuridique", "es": "Sistema mixto"},
    ),
    (
        "ISLAMIC",
        "Islamic law",
        "Legal system primarily based on Sharia.",
        {"fr": "Droit musulman", "es": "Derecho islámico"},
    ),
    (
        "CUSTOMARY",
        "Customary law",
        "Primarily based on customary practice.",
        {"fr": "Droit coutumier", "es": "Derecho consuetudinario"},
    ),
]

# (code, english name, native name, direction, ui_available, sort_order)
LANGUAGES = [
    ("en", "English", "English", "ltr", True, 1),
    ("fr", "French", "Français", "ltr", True, 2),
    ("es", "Spanish", "Español", "ltr", True, 3),
    ("pt", "Portuguese", "Português", "ltr", False, 4),
    ("ar", "Arabic", "العربية", "rtl", False, 5),
    ("de", "German", "Deutsch", "ltr", False, 6),
    ("it", "Italian", "Italiano", "ltr", False, 7),
    ("nl", "Dutch", "Nederlands", "ltr", False, 8),
    ("sw", "Swahili", "Kiswahili", "ltr", False, 9),
    ("zh", "Chinese", "中文", "ltr", False, 10),
    ("hi", "Hindi", "हिन्दी", "ltr", False, 11),
    ("ja", "Japanese", "日本語", "ltr", False, 12),
    ("ko", "Korean", "한국어", "ltr", False, 13),
    ("tr", "Turkish", "Türkçe", "ltr", False, 14),
    ("pl", "Polish", "Polski", "ltr", False, 15),
    ("he", "Hebrew", "עברית", "rtl", False, 16),
    ("ur", "Urdu", "اردو", "rtl", False, 17),
    ("id", "Indonesian", "Bahasa Indonesia", "ltr", False, 18),
    ("ms", "Malay", "Bahasa Melayu", "ltr", False, 19),
    ("fil", "Filipino", "Filipino", "ltr", False, 20),
    ("vi", "Vietnamese", "Tiếng Việt", "ltr", False, 21),
    ("el", "Greek", "Ελληνικά", "ltr", False, 22),
    ("ro", "Romanian", "Română", "ltr", False, 23),
    ("sv", "Swedish", "Svenska", "ltr", False, 24),
    ("af", "Afrikaans", "Afrikaans", "ltr", False, 25),
    ("zu", "Zulu", "isiZulu", "ltr", False, 26),
    ("am", "Amharic", "አማርኛ", "ltr", False, 27),
    ("rw", "Kinyarwanda", "Ikinyarwanda", "ltr", False, 28),
    ("mg", "Malagasy", "Malagasy", "ltr", False, 29),
    ("wo", "Wolof", "Wolof", "ltr", False, 30),
    ("ln", "Lingala", "Lingála", "ltr", False, 31),
    ("ht", "Haitian Creole", "Kreyòl ayisyen", "ltr", False, 32),
    ("ga", "Irish", "Gaeilge", "ltr", False, 33),
    ("cy", "Welsh", "Cymraeg", "ltr", False, 34),
    ("lb", "Luxembourgish", "Lëtzebuergesch", "ltr", False, 35),
]

A, B, W = "AVAILABLE", "BETA", "WAITLIST"
OHADA_UEMOA_ECOWAS = ["OHADA", "UEMOA", "ECOWAS"]

# (code, english, native, region, legal_system, languages (default first), currency, calling,
#  timezone, status, supranational, professional_title, bar_authority)
COUNTRIES = [
    # --- Americas
    ("US", "United States", "United States", "AMERICAS", "COMMON_LAW", ["en"], "USD", "+1",
     "America/New_York", A, [], "Attorney", "State bar associations"),
    ("CA", "Canada", "Canada", "AMERICAS", "MIXED", ["en", "fr"], "CAD", "+1",
     "America/Toronto", B, [], "Lawyer / Avocat", "Provincial law societies; Barreau du Québec"),
    ("MX", "Mexico", "México", "AMERICAS", "CIVIL_LAW", ["es"], "MXN", "+52",
     "America/Mexico_City", B, [], "Abogado", "Cédula profesional (SEP)"),
    ("BR", "Brazil", "Brasil", "AMERICAS", "CIVIL_LAW", ["pt"], "BRL", "+55",
     "America/Sao_Paulo", W, [], "Advogado", "Ordem dos Advogados do Brasil (OAB)"),
    ("AR", "Argentina", "Argentina", "AMERICAS", "CIVIL_LAW", ["es"], "ARS", "+54",
     "America/Argentina/Buenos_Aires", W, [], "Abogado", "Colegios de Abogados"),
    ("CO", "Colombia", "Colombia", "AMERICAS", "CIVIL_LAW", ["es"], "COP", "+57",
     "America/Bogota", W, [], "Abogado", "Consejo Superior de la Judicatura"),
    ("CL", "Chile", "Chile", "AMERICAS", "CIVIL_LAW", ["es"], "CLP", "+56",
     "America/Santiago", W, [], "Abogado", "Corte Suprema de Chile"),
    ("PE", "Peru", "Perú", "AMERICAS", "CIVIL_LAW", ["es"], "PEN", "+51",
     "America/Lima", W, [], "Abogado", "Colegios de Abogados"),
    ("DO", "Dominican Republic", "República Dominicana", "AMERICAS", "CIVIL_LAW", ["es"], "DOP",
     "+1", "America/Santo_Domingo", W, [], "Abogado", "Colegio de Abogados"),
    ("HT", "Haiti", "Haïti", "AMERICAS", "CIVIL_LAW", ["fr", "ht"], "HTG", "+509",
     "America/Port-au-Prince", W, [], "Avocat", "Barreaux de la République d'Haïti"),
    ("JM", "Jamaica", "Jamaica", "AMERICAS", "COMMON_LAW", ["en"], "JMD", "+1",
     "America/Jamaica", W, [], "Attorney-at-law", "General Legal Council"),
    # --- Europe
    ("GB", "United Kingdom", "United Kingdom", "EUROPE", "COMMON_LAW", ["en", "cy"], "GBP",
     "+44", "Europe/London", B, [], "Solicitor / Barrister",
     "SRA & Bar Standards Board (E&W); Law Society of Scotland; Law Society of NI"),
    ("IE", "Ireland", "Éire", "EUROPE", "COMMON_LAW", ["en", "ga"], "EUR", "+353",
     "Europe/Dublin", B, ["EU"], "Solicitor / Barrister", "Law Society of Ireland; Bar of Ireland"),
    ("FR", "France", "France", "EUROPE", "CIVIL_LAW", ["fr"], "EUR", "+33",
     "Europe/Paris", B, ["EU"], "Avocat", "Conseil National des Barreaux"),
    ("BE", "Belgium", "Belgique / België", "EUROPE", "CIVIL_LAW", ["fr", "nl", "de"], "EUR",
     "+32", "Europe/Brussels", B, ["EU"], "Avocat / Advocaat",
     "Avocats.be; Orde van Vlaamse Balies"),
    ("LU", "Luxembourg", "Luxembourg", "EUROPE", "CIVIL_LAW", ["fr", "lb", "de"], "EUR", "+352",
     "Europe/Luxembourg", B, ["EU"], "Avocat", "Barreau de Luxembourg"),
    ("CH", "Switzerland", "Schweiz / Suisse / Svizzera", "EUROPE", "CIVIL_LAW",
     ["de", "fr", "it"], "CHF", "+41", "Europe/Zurich", B, [], "Rechtsanwalt / Avocat",
     "Cantonal bar supervisory authorities; Swiss Bar Association"),
    ("ES", "Spain", "España", "EUROPE", "CIVIL_LAW", ["es"], "EUR", "+34",
     "Europe/Madrid", B, ["EU"], "Abogado", "Consejo General de la Abogacía Española"),
    ("DE", "Germany", "Deutschland", "EUROPE", "CIVIL_LAW", ["de"], "EUR", "+49",
     "Europe/Berlin", W, ["EU"], "Rechtsanwalt", "Bundesrechtsanwaltskammer"),
    ("PT", "Portugal", "Portugal", "EUROPE", "CIVIL_LAW", ["pt"], "EUR", "+351",
     "Europe/Lisbon", W, ["EU"], "Advogado", "Ordem dos Advogados"),
    ("IT", "Italy", "Italia", "EUROPE", "CIVIL_LAW", ["it"], "EUR", "+39",
     "Europe/Rome", W, ["EU"], "Avvocato", "Consiglio Nazionale Forense"),
    ("NL", "Netherlands", "Nederland", "EUROPE", "CIVIL_LAW", ["nl"], "EUR", "+31",
     "Europe/Amsterdam", W, ["EU"], "Advocaat", "Nederlandse orde van advocaten"),
    ("PL", "Poland", "Polska", "EUROPE", "CIVIL_LAW", ["pl"], "PLN", "+48",
     "Europe/Warsaw", W, ["EU"], "Adwokat / Radca prawny", "Naczelna Rada Adwokacka"),
    ("SE", "Sweden", "Sverige", "EUROPE", "CIVIL_LAW", ["sv"], "SEK", "+46",
     "Europe/Stockholm", W, ["EU"], "Advokat", "Sveriges advokatsamfund"),
    ("GR", "Greece", "Ελλάδα", "EUROPE", "CIVIL_LAW", ["el"], "EUR", "+30",
     "Europe/Athens", W, ["EU"], "Dikigoros", "Bar associations"),
    ("RO", "Romania", "România", "EUROPE", "CIVIL_LAW", ["ro"], "RON", "+40",
     "Europe/Bucharest", W, ["EU"], "Avocat", "Uniunea Națională a Barourilor din România"),
    ("TR", "Türkiye", "Türkiye", "EUROPE", "CIVIL_LAW", ["tr"], "TRY", "+90",
     "Europe/Istanbul", W, [], "Avukat", "Union of Turkish Bar Associations"),
    # --- Africa: OHADA member states
    ("CM", "Cameroon", "Cameroun", "AFRICA", "MIXED", ["fr", "en"], "XAF", "+237",
     "Africa/Douala", B, ["OHADA", "CEMAC"], "Avocat / Advocate", "Barreau du Cameroun"),
    ("SN", "Senegal", "Sénégal", "AFRICA", "CIVIL_LAW", ["fr", "wo"], "XOF", "+221",
     "Africa/Dakar", B, OHADA_UEMOA_ECOWAS, "Avocat", "Ordre des Avocats du Sénégal"),
    ("CI", "Côte d'Ivoire", "Côte d'Ivoire", "AFRICA", "CIVIL_LAW", ["fr"], "XOF", "+225",
     "Africa/Abidjan", B, OHADA_UEMOA_ECOWAS, "Avocat", "Barreau de Côte d'Ivoire"),
    ("BJ", "Benin", "Bénin", "AFRICA", "CIVIL_LAW", ["fr"], "XOF", "+229",
     "Africa/Porto-Novo", W, OHADA_UEMOA_ECOWAS, "Avocat", "Barreau du Bénin"),
    ("BF", "Burkina Faso", "Burkina Faso", "AFRICA", "CIVIL_LAW", ["fr"], "XOF", "+226",
     "Africa/Ouagadougou", W, ["OHADA", "UEMOA"], "Avocat", "Barreau du Burkina Faso"),
    ("ML", "Mali", "Mali", "AFRICA", "CIVIL_LAW", ["fr"], "XOF", "+223",
     "Africa/Bamako", W, ["OHADA", "UEMOA"], "Avocat", "Barreau du Mali"),
    ("NE", "Niger", "Niger", "AFRICA", "CIVIL_LAW", ["fr"], "XOF", "+227",
     "Africa/Niamey", W, ["OHADA", "UEMOA"], "Avocat", "Barreau du Niger"),
    ("TG", "Togo", "Togo", "AFRICA", "CIVIL_LAW", ["fr"], "XOF", "+228",
     "Africa/Lome", W, OHADA_UEMOA_ECOWAS, "Avocat", "Barreau du Togo"),
    ("GN", "Guinea", "Guinée", "AFRICA", "CIVIL_LAW", ["fr"], "GNF", "+224",
     "Africa/Conakry", W, ["OHADA", "ECOWAS"], "Avocat", "Barreau de Guinée"),
    ("GW", "Guinea-Bissau", "Guiné-Bissau", "AFRICA", "CIVIL_LAW", ["pt"], "XOF", "+245",
     "Africa/Bissau", W, OHADA_UEMOA_ECOWAS, "Advogado", "Ordem dos Advogados da Guiné-Bissau"),
    ("GA", "Gabon", "Gabon", "AFRICA", "CIVIL_LAW", ["fr"], "XAF", "+241",
     "Africa/Libreville", W, ["OHADA", "CEMAC"], "Avocat", "Barreau du Gabon"),
    ("CG", "Republic of the Congo", "République du Congo", "AFRICA", "CIVIL_LAW", ["fr", "ln"],
     "XAF", "+242", "Africa/Brazzaville", W, ["OHADA", "CEMAC"], "Avocat", "Barreaux du Congo"),
    ("CD", "DR Congo", "République démocratique du Congo", "AFRICA", "CIVIL_LAW",
     ["fr", "ln", "sw"], "CDF", "+243", "Africa/Kinshasa", W, ["OHADA"], "Avocat",
     "Ordre National des Avocats"),
    ("TD", "Chad", "Tchad", "AFRICA", "MIXED", ["fr", "ar"], "XAF", "+235",
     "Africa/Ndjamena", W, ["OHADA", "CEMAC"], "Avocat", "Barreau du Tchad"),
    ("CF", "Central African Republic", "République centrafricaine", "AFRICA", "CIVIL_LAW",
     ["fr"], "XAF", "+236", "Africa/Bangui", W, ["OHADA", "CEMAC"], "Avocat",
     "Barreau de Centrafrique"),
    ("GQ", "Equatorial Guinea", "Guinea Ecuatorial", "AFRICA", "CIVIL_LAW", ["es", "fr", "pt"],
     "XAF", "+240", "Africa/Malabo", W, ["OHADA", "CEMAC"], "Abogado",
     "Colegio de Abogados de Guinea Ecuatorial"),
    ("KM", "Comoros", "Comores", "AFRICA", "MIXED", ["fr", "ar"], "KMF", "+269",
     "Indian/Comoro", W, ["OHADA"], "Avocat", "Barreau de Moroni"),
    # --- Africa: other
    ("NG", "Nigeria", "Nigeria", "AFRICA", "MIXED", ["en"], "NGN", "+234",
     "Africa/Lagos", B, ["ECOWAS"], "Barrister and Solicitor",
     "Nigerian Bar Association; Body of Benchers"),
    ("GH", "Ghana", "Ghana", "AFRICA", "COMMON_LAW", ["en"], "GHS", "+233",
     "Africa/Accra", B, ["ECOWAS"], "Lawyer (Barrister and Solicitor)", "General Legal Council"),
    ("KE", "Kenya", "Kenya", "AFRICA", "COMMON_LAW", ["en", "sw"], "KES", "+254",
     "Africa/Nairobi", B, ["EAC"], "Advocate", "Law Society of Kenya"),
    ("ZA", "South Africa", "South Africa", "AFRICA", "MIXED", ["en", "af", "zu"], "ZAR", "+27",
     "Africa/Johannesburg", B, ["SADC"], "Attorney / Advocate", "Legal Practice Council"),
    ("UG", "Uganda", "Uganda", "AFRICA", "COMMON_LAW", ["en", "sw"], "UGX", "+256",
     "Africa/Kampala", W, ["EAC"], "Advocate", "Uganda Law Society"),
    ("TZ", "Tanzania", "Tanzania", "AFRICA", "COMMON_LAW", ["sw", "en"], "TZS", "+255",
     "Africa/Dar_es_Salaam", W, ["EAC", "SADC"], "Advocate", "Tanganyika Law Society"),
    ("RW", "Rwanda", "Rwanda", "AFRICA", "MIXED", ["rw", "en", "fr", "sw"], "RWF", "+250",
     "Africa/Kigali", W, ["EAC"], "Advocate / Avocat", "Rwanda Bar Association"),
    ("ET", "Ethiopia", "ኢትዮጵያ", "AFRICA", "CIVIL_LAW", ["am"], "ETB", "+251",
     "Africa/Addis_Ababa", W, [], "Advocate", "Federal advocates licensing"),
    ("MA", "Morocco", "المغرب / Maroc", "AFRICA", "MIXED", ["ar", "fr"], "MAD", "+212",
     "Africa/Casablanca", W, [], "Avocat", "Barreaux du Maroc"),
    ("TN", "Tunisia", "تونس / Tunisie", "AFRICA", "CIVIL_LAW", ["ar", "fr"], "TND", "+216",
     "Africa/Tunis", W, [], "Avocat", "Ordre National des Avocats de Tunisie"),
    ("DZ", "Algeria", "الجزائر / Algérie", "AFRICA", "CIVIL_LAW", ["ar", "fr"], "DZD", "+213",
     "Africa/Algiers", W, [], "Avocat", "Union Nationale des Ordres des Avocats"),
    ("EG", "Egypt", "مصر", "AFRICA", "MIXED", ["ar"], "EGP", "+20",
     "Africa/Cairo", W, [], "Lawyer (Muhami)", "Egyptian Bar Association"),
    ("MG", "Madagascar", "Madagasikara", "AFRICA", "CIVIL_LAW", ["fr", "mg"], "MGA", "+261",
     "Indian/Antananarivo", W, ["SADC"], "Avocat", "Ordre des Avocats de Madagascar"),
    ("MU", "Mauritius", "Maurice", "AFRICA", "MIXED", ["en", "fr"], "MUR", "+230",
     "Indian/Mauritius", W, ["SADC"], "Barrister / Attorney", "Mauritius Bar Council"),
    # --- Middle East
    ("AE", "United Arab Emirates", "الإمارات", "MIDDLE_EAST", "MIXED", ["ar", "en"], "AED",
     "+971", "Asia/Dubai", W, [], "Advocate", "Ministry of Justice"),
    ("SA", "Saudi Arabia", "السعودية", "MIDDLE_EAST", "ISLAMIC", ["ar"], "SAR", "+966",
     "Asia/Riyadh", W, [], "Lawyer", "Saudi Bar Association"),
    ("IL", "Israel", "ישראל", "MIDDLE_EAST", "MIXED", ["he", "ar"], "ILS", "+972",
     "Asia/Jerusalem", W, [], "Advocate", "Israel Bar Association"),
    # --- Asia-Pacific
    ("AU", "Australia", "Australia", "ASIA_PACIFIC", "COMMON_LAW", ["en"], "AUD", "+61",
     "Australia/Sydney", B, [], "Solicitor / Barrister", "State and territory law societies"),
    ("NZ", "New Zealand", "Aotearoa", "ASIA_PACIFIC", "COMMON_LAW", ["en"], "NZD", "+64",
     "Pacific/Auckland", B, [], "Barrister and Solicitor", "New Zealand Law Society"),
    ("IN", "India", "भारत", "ASIA_PACIFIC", "COMMON_LAW", ["en", "hi"], "INR", "+91",
     "Asia/Kolkata", W, [], "Advocate", "Bar Council of India"),
    ("PK", "Pakistan", "پاکستان", "ASIA_PACIFIC", "MIXED", ["en", "ur"], "PKR", "+92",
     "Asia/Karachi", W, [], "Advocate", "Pakistan Bar Council"),
    ("SG", "Singapore", "Singapore", "ASIA_PACIFIC", "COMMON_LAW", ["en", "ms", "zh"], "SGD",
     "+65", "Asia/Singapore", W, [], "Advocate and Solicitor", "Law Society of Singapore"),
    ("HK", "Hong Kong", "香港", "ASIA_PACIFIC", "COMMON_LAW", ["en", "zh"], "HKD", "+852",
     "Asia/Hong_Kong", W, [], "Solicitor / Barrister",
     "Law Society of Hong Kong; Hong Kong Bar Association"),
    ("MY", "Malaysia", "Malaysia", "ASIA_PACIFIC", "MIXED", ["ms", "en"], "MYR", "+60",
     "Asia/Kuala_Lumpur", W, [], "Advocate and Solicitor", "Malaysian Bar"),
    ("PH", "Philippines", "Pilipinas", "ASIA_PACIFIC", "MIXED", ["fil", "en"], "PHP", "+63",
     "Asia/Manila", W, [], "Attorney", "Integrated Bar of the Philippines"),
    ("ID", "Indonesia", "Indonesia", "ASIA_PACIFIC", "CIVIL_LAW", ["id"], "IDR", "+62",
     "Asia/Jakarta", W, [], "Advokat", "PERADI"),
    ("VN", "Vietnam", "Việt Nam", "ASIA_PACIFIC", "CIVIL_LAW", ["vi"], "VND", "+84",
     "Asia/Ho_Chi_Minh", W, [], "Luật sư", "Vietnam Bar Federation"),
    ("CN", "China", "中国", "ASIA_PACIFIC", "CIVIL_LAW", ["zh"], "CNY", "+86",
     "Asia/Shanghai", W, [], "Lüshi", "All China Lawyers Association"),
    ("JP", "Japan", "日本", "ASIA_PACIFIC", "CIVIL_LAW", ["ja"], "JPY", "+81",
     "Asia/Tokyo", W, [], "Bengoshi", "Japan Federation of Bar Associations"),
    ("KR", "South Korea", "대한민국", "ASIA_PACIFIC", "CIVIL_LAW", ["ko"], "KRW", "+82",
     "Asia/Seoul", W, [], "Byeonhosa", "Korean Bar Association"),
]


def seed(apps, schema_editor):
    LegalSystem = apps.get_model("jurisdictions", "LegalSystem")
    Language = apps.get_model("jurisdictions", "Language")
    Country = apps.get_model("jurisdictions", "Country")
    Jurisdiction = apps.get_model("jurisdictions", "Jurisdiction")

    systems = {}
    for code, name, description, translations in LEGAL_SYSTEMS:
        systems[code], _ = LegalSystem.objects.update_or_create(
            code=code,
            defaults={"display_name": name, "description": description, "translations": translations},
        )

    for code, english, native, direction, ui_available, sort_order in LANGUAGES:
        Language.objects.update_or_create(
            code=code,
            defaults={
                "english_name": english,
                "native_name": native,
                "direction": direction,
                "is_ui_available": ui_available,
                "sort_order": sort_order,
            },
        )

    for sort_order, row in enumerate(COUNTRIES):
        (code, english, native, region, system, languages, currency, calling, tz, status,
         bodies, title, bar) = row
        country, _ = Country.objects.update_or_create(
            code=code,
            defaults={
                "english_name": english,
                "native_name": native,
                "region": region,
                "legal_system": systems[system],
                "default_language_id": languages[0],
                "currency_code": currency,
                "calling_code": calling,
                "default_timezone": tz,
                "data_region": "US",
                "launch_status": status,
                "supranational_bodies": bodies,
                "professional_title": title,
                "bar_authority": bar,
                "sort_order": 0 if code == "US" else 10 + sort_order,
            },
        )
        country.official_languages.set(languages)

        # One national jurisdiction per country so matters/profiles can reference it.
        Jurisdiction.objects.update_or_create(
            code=code,
            defaults={
                "display_name": english,
                "country": country,
                "level": "NATIONAL",
                "parent": None,
            },
        )

    # Attach the pre-existing US hierarchy to the US country.
    Jurisdiction.objects.filter(code="US-FED").update(country_id="US", level="FEDERAL")
    Jurisdiction.objects.filter(code__startswith="US-").exclude(code="US-FED").update(
        country_id="US", level="STATE"
    )


def unseed(apps, schema_editor):
    Jurisdiction = apps.get_model("jurisdictions", "Jurisdiction")
    Country = apps.get_model("jurisdictions", "Country")
    Jurisdiction.objects.filter(country__isnull=False).exclude(code__startswith="US").delete()
    Jurisdiction.objects.update(country=None)
    Country.objects.all().delete()
    apps.get_model("jurisdictions", "Language").objects.all().delete()
    apps.get_model("jurisdictions", "LegalSystem").objects.all().delete()


class Migration(migrations.Migration):
    dependencies = [("jurisdictions", "0004_world_reference_models")]

    operations = [migrations.RunPython(seed, unseed)]
