"""JusticeOS starter contract templates (engagement letter) in English, French and Spanish.

Deliberately generic: they describe the relationship, never a specific legal rule, and every firm
is told to review and adapt them to the professional rules of its jurisdiction before use.
Referenced by migration 0002; edit there-after through the admin or by copying in the app.
"""

ENGAGEMENT = {
    "en": {
        "name": "Engagement letter (starter)",
        "description": "Starter engagement agreement. Review and adapt it to the professional "
        "rules of your jurisdiction before sending it.",
        "variables": [
            {"key": "effective_date", "label": "Effective date", "type": "date", "required": True},
            {"key": "scope_of_services", "label": "Scope of services", "type": "textarea",
             "required": True},
            {"key": "fee_arrangement", "label": "Fee arrangement", "type": "textarea",
             "required": True},
            {"key": "retainer_amount", "label": "Retainer amount", "type": "money",
             "required": False},
            {"key": "governing_law", "label": "Governing law", "type": "text", "required": True},
        ],
        "sections": [
            ("parties", "Parties",
             "This engagement agreement (the \"Agreement\") is made on {{effective_date}} between "
             "{{firm_name}} (the \"Firm\") and {{client_name}} (the \"Client\")."),
            ("scope", "Scope of services",
             "The Firm will provide the following legal services:\n{{scope_of_services}}\n\n"
             "Services not listed above are not included unless the Firm and the Client agree "
             "in writing."),
            ("fees", "Fees and expenses",
             "{{fee_arrangement}}\n\nThe Client will also reimburse reasonable expenses incurred "
             "on the Client's behalf, such as filing fees, court costs and courier charges. The "
             "Firm will send its invoices through the JusticeOS client portal."),
            ("retainer", "Retainer",
             "The Client will pay a retainer of {{retainer_amount}} before work begins. It will "
             "be held and applied to invoices in line with the professional rules that apply to "
             "the Firm, and any unused balance will be returned at the end of the engagement."),
            ("client_duties", "Client responsibilities",
             "The Client agrees to provide complete and accurate information, to keep the Firm "
             "informed of any developments, and to pay invoices when due."),
            ("confidentiality", "Communication and confidentiality",
             "The Firm will keep the Client's information confidential, as its professional "
             "obligations require. The Client agrees that the Firm may communicate and share "
             "documents through the JusticeOS client portal and by email."),
            ("no_guarantee", "No guarantee of outcome",
             "The Firm will act diligently in the Client's interests but cannot guarantee any "
             "particular result."),
            ("termination", "Ending the engagement",
             "The Client may end this engagement at any time by written notice. The Firm may end "
             "it as its professional rules allow, with reasonable notice. Fees and expenses "
             "incurred until the end of the engagement remain payable."),
            ("law", "Governing law", "This Agreement is governed by {{governing_law}}."),
            ("entire", "Entire agreement",
             "This Agreement is the entire agreement between the Firm and the Client about this "
             "engagement. Any change must be agreed in writing, including electronically."),
            ("esign", "Electronic signature",
             "The parties agree to sign this Agreement electronically. Electronic signatures "
             "and records have the same effect as handwritten ones."),
        ],
    },
    "fr": {
        "name": "Convention d'honoraires (modèle)",
        "description": "Modèle de convention d'honoraires. Relisez-le et adaptez-le aux règles "
        "professionnelles de votre juridiction avant de l'envoyer.",
        "variables": [
            {"key": "effective_date", "label": "Date d'effet", "type": "date", "required": True},
            {"key": "scope_of_services", "label": "Étendue de la mission", "type": "textarea",
             "required": True},
            {"key": "fee_arrangement", "label": "Modalités d'honoraires", "type": "textarea",
             "required": True},
            {"key": "retainer_amount", "label": "Montant de la provision", "type": "money",
             "required": False},
            {"key": "governing_law", "label": "Droit applicable", "type": "text",
             "required": True},
        ],
        "sections": [
            ("parties", "Parties",
             "La présente convention (la « Convention ») est conclue le {{effective_date}} entre "
             "{{firm_name}} (le « Cabinet ») et {{client_name}} (le « Client »)."),
            ("scope", "Mission",
             "Le Cabinet assurera les prestations juridiques suivantes :\n{{scope_of_services}}"
             "\n\nLes prestations non mentionnées ci-dessus ne sont pas incluses, sauf accord "
             "écrit entre le Cabinet et le Client."),
            ("fees", "Honoraires et frais",
             "{{fee_arrangement}}\n\nLe Client remboursera également les frais raisonnables "
             "engagés pour son compte, tels que frais de dépôt, frais de procédure et frais "
             "d'envoi. Le Cabinet transmettra ses factures via le portail client JusticeOS."),
            ("retainer", "Provision",
             "Le Client versera une provision de {{retainer_amount}} avant le début de la mission. "
             "Elle sera conservée et imputée sur les factures conformément aux règles "
             "professionnelles applicables au Cabinet ; tout solde non utilisé sera restitué en "
             "fin de mission."),
            ("client_duties", "Engagements du Client",
             "Le Client s'engage à fournir des informations complètes et exactes, à tenir le "
             "Cabinet informé de toute évolution et à régler les factures à leur échéance."),
            ("confidentiality", "Communication et confidentialité",
             "Le Cabinet préserve la confidentialité des informations du Client, conformément à "
             "ses obligations professionnelles. Le Client accepte que le Cabinet communique et "
             "partage des documents via le portail client JusticeOS et par e-mail."),
            ("no_guarantee", "Absence de garantie de résultat",
             "Le Cabinet agira avec diligence dans l'intérêt du Client mais ne peut garantir "
             "aucun résultat particulier."),
            ("termination", "Fin de la mission",
             "Le Client peut mettre fin à la mission à tout moment par écrit. Le Cabinet peut y "
             "mettre fin dans les conditions prévues par ses règles professionnelles, avec un "
             "préavis raisonnable. Les honoraires et frais engagés jusqu'à la fin de la mission "
             "restent dus."),
            ("law", "Droit applicable", "La présente Convention est régie par {{governing_law}}."),
            ("entire", "Intégralité de l'accord",
             "La présente Convention constitue l'intégralité de l'accord entre le Cabinet et le "
             "Client pour cette mission. Toute modification doit être convenue par écrit, y "
             "compris sous forme électronique."),
            ("esign", "Signature électronique",
             "Les parties conviennent de signer la présente Convention électroniquement. Les "
             "signatures et écrits électroniques ont la même valeur que leurs équivalents "
             "manuscrits."),
        ],
    },
    "es": {
        "name": "Hoja de encargo (modelo)",
        "description": "Modelo de hoja de encargo profesional. Revíselo y adáptelo a las normas "
        "profesionales de su jurisdicción antes de enviarlo.",
        "variables": [
            {"key": "effective_date", "label": "Fecha de efecto", "type": "date",
             "required": True},
            {"key": "scope_of_services", "label": "Alcance del encargo", "type": "textarea",
             "required": True},
            {"key": "fee_arrangement", "label": "Honorarios", "type": "textarea",
             "required": True},
            {"key": "retainer_amount", "label": "Provisión de fondos", "type": "money",
             "required": False},
            {"key": "governing_law", "label": "Ley aplicable", "type": "text", "required": True},
        ],
        "sections": [
            ("parties", "Partes",
             "La presente hoja de encargo (el «Acuerdo») se celebra el {{effective_date}} entre "
             "{{firm_name}} (el «Despacho») y {{client_name}} (el «Cliente»)."),
            ("scope", "Alcance del encargo",
             "El Despacho prestará los siguientes servicios jurídicos:\n{{scope_of_services}}\n\n"
             "Los servicios no indicados arriba no están incluidos salvo acuerdo por escrito entre "
             "el Despacho y el Cliente."),
            ("fees", "Honorarios y gastos",
             "{{fee_arrangement}}\n\nEl Cliente también reembolsará los gastos razonables "
             "realizados por su cuenta, como tasas, costas judiciales y mensajería. El Despacho "
             "enviará sus facturas a través del portal de clientes de JusticeOS."),
            ("retainer", "Provisión de fondos",
             "El Cliente abonará una provisión de fondos de {{retainer_amount}} antes de iniciar "
             "el trabajo. Se conservará y aplicará a las facturas conforme a las normas "
             "profesionales aplicables al Despacho, y cualquier saldo no utilizado se devolverá al "
             "finalizar el encargo."),
            ("client_duties", "Obligaciones del Cliente",
             "El Cliente se compromete a facilitar información completa y exacta, a mantener al "
             "Despacho informado de cualquier novedad y a pagar las facturas a su vencimiento."),
            ("confidentiality", "Comunicación y confidencialidad",
             "El Despacho mantendrá la confidencialidad de la información del Cliente, conforme a "
             "sus obligaciones profesionales. El Cliente acepta que el Despacho se comunique y "
             "comparta documentos a través del portal de clientes de JusticeOS y por correo "
             "electrónico."),
            ("no_guarantee", "Sin garantía de resultado",
             "El Despacho actuará con diligencia en interés del Cliente, pero no puede garantizar "
             "ningún resultado concreto."),
            ("termination", "Fin del encargo",
             "El Cliente puede poner fin al encargo en cualquier momento por escrito. El Despacho "
             "puede ponerle fin según lo permitan sus normas profesionales, con un preaviso "
             "razonable. Los honorarios y gastos devengados hasta la finalización siguen siendo "
             "exigibles."),
            ("law", "Ley aplicable", "El presente Acuerdo se rige por {{governing_law}}."),
            ("entire", "Acuerdo íntegro",
             "El presente Acuerdo constituye el acuerdo íntegro entre el Despacho y el Cliente "
             "sobre este encargo. Cualquier modificación debe acordarse por escrito, incluso por "
             "medios electrónicos."),
            ("esign", "Firma electrónica",
             "Las partes acuerdan firmar el presente Acuerdo electrónicamente. Las firmas y "
             "documentos electrónicos tienen el mismo efecto que los manuscritos."),
        ],
    },
}  # fmt: skip
