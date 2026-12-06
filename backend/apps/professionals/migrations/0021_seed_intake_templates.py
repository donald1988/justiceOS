# ruff: noqa: E501
"""Starter intake templates (all `reviewed=False`).

The questions only describe the client's situation; none states a legal rule, deadline or
eligibility condition. Each must be reviewed by a qualified professional of the country before
being marked reviewed in the admin.
"""

from django.db import migrations


def L(en, fr, es):  # noqa: N802 - tiny label helper
    return {"en": en, "fr": fr, "es": es}


YES_NO_CHILDREN = {
    "id": "children_under_18",
    "type": "boolean",
    "label": L("Do you have children under 18 together?", "Avez-vous des enfants mineurs en commun ?", "¿Tienen hijos menores de 18 años en común?"),
}

TEMPLATES = [
    {
        "name": "Family law — United States",
        "country": "US",
        "area": "FAMILY_LAW",
        "questions": [
            {
                "id": "relationship",
                "type": "select",
                "required": True,
                "label": L("What is your relationship to the other person?", "Quelle est votre relation avec l’autre personne ?", "¿Cuál es su relación con la otra persona?"),
                "options": [
                    {"value": "married", "label": L("Married", "Marié(e)", "Casado/a")},
                    {"value": "separated", "label": L("Married, living apart", "Marié(e), vivant séparément", "Casado/a, viviendo separados")},
                    {"value": "unmarried", "label": L("Never married", "Jamais marié(e)", "Nunca casados")},
                    {"value": "divorced", "label": L("Already divorced", "Déjà divorcé(e)", "Ya divorciado/a")},
                ],
            },
            YES_NO_CHILDREN,
            {
                "id": "county",
                "type": "text",
                "label": L("Which county do you live in?", "Dans quel comté habitez-vous ?", "¿En qué condado vive?"),
            },
            {
                "id": "time_in_state",
                "type": "select",
                "label": L("How long have you lived in this state?", "Depuis combien de temps habitez-vous dans cet État ?", "¿Cuánto tiempo lleva viviendo en este estado?"),
                "options": [
                    {"value": "under_6m", "label": L("Less than 6 months", "Moins de 6 mois", "Menos de 6 meses")},
                    {"value": "6_12m", "label": L("6 to 12 months", "6 à 12 mois", "De 6 a 12 meses")},
                    {"value": "over_1y", "label": L("More than a year", "Plus d’un an", "Más de un año")},
                ],
            },
            {
                "id": "existing_orders",
                "type": "boolean",
                "label": L("Are there existing court orders (custody, support, protection)?", "Existe-t-il déjà des décisions de justice (garde, pension, protection) ?", "¿Hay órdenes judiciales vigentes (custodia, manutención, protección)?"),
            },
        ],
    },
    {
        "name": "Droit de la famille — Cameroun",
        "country": "CM",
        "area": "FAMILY_LAW",
        "questions": [
            {
                "id": "marriage_type",
                "type": "select",
                "required": True,
                "label": L("How were you married?", "Comment vous êtes-vous marié(e) ?", "¿Cómo se casó?"),
                "options": [
                    {"value": "civil", "label": L("Civil marriage (registered at the civil registry)", "Mariage civil (célébré à l’état civil)", "Matrimonio civil (registro civil)")},
                    {"value": "customary", "label": L("Customary marriage only", "Mariage coutumier uniquement", "Solo matrimonio consuetudinario")},
                    {"value": "religious", "label": L("Religious ceremony only", "Cérémonie religieuse uniquement", "Solo ceremonia religiosa")},
                    {"value": "not_married", "label": L("Not married", "Non marié(e)", "No casados")},
                ],
            },
            {
                "id": "marriage_regime",
                "type": "select",
                "label": L("Which marriage property regime was chosen?", "Quel régime matrimonial avez-vous choisi ?", "¿Qué régimen económico matrimonial eligieron?"),
                "options": [
                    {"value": "community", "label": L("Community of property", "Communauté de biens", "Comunidad de bienes")},
                    {"value": "separation", "label": L("Separate property", "Séparation de biens", "Separación de bienes")},
                    {"value": "unknown", "label": L("I don’t know", "Je ne sais pas", "No lo sé")},
                ],
                "show_if": {"question": "marriage_type", "equals": "civil"},
            },
            {
                "id": "polygamous_option",
                "type": "select",
                "label": L("Which option is on the marriage certificate?", "Quelle option figure sur l’acte de mariage ?", "¿Qué opción figura en el acta de matrimonio?"),
                "options": [
                    {"value": "monogamy", "label": L("Monogamy", "Monogamie", "Monogamia")},
                    {"value": "polygamy", "label": L("Polygamy", "Polygamie", "Poligamia")},
                    {"value": "unknown", "label": L("I don’t know", "Je ne sais pas", "No lo sé")},
                ],
                "show_if": {"question": "marriage_type", "equals": "civil"},
            },
            YES_NO_CHILDREN,
            {
                "id": "registry_place",
                "type": "text",
                "label": L("Where was the marriage registered or celebrated?", "Où le mariage a-t-il été célébré ou enregistré ?", "¿Dónde se celebró o registró el matrimonio?"),
            },
        ],
    },
    {
        "name": "Droit de la famille — France",
        "country": "FR",
        "area": "FAMILY_LAW",
        "questions": [
            {
                "id": "union_type",
                "type": "select",
                "required": True,
                "label": L("What kind of union is it?", "De quel type d’union s’agit-il ?", "¿Qué tipo de unión es?"),
                "options": [
                    {"value": "married", "label": L("Marriage", "Mariage", "Matrimonio")},
                    {"value": "pacs", "label": L("Civil partnership (PACS)", "PACS", "Pareja de hecho registrada (PACS)")},
                    {"value": "cohabitation", "label": L("Living together, not registered", "Concubinage", "Convivencia sin registro")},
                ],
            },
            {
                "id": "marriage_contract",
                "type": "select",
                "label": L("Did you sign a marriage contract?", "Avez-vous signé un contrat de mariage ?", "¿Firmaron capitulaciones matrimoniales?"),
                "options": [
                    {"value": "none", "label": L("No contract", "Pas de contrat", "No")},
                    {"value": "separation", "label": L("Yes — separate property", "Oui — séparation de biens", "Sí — separación de bienes")},
                    {"value": "other", "label": L("Yes — another regime", "Oui — un autre régime", "Sí — otro régimen")},
                    {"value": "unknown", "label": L("I don’t know", "Je ne sais pas", "No lo sé")},
                ],
                "show_if": {"question": "union_type", "equals": "married"},
            },
            {
                "id": "agreement",
                "type": "boolean",
                "label": L("Do you and the other person agree on the separation and its terms?", "Êtes-vous d’accord avec l’autre personne sur la séparation et ses conséquences ?", "¿Están de acuerdo sobre la separación y sus condiciones?"),
            },
            YES_NO_CHILDREN,
        ],
    },
    {
        "name": "Employment — all countries",
        "country": None,
        "area": "EMPLOYMENT",
        "questions": [
            {
                "id": "still_employed",
                "type": "boolean",
                "required": True,
                "label": L("Do you still work for this employer?", "Travaillez-vous toujours pour cet employeur ?", "¿Sigue trabajando para este empleador?"),
            },
            {
                "id": "end_date",
                "type": "date",
                "label": L("When did the job end?", "À quelle date le contrat a-t-il pris fin ?", "¿Cuándo terminó el empleo?"),
                "show_if": {"question": "still_employed", "equals": False},
            },
            {
                "id": "written_contract",
                "type": "boolean",
                "label": L("Do you have a written contract?", "Avez-vous un contrat écrit ?", "¿Tiene un contrato por escrito?"),
            },
            {
                "id": "employer_size",
                "type": "select",
                "label": L("Roughly how many people work there?", "Combien de personnes y travaillent environ ?", "¿Cuántas personas trabajan allí aproximadamente?"),
                "options": [
                    {"value": "under_11", "label": L("Fewer than 11", "Moins de 11", "Menos de 11")},
                    {"value": "11_50", "label": L("11 to 50", "11 à 50", "De 11 a 50")},
                    {"value": "over_50", "label": L("More than 50", "Plus de 50", "Más de 50")},
                    {"value": "unknown", "label": L("I don’t know", "Je ne sais pas", "No lo sé")},
                ],
            },
        ],
    },
    {
        "name": "Immigration — all countries",
        "country": None,
        "area": "IMMIGRATION",
        "questions": [
            {
                "id": "current_status",
                "type": "text",
                "label": L("What document or status do you have now (visa, permit, none)?", "Quel titre ou statut avez-vous actuellement (visa, titre de séjour, aucun) ?", "¿Qué documento o situación tiene ahora (visado, permiso, ninguno)?"),
            },
            {
                "id": "document_expiry",
                "type": "date",
                "label": L("When does it expire?", "Quand expire-t-il ?", "¿Cuándo vence?"),
            },
            {
                "id": "removal_proceedings",
                "type": "boolean",
                "label": L("Have you received any order or notice to leave the country?", "Avez-vous reçu une décision ou un avis vous demandant de quitter le pays ?", "¿Ha recibido alguna orden o aviso para salir del país?"),
            },
        ],
    },
]


def seed(apps, schema_editor):
    IntakeTemplate = apps.get_model("professionals", "IntakeTemplate")
    PracticeArea = apps.get_model("professionals", "PracticeArea")
    Country = apps.get_model("jurisdictions", "Country")
    for spec in TEMPLATES:
        area = PracticeArea.objects.filter(code=spec["area"]).first()
        country = Country.objects.filter(code=spec["country"]).first() if spec["country"] else None
        if area is None or (spec["country"] and country is None):
            continue
        if IntakeTemplate.objects.filter(country=country, practice_area=area).exists():
            continue
        IntakeTemplate.objects.create(
            name=spec["name"], country=country, practice_area=area, questions=spec["questions"], reviewed=False
        )


class Migration(migrations.Migration):
    dependencies = [("professionals", "0020_directoryinquiry_intake_answers_and_more")]

    operations = [migrations.RunPython(seed, migrations.RunPython.noop)]
