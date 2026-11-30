# ruff: noqa: E501
"""Curated launch geography: search hierarchy per country, administrative divisions and main
cities for US, Canada, France and Cameroon, plus main cities for the other demo countries.

This is a starter dataset, not a complete gazetteer: the full city list for any country is
loaded with `python manage.py import_geonames` (GeoNames, CC BY 4.0). Populations are rounded
and only used to order autocomplete results. Idempotent: existing rows are left untouched.
"""

import unicodedata

from django.db import migrations

# --- search configuration ---------------------------------------------------------------------
# country: (search_levels shown before the city, full internal division_levels)
HIERARCHY = {
    "US": (["STATE"], ["STATE"]),
    "CA": (["PROVINCE"], ["PROVINCE"]),
    "FR": (["DEPARTMENT"], ["REGION", "DEPARTMENT"]),
    "CM": ([], ["REGION", "DEPARTMENT"]),
}

# --- United States: code, name, [(city, population)] ------------------------------------------
US = [
    ("AL", "Alabama", [("Birmingham", 200000), ("Montgomery", 200000), ("Huntsville", 215000), ("Mobile", 185000)]),
    ("AK", "Alaska", [("Anchorage", 290000), ("Juneau", 32000), ("Fairbanks", 32000)]),
    ("AZ", "Arizona", [("Phoenix", 1650000), ("Tucson", 545000), ("Mesa", 505000), ("Scottsdale", 240000)]),
    ("AR", "Arkansas", [("Little Rock", 203000), ("Fayetteville", 95000)]),
    ("CA", "California", [("Los Angeles", 3820000), ("San Diego", 1380000), ("San Jose", 970000), ("San Francisco", 810000), ("Sacramento", 525000), ("Oakland", 430000)]),
    ("CO", "Colorado", [("Denver", 715000), ("Colorado Springs", 485000), ("Boulder", 105000)]),
    ("CT", "Connecticut", [("Bridgeport", 148000), ("New Haven", 135000), ("Hartford", 120000), ("Stamford", 136000)]),
    ("DE", "Delaware", [("Wilmington", 71000), ("Dover", 39000)]),
    ("DC", "District of Columbia", [("Washington", 680000)]),
    ("FL", "Florida", [("Jacksonville", 970000), ("Miami", 450000), ("Tampa", 400000), ("Orlando", 320000), ("Tallahassee", 200000)]),
    ("GA", "Georgia", [("Atlanta", 500000), ("Savannah", 148000), ("Augusta", 200000)]),
    ("HI", "Hawaii", [("Honolulu", 345000)]),
    ("ID", "Idaho", [("Boise", 237000)]),
    ("IL", "Illinois", [("Chicago", 2660000), ("Springfield", 113000), ("Naperville", 150000)]),
    ("IN", "Indiana", [("Indianapolis", 880000), ("Fort Wayne", 268000)]),
    ("IA", "Iowa", [("Des Moines", 210000), ("Cedar Rapids", 137000)]),
    ("KS", "Kansas", [("Wichita", 397000), ("Overland Park", 197000), ("Topeka", 126000)]),
    ("KY", "Kentucky", [("Louisville", 625000), ("Lexington", 320000), ("Frankfort", 28000)]),
    ("LA", "Louisiana", [("New Orleans", 365000), ("Baton Rouge", 220000), ("Shreveport", 180000)]),
    ("ME", "Maine", [("Portland", 68000), ("Augusta", 19000)]),
    ("MD", "Maryland", [("Baltimore", 570000), ("Annapolis", 40000)]),
    ("MA", "Massachusetts", [("Boston", 655000), ("Worcester", 205000), ("Springfield", 155000)]),
    ("MI", "Michigan", [("Detroit", 630000), ("Grand Rapids", 197000), ("Lansing", 112000)]),
    ("MN", "Minnesota", [("Minneapolis", 425000), ("Saint Paul", 303000)]),
    ("MS", "Mississippi", [("Jackson", 145000), ("Gulfport", 72000)]),
    ("MO", "Missouri", [("Kansas City", 510000), ("St. Louis", 290000), ("Jefferson City", 43000)]),
    ("MT", "Montana", [("Billings", 118000), ("Helena", 34000)]),
    ("NE", "Nebraska", [("Omaha", 485000), ("Lincoln", 294000)]),
    ("NV", "Nevada", [("Las Vegas", 660000), ("Reno", 270000), ("Carson City", 58000)]),
    ("NH", "New Hampshire", [("Manchester", 116000), ("Concord", 44000)]),
    ("NJ", "New Jersey", [("Newark", 305000), ("Jersey City", 290000), ("Trenton", 90000)]),
    ("NM", "New Mexico", [("Albuquerque", 560000), ("Santa Fe", 89000)]),
    ("NY", "New York", [("New York", 8260000), ("Buffalo", 275000), ("Rochester", 210000), ("Albany", 100000)]),
    ("NC", "North Carolina", [("Charlotte", 900000), ("Raleigh", 480000), ("Durham", 290000)]),
    ("ND", "North Dakota", [("Fargo", 128000), ("Bismarck", 74000)]),
    ("OH", "Ohio", [("Columbus", 910000), ("Cleveland", 365000), ("Cincinnati", 310000)]),
    ("OK", "Oklahoma", [("Oklahoma City", 700000), ("Tulsa", 412000)]),
    ("OR", "Oregon", [("Portland", 630000), ("Salem", 177000), ("Eugene", 177000)]),
    ("PA", "Pennsylvania", [("Philadelphia", 1550000), ("Pittsburgh", 300000), ("Harrisburg", 50000)]),
    ("RI", "Rhode Island", [("Providence", 190000)]),
    ("SC", "South Carolina", [("Charleston", 155000), ("Columbia", 137000)]),
    ("SD", "South Dakota", [("Sioux Falls", 200000), ("Pierre", 14000)]),
    ("TN", "Tennessee", [("Nashville", 690000), ("Memphis", 620000), ("Knoxville", 195000)]),
    ("TX", "Texas", [("Houston", 2300000), ("San Antonio", 1450000), ("Dallas", 1300000), ("Austin", 975000), ("Fort Worth", 960000), ("El Paso", 680000)]),
    ("UT", "Utah", [("Salt Lake City", 210000), ("Provo", 115000)]),
    ("VT", "Vermont", [("Burlington", 45000), ("Montpelier", 8000)]),
    ("VA", "Virginia", [("Virginia Beach", 455000), ("Richmond", 230000), ("Arlington", 235000), ("Norfolk", 235000)]),
    ("WA", "Washington", [("Seattle", 750000), ("Spokane", 230000), ("Tacoma", 220000), ("Olympia", 56000)]),
    ("WV", "West Virginia", [("Charleston", 48000), ("Huntington", 46000)]),
    ("WI", "Wisconsin", [("Milwaukee", 565000), ("Madison", 270000)]),
    ("WY", "Wyoming", [("Cheyenne", 65000), ("Casper", 59000)]),
]

# --- Canada: provinces & territories (law societies license per province) ---------------------
CA = [
    ("AB", "Alberta", "Alberta", [("Calgary", 1300000), ("Edmonton", 1010000)]),
    ("BC", "British Columbia", "Colombie-Britannique", [("Vancouver", 662000), ("Surrey", 570000), ("Victoria", 92000)]),
    ("MB", "Manitoba", "Manitoba", [("Winnipeg", 750000)]),
    ("NB", "New Brunswick", "Nouveau-Brunswick", [("Moncton", 79000), ("Saint John", 69000), ("Fredericton", 63000)]),
    ("NL", "Newfoundland and Labrador", "Terre-Neuve-et-Labrador", [("St. John's", 110000)]),
    ("NS", "Nova Scotia", "Nouvelle-Écosse", [("Halifax", 440000)]),
    ("NT", "Northwest Territories", "Territoires du Nord-Ouest", [("Yellowknife", 20000)]),
    ("NU", "Nunavut", "Nunavut", [("Iqaluit", 7400)]),
    ("ON", "Ontario", "Ontario", [("Toronto", 2790000), ("Ottawa", 1020000), ("Mississauga", 720000), ("Hamilton", 570000), ("London", 420000)]),
    ("PE", "Prince Edward Island", "Île-du-Prince-Édouard", [("Charlottetown", 39000)]),
    ("QC", "Quebec", "Québec", [("Montréal", 1760000), ("Québec", 550000), ("Laval", 440000), ("Gatineau", 290000)]),
    ("SK", "Saskatchewan", "Saskatchewan", [("Saskatoon", 270000), ("Regina", 230000)]),
    ("YT", "Yukon", "Yukon", [("Whitehorse", 28000)]),
]

# --- France: regions (INSEE) and departments --------------------------------------------------
FR_REGIONS = [
    ("ARA", "Auvergne-Rhône-Alpes"), ("BFC", "Bourgogne-Franche-Comté"), ("BRE", "Bretagne"),
    ("CVL", "Centre-Val de Loire"), ("COR", "Corse"), ("GES", "Grand Est"), ("HDF", "Hauts-de-France"),
    ("IDF", "Île-de-France"), ("NOR", "Normandie"), ("NAQ", "Nouvelle-Aquitaine"), ("OCC", "Occitanie"),
    ("PDL", "Pays de la Loire"), ("PAC", "Provence-Alpes-Côte d'Azur"), ("GUA", "Guadeloupe"),
    ("MTQ", "Martinique"), ("GUF", "Guyane"), ("LRE", "La Réunion"), ("MAY", "Mayotte"),
]
FR_DEPARTMENTS = [
    ("01", "Ain", "ARA"), ("02", "Aisne", "HDF"), ("03", "Allier", "ARA"), ("04", "Alpes-de-Haute-Provence", "PAC"),
    ("05", "Hautes-Alpes", "PAC"), ("06", "Alpes-Maritimes", "PAC"), ("07", "Ardèche", "ARA"), ("08", "Ardennes", "GES"),
    ("09", "Ariège", "OCC"), ("10", "Aube", "GES"), ("11", "Aude", "OCC"), ("12", "Aveyron", "OCC"),
    ("13", "Bouches-du-Rhône", "PAC"), ("14", "Calvados", "NOR"), ("15", "Cantal", "ARA"), ("16", "Charente", "NAQ"),
    ("17", "Charente-Maritime", "NAQ"), ("18", "Cher", "CVL"), ("19", "Corrèze", "NAQ"), ("2A", "Corse-du-Sud", "COR"),
    ("2B", "Haute-Corse", "COR"), ("21", "Côte-d'Or", "BFC"), ("22", "Côtes-d'Armor", "BRE"), ("23", "Creuse", "NAQ"),
    ("24", "Dordogne", "NAQ"), ("25", "Doubs", "BFC"), ("26", "Drôme", "ARA"), ("27", "Eure", "NOR"),
    ("28", "Eure-et-Loir", "CVL"), ("29", "Finistère", "BRE"), ("30", "Gard", "OCC"), ("31", "Haute-Garonne", "OCC"),
    ("32", "Gers", "OCC"), ("33", "Gironde", "NAQ"), ("34", "Hérault", "OCC"), ("35", "Ille-et-Vilaine", "BRE"),
    ("36", "Indre", "CVL"), ("37", "Indre-et-Loire", "CVL"), ("38", "Isère", "ARA"), ("39", "Jura", "BFC"),
    ("40", "Landes", "NAQ"), ("41", "Loir-et-Cher", "CVL"), ("42", "Loire", "ARA"), ("43", "Haute-Loire", "ARA"),
    ("44", "Loire-Atlantique", "PDL"), ("45", "Loiret", "CVL"), ("46", "Lot", "OCC"), ("47", "Lot-et-Garonne", "NAQ"),
    ("48", "Lozère", "OCC"), ("49", "Maine-et-Loire", "PDL"), ("50", "Manche", "NOR"), ("51", "Marne", "GES"),
    ("52", "Haute-Marne", "GES"), ("53", "Mayenne", "PDL"), ("54", "Meurthe-et-Moselle", "GES"), ("55", "Meuse", "GES"),
    ("56", "Morbihan", "BRE"), ("57", "Moselle", "GES"), ("58", "Nièvre", "BFC"), ("59", "Nord", "HDF"),
    ("60", "Oise", "HDF"), ("61", "Orne", "NOR"), ("62", "Pas-de-Calais", "HDF"), ("63", "Puy-de-Dôme", "ARA"),
    ("64", "Pyrénées-Atlantiques", "NAQ"), ("65", "Hautes-Pyrénées", "OCC"), ("66", "Pyrénées-Orientales", "OCC"), ("67", "Bas-Rhin", "GES"),
    ("68", "Haut-Rhin", "GES"), ("69", "Rhône", "ARA"), ("70", "Haute-Saône", "BFC"), ("71", "Saône-et-Loire", "BFC"),
    ("72", "Sarthe", "PDL"), ("73", "Savoie", "ARA"), ("74", "Haute-Savoie", "ARA"), ("75", "Paris", "IDF"),
    ("76", "Seine-Maritime", "NOR"), ("77", "Seine-et-Marne", "IDF"), ("78", "Yvelines", "IDF"), ("79", "Deux-Sèvres", "NAQ"),
    ("80", "Somme", "HDF"), ("81", "Tarn", "OCC"), ("82", "Tarn-et-Garonne", "OCC"), ("83", "Var", "PAC"),
    ("84", "Vaucluse", "PAC"), ("85", "Vendée", "PDL"), ("86", "Vienne", "NAQ"), ("87", "Haute-Vienne", "NAQ"),
    ("88", "Vosges", "GES"), ("89", "Yonne", "BFC"), ("90", "Territoire de Belfort", "BFC"), ("91", "Essonne", "IDF"),
    ("92", "Hauts-de-Seine", "IDF"), ("93", "Seine-Saint-Denis", "IDF"), ("94", "Val-de-Marne", "IDF"), ("95", "Val-d'Oise", "IDF"),
    ("971", "Guadeloupe", "GUA"), ("972", "Martinique", "MTQ"), ("973", "Guyane", "GUF"), ("974", "La Réunion", "LRE"),
    ("976", "Mayotte", "MAY"),
]
FR_CITIES = [
    ("Paris", "75", 2100000), ("Marseille", "13", 870000), ("Lyon", "69", 520000), ("Villeurbanne", "69", 150000),
    ("Toulouse", "31", 500000), ("Nice", "06", 345000), ("Nantes", "44", 320000), ("Montpellier", "34", 300000),
    ("Strasbourg", "67", 290000), ("Bordeaux", "33", 260000), ("Lille", "59", 235000), ("Rennes", "35", 225000),
    ("Reims", "51", 180000), ("Toulon", "83", 180000), ("Saint-Étienne", "42", 175000), ("Le Havre", "76", 165000),
    ("Grenoble", "38", 158000), ("Dijon", "21", 158000), ("Angers", "49", 157000), ("Nîmes", "30", 150000),
    ("Clermont-Ferrand", "63", 147000), ("Aix-en-Provence", "13", 145000), ("Le Mans", "72", 145000), ("Brest", "29", 140000),
    ("Tours", "37", 137000), ("Amiens", "80", 135000), ("Limoges", "87", 130000), ("Perpignan", "66", 120000),
    ("Metz", "57", 120000), ("Besançon", "25", 118000), ("Orléans", "45", 116000), ("Rouen", "76", 114000),
    ("Mulhouse", "68", 108000), ("Caen", "14", 106000), ("Nancy", "54", 104000), ("Versailles", "78", 85000),
    ("Nanterre", "92", 96000), ("Bobigny", "93", 55000), ("Créteil", "94", 92000), ("Pau", "64", 76000),
    ("Ajaccio", "2A", 72000), ("Bastia", "2B", 48000), ("Pointe-à-Pitre", "971", 15000), ("Fort-de-France", "972", 76000),
    ("Cayenne", "973", 65000), ("Saint-Denis", "974", 153000), ("Mamoudzou", "976", 71000),
]

# --- Cameroon: 10 regions; departments of the main cities ------------------------------------
CM_REGIONS = [
    ("AD", "Adamaoua", "Adamawa"), ("CE", "Centre", "Centre"), ("ES", "Est", "East"),
    ("EN", "Extrême-Nord", "Far North"), ("LT", "Littoral", "Littoral"), ("NO", "Nord", "North"),
    ("NW", "Nord-Ouest", "North-West"), ("OU", "Ouest", "West"), ("SU", "Sud", "South"),
    ("SW", "Sud-Ouest", "South-West"),
]
# (department code, name, region code, [(city, population)])
CM_DEPARTMENTS = [
    ("WOURI", "Wouri", "LT", [("Douala", 3800000)]),
    ("MOUNGO", "Moungo", "LT", [("Nkongsamba", 120000)]),
    ("SANAGA-MARITIME", "Sanaga-Maritime", "LT", [("Edéa", 90000)]),
    ("MFOUNDI", "Mfoundi", "CE", [("Yaoundé", 4300000)]),
    ("MIFI", "Mifi", "OU", [("Bafoussam", 400000)]),
    ("MENOUA", "Menoua", "OU", [("Dschang", 120000)]),
    ("NOUN", "Noun", "OU", [("Foumban", 120000)]),
    ("MEZAM", "Mezam", "NW", [("Bamenda", 500000)]),
    ("FAKO", "Fako", "SW", [("Buea", 200000), ("Limbe", 120000)]),
    ("MEME", "Meme", "SW", [("Kumba", 150000)]),
    ("BENOUE", "Bénoué", "NO", [("Garoua", 440000)]),
    ("DIAMARE", "Diamaré", "EN", [("Maroua", 400000)]),
    ("VINA", "Vina", "AD", [("Ngaoundéré", 300000)]),
    ("LOM-ET-DJEREM", "Lom-et-Djérem", "ES", [("Bertoua", 220000)]),
    ("MVILA", "Mvila", "SU", [("Ebolowa", 90000)]),
    ("OCEAN", "Océan", "SU", [("Kribi", 80000)]),
]

# --- other demo countries: direct city search for now -----------------------------------------
OTHER_CITIES = {
    "AU": [("Sydney", 5300000), ("Melbourne", 5100000), ("Brisbane", 2600000)],
    "BE": [("Bruxelles", 1200000), ("Antwerpen", 530000), ("Liège", 195000)],
    "CH": [("Genève", 205000), ("Zürich", 420000), ("Lausanne", 140000)],
    "CI": [("Abidjan", 5600000), ("Yamoussoukro", 360000)],
    "ES": [("Madrid", 3300000), ("Barcelona", 1650000), ("Valencia", 800000)],
    "GB": [("London", 8900000), ("Manchester", 550000), ("Birmingham", 1140000)],
    "GH": [("Accra", 2500000), ("Kumasi", 3300000)],
    "IE": [("Dublin", 590000), ("Cork", 225000)],
    "KE": [("Nairobi", 4400000), ("Mombasa", 1200000)],
    "LU": [("Luxembourg", 130000)],
    "MX": [("Ciudad de México", 9200000), ("Guadalajara", 1400000), ("Monterrey", 1100000)],
    "NG": [("Lagos", 15000000), ("Abuja", 1200000)],
    "NZ": [("Auckland", 1700000), ("Wellington", 215000)],
    "SN": [("Dakar", 1400000), ("Thiès", 390000)],
    "ZA": [("Johannesburg", 5600000), ("Cape Town", 4700000), ("Durban", 3700000)],
}


def fold(text: str) -> str:
    decomposed = unicodedata.normalize("NFKD", text)
    return "".join(ch for ch in decomposed if not unicodedata.combining(ch)).casefold()


def seed(apps, schema_editor):
    Country = apps.get_model("jurisdictions", "Country")
    Jurisdiction = apps.get_model("jurisdictions", "Jurisdiction")
    Division = apps.get_model("jurisdictions", "AdministrativeDivision")
    City = apps.get_model("jurisdictions", "City")
    countries = {c.code: c for c in Country.objects.all()}

    def division(country, code, name, level, parent=None, translations=None, jurisdiction=None):
        obj, _ = Division.objects.get_or_create(
            country=country,
            code=code,
            defaults={
                "name": name,
                "level": level,
                "parent": parent,
                "translations": translations or {},
                "legal_jurisdiction": jurisdiction,
            },
        )
        return obj

    def city(country, name, population, div=None):
        if not City.objects.filter(country=country, division=div, ascii_name=fold(name)).exists():
            City.objects.create(
                country=country, division=div, name=name, ascii_name=fold(name), population=population
            )

    for code, (search_levels, division_levels) in HIERARCHY.items():
        if code in countries:
            Country.objects.filter(code=code).update(
                search_levels=search_levels, division_levels=division_levels
            )

    if us := countries.get("US"):
        for code, name, cities in US:
            jurisdiction = Jurisdiction.objects.filter(code=f"US-{code}").first()
            state = division(us, code, name, "STATE", jurisdiction=jurisdiction)
            for city_name, population in cities:
                city(us, city_name, population, state)

    if ca := countries.get("CA"):
        national = Jurisdiction.objects.filter(code="CA").first()
        for code, en_name, fr_name, cities in CA:
            jurisdiction, _ = Jurisdiction.objects.get_or_create(
                code=f"CA-{code}",
                defaults={
                    "display_name": en_name,
                    "parent": national,
                    "country": ca,
                    "level": "STATE",
                },
            )
            province = division(
                ca, code, en_name, "PROVINCE", translations={"fr": fr_name}, jurisdiction=jurisdiction
            )
            for city_name, population in cities:
                city(ca, city_name, population, province)

    if fr := countries.get("FR"):
        regions = {code: division(fr, code, name, "REGION") for code, name in FR_REGIONS}
        departments = {
            code: division(fr, code, name, "DEPARTMENT", parent=regions[region])
            for code, name, region in FR_DEPARTMENTS
        }
        for city_name, department, population in FR_CITIES:
            city(fr, city_name, population, departments[department])

    if cm := countries.get("CM"):
        regions = {
            code: division(cm, code, fr_name, "REGION", translations={"en": en_name})
            for code, fr_name, en_name in CM_REGIONS
        }
        for code, name, region, cities in CM_DEPARTMENTS:
            department = division(cm, code, name, "DEPARTMENT", parent=regions[region])
            for city_name, population in cities:
                city(cm, city_name, population, department)

    for code, cities in OTHER_CITIES.items():
        if country := countries.get(code):
            for city_name, population in cities:
                city(country, city_name, population)


class Migration(migrations.Migration):
    dependencies = [("jurisdictions", "0006_geography")]

    operations = [migrations.RunPython(seed, migrations.RunPython.noop)]
