# ruff: noqa: E501
"""French and Spanish versions of the general service-guide content (see 0010).

Same rules as the English text: orientation only, no jurisdiction-specific rules, deadlines or
outcomes. Terminology is kept neutral across French-speaking (France, Belgium, Canada, OHADA
states) and Spanish-speaking jurisdictions. Only fills languages that are still empty, so edits
made in the admin are never overwritten.
"""

from django.db import migrations

# code: {lang: (summary, typical_matters, preparation_checklist)}
TRANSLATIONS = {
    "CRIMINAL_DEFENSE": {
        "fr": (
            "Défense des personnes visées par une enquête ou poursuivies pour une infraction pénale — de la première convocation par la police jusqu’au procès, à la peine et à l’appel.",
            ["Garde à vue, audition ou convocation par la police", "Poursuites pour infractions routières, stupéfiants, vol, violences ou escroquerie", "Détention provisoire et contrôle judiciaire", "Négociation, procès et peine", "Voies de recours et effacement des condamnations lorsque c’est possible"],
            ["Toute convocation, citation, procès-verbal ou décision de placement", "Dates de l’interpellation et des prochaines audiences", "Noms des éventuels coauteurs ou témoins", "Évitez de discuter des faits avec quiconque d’autre que votre avocat"],
        ),
        "es": (
            "Defensa de personas investigadas o acusadas de un delito, desde el primer contacto con la policía hasta el juicio, la condena y el recurso.",
            ["Detención, interrogatorio o citación policial", "Acusaciones por delitos de tráfico, drogas, robo, lesiones o fraude", "Libertad provisional y medidas cautelares", "Negociación, juicio y condena", "Recursos y cancelación de antecedentes cuando sea posible"],
            ["Cualquier citación, atestado, acusación o resolución sobre medidas cautelares", "Fechas de la detención y de las próximas comparecencias", "Nombres de otros acusados o testigos", "Evite hablar de los hechos con nadie salvo con su abogado"],
        ),
    },
    "PERSONAL_INJURY": {
        "fr": (
            "Demandes d’indemnisation lorsqu’une personne est blessée du fait d’une autre personne ou d’une organisation.",
            ["Accidents de la circulation", "Accidents du travail et accidents dans des lieux publics ou privés", "Produits défectueux", "Erreurs médicales", "Décès d’un proche"],
            ["Date, lieu et bref récit des faits", "Certificats médicaux, factures et photos des blessures", "Coordonnées de l’assureur et échanges avec lui", "Noms des témoins et tout constat ou rapport de police"],
        ),
        "es": (
            "Reclamaciones de indemnización cuando alguien resulta herido por la conducta de otra persona u organización.",
            ["Accidentes de tráfico", "Accidentes laborales y en inmuebles", "Productos defectuosos", "Negligencia médica", "Reclamaciones por fallecimiento"],
            ["Fecha, lugar y breve relato de lo ocurrido", "Informes médicos, facturas y fotos de las lesiones", "Datos del seguro y correspondencia con la aseguradora", "Nombres de testigos y cualquier atestado o parte"],
        ),
    },
    "IMMIGRATION": {
        "fr": (
            "Aide pour les visas, titres de séjour, la nationalité, l’asile et les démarches pour entrer, rester ou quitter un pays.",
            ["Visas de travail, d’études et familiaux", "Résidence permanente et naturalisation", "Asile et protection internationale", "Procédures d’éloignement ou d’expulsion", "Parrainage par l’employeur et conformité"],
            ["Passeport et titre de séjour ou visa en cours", "Toute lettre ou décision des autorités de l’immigration", "Votre parcours migratoire (entrées, sorties, demandes antérieures)", "Dates d’audience ou d’expiration à venir"],
        ),
        "es": (
            "Ayuda con visados, residencia, nacionalidad, asilo y trámites para entrar, permanecer o salir de un país.",
            ["Visados de trabajo, estudios y familiares", "Residencia permanente y nacionalidad", "Asilo y protección internacional", "Procedimientos de expulsión o deportación", "Patrocinio por el empleador y cumplimiento"],
            ["Pasaporte y visado o permiso de residencia vigente", "Cualquier carta o resolución de las autoridades migratorias", "Su historial migratorio (entradas, salidas, solicitudes anteriores)", "Próximas fechas de audiencia o de caducidad"],
        ),
    },
    "FAMILY_LAW": {
        "fr": (
            "Questions juridiques liées aux relations familiales — séparation, enfants, pensions et biens du couple.",
            ["Divorce, séparation et nullité du mariage", "Résidence des enfants, droit de visite et déménagement", "Pension alimentaire et prestation compensatoire", "Partage des biens et des dettes", "Ordonnances de protection, adoption et tutelle"],
            ["Acte de mariage ou de pacs et actes de naissance des enfants", "Toute convention ou décision de justice existante", "Un récapitulatif des revenus, biens et dettes", "Toute inquiétude pour votre sécurité à signaler en priorité"],
        ),
        "es": (
            "Asuntos jurídicos derivados de las relaciones familiares: separación, hijos, pensiones y bienes de la pareja.",
            ["Divorcio, separación y nulidad", "Custodia, régimen de visitas y traslado de los hijos", "Pensión de alimentos y compensatoria", "Reparto de bienes y deudas", "Órdenes de protección, adopción y tutela"],
            ["Certificado de matrimonio o de pareja y partidas de nacimiento de los hijos", "Cualquier convenio o resolución judicial existente", "Un resumen de ingresos, bienes y deudas", "Cualquier preocupación por su seguridad que deba conocer primero el abogado"],
        ),
    },
    "CORPORATE": {
        "fr": (
            "Création, gouvernance et opérations des sociétés et autres entités.",
            ["Choix et création d’une structure juridique", "Pactes d’associés et statuts", "Fusions, acquisitions et levées de fonds", "Gouvernance et organes de direction", "Formalités et conformité réglementaire"],
            ["Extrait d’immatriculation et statuts", "Pactes d’associés existants", "Une brève description de l’opération ou de la question", "Dates clés (signature, réalisation, formalités)"],
        ),
        "es": (
            "Constitución, gobierno y operaciones de sociedades y otras entidades.",
            ["Elección y constitución de una forma societaria", "Pactos de socios y estatutos", "Fusiones, adquisiciones e inversiones", "Gobierno corporativo", "Trámites registrales y cumplimiento"],
            ["Escritura de constitución y estatutos", "Pactos de socios existentes", "Una breve descripción de la operación o consulta", "Fechas clave (firma, cierre, plazos registrales)"],
        ),
    },
    "EMPLOYMENT": {
        "fr": (
            "La relation entre employeurs et salariés — contrats, droits au travail, sanctions et licenciement.",
            ["Licenciement abusif ou sans cause", "Discrimination, harcèlement et représailles", "Salaires, heures supplémentaires et avantages", "Contrats de travail et clauses de non-concurrence", "Règlements intérieurs et enquêtes internes"],
            ["Contrat de travail, promesse d’embauche et règlement intérieur", "Bulletins de paie et éventuelle lettre de licenciement", "Une chronologie des faits", "E-mails ou messages liés au litige"],
        ),
        "es": (
            "La relación entre empleadores y trabajadores: contratos, derechos laborales, sanciones y despido.",
            ["Despido improcedente o nulo", "Discriminación, acoso y represalias", "Salarios, horas extra y prestaciones", "Contratos de trabajo y pactos de no competencia", "Normas internas e investigaciones"],
            ["Contrato de trabajo, oferta y normas internas", "Nóminas y la carta de despido si la hay", "Una cronología de los hechos", "Correos o mensajes relacionados con el problema"],
        ),
    },
    "CIVIL_LITIGATION": {
        "fr": (
            "Règlement des litiges non pénaux entre personnes ou organisations, par la négociation, la médiation ou les tribunaux.",
            ["Litiges contractuels et impayés", "Conflits de propriété et de voisinage", "Recouvrement de créances", "Diffamation et autres préjudices", "Exécution ou contestation de jugements"],
            ["Le contrat ou les documents au cœur du litige", "Courriers, mises en demeure ou actes reçus", "Une chronologie et le montant en jeu", "Les noms de toutes les parties"],
        ),
        "es": (
            "Resolución de conflictos no penales entre personas u organizaciones mediante negociación, mediación o tribunales.",
            ["Conflictos contractuales e impagos", "Conflictos de propiedad y vecindad", "Reclamación de deudas", "Difamación y otros daños civiles", "Ejecución o impugnación de sentencias"],
            ["El contrato o los documentos centrales del conflicto", "Cartas, requerimientos o documentos judiciales recibidos", "Una cronología y la cuantía en disputa", "Los nombres de todas las partes"],
        ),
    },
    "REAL_ESTATE": {
        "fr": (
            "Achat, vente, location, financement et aménagement de terrains et de bâtiments.",
            ["Acquisitions et ventes résidentielles et commerciales", "Baux et litiges entre bailleurs et locataires", "Titres de propriété, bornage et servitudes", "Prêts immobiliers et refinancement", "Urbanisme et construction"],
            ["Compromis de vente, bail ou titre de propriété", "Adresse du bien et tout diagnostic ou plan", "Documents de prêt ou de financement", "Dates clés (signature, délais de préavis)"],
        ),
        "es": (
            "Compra, venta, arrendamiento, financiación y promoción de terrenos y edificios.",
            ["Compraventas residenciales y comerciales", "Arrendamientos y conflictos entre arrendador y arrendatario", "Títulos, lindes y servidumbres", "Hipotecas y refinanciación", "Urbanismo y construcción"],
            ["Contrato de compraventa, arrendamiento o escritura", "Dirección del inmueble y cualquier plano o informe técnico", "Documentación de la hipoteca o financiación", "Fechas clave (firma, plazos de preaviso)"],
        ),
    },
    "BANKRUPTCY": {
        "fr": (
            "Solutions pour les particuliers et les entreprises qui ne peuvent plus payer leurs dettes, y compris les procédures collectives et le surendettement.",
            ["Surendettement des particuliers", "Sauvegarde, redressement et restructuration d’entreprise", "Déclarations de créances et recouvrement", "Saisies immobilières et mobilières", "Négociation avec les créanciers"],
            ["La liste des dettes et créanciers avec les montants", "Les revenus, charges et biens récents", "Toute mise en demeure, assignation ou saisie", "Les dernières déclarations fiscales"],
        ),
        "es": (
            "Opciones para particulares y empresas que no pueden pagar sus deudas, incluidas la reestructuración y los procedimientos concursales.",
            ["Segunda oportunidad y alivio de deudas de particulares", "Reestructuración y concurso de empresas", "Créditos y reclamaciones de acreedores", "Ejecuciones hipotecarias y embargos", "Negociación con acreedores"],
            ["Una lista de deudas y acreedores con importes", "Ingresos, gastos y bienes recientes", "Cualquier requerimiento, demanda o embargo", "Las últimas declaraciones de impuestos"],
        ),
    },
    "ESTATE_PLANNING": {
        "fr": (
            "Organiser la transmission de vos biens et les décisions vous concernant, de votre vivant et après votre décès, et régler les successions.",
            ["Testaments", "Fiducies, trusts et donations", "Mandats de protection future et directives médicales", "Règlement des successions", "Transmission des entreprises familiales"],
            ["Une liste des biens, dettes et bénéficiaires", "Tout testament, donation ou mandat existant", "Les noms des personnes de confiance (exécuteur, tuteur)", "Les questions de situation familiale à aborder"],
        ),
        "es": (
            "Planificar cómo se gestionan sus bienes y decisiones durante su vida y tras su fallecimiento, y tramitar herencias.",
            ["Testamentos", "Fideicomisos y donaciones", "Poderes preventivos e instrucciones previas", "Tramitación de herencias", "Sucesión de empresas familiares"],
            ["Una lista de bienes, deudas y beneficiarios", "Cualquier testamento, donación o poder existente", "Los nombres de personas de confianza como albacea o tutor", "Cuestiones de su situación familiar que quiera tratar"],
        ),
    },
    "TAX": {
        "fr": (
            "Optimisation, conformité et litiges fiscaux des particuliers et des entreprises.",
            ["Conseil fiscal des particuliers et des entreprises", "Contrôles et redressements", "Contentieux avec l’administration fiscale", "Fiscalité internationale", "Aspects fiscaux des opérations et successions"],
            ["Dernières déclarations et avis d’imposition", "Courriers de l’administration fiscale", "Documents financiers utiles à la question", "Délais de réponse indiqués dans les courriers"],
        ),
        "es": (
            "Planificación, cumplimiento y conflictos tributarios de particulares y empresas.",
            ["Planificación fiscal de particulares y empresas", "Inspecciones y liquidaciones", "Recursos ante la administración tributaria", "Fiscalidad internacional", "Aspectos fiscales de operaciones y herencias"],
            ["Últimas declaraciones y liquidaciones", "Cartas de la administración tributaria", "Documentos financieros relevantes", "Plazos de respuesta indicados en las notificaciones"],
        ),
    },
    "INTELLECTUAL_PROPERTY": {
        "fr": (
            "Protéger et faire valoir les droits sur les créations, les marques et les inventions.",
            ["Marques et protection de l’image", "Droit d’auteur et licences", "Brevets et inventions", "Secrets d’affaires et confidentialité", "Contrefaçon"],
            ["Exemples de l’œuvre, de la marque ou de l’invention", "Tout dépôt ou demande déjà effectué", "Licences ou contrats portant sur ces droits", "Éléments prouvant une éventuelle contrefaçon"],
        ),
        "es": (
            "Proteger y hacer valer los derechos sobre creaciones, marcas e invenciones.",
            ["Marcas y protección de la imagen", "Derechos de autor y licencias", "Patentes e invenciones", "Secretos empresariales y confidencialidad", "Infracciones"],
            ["Ejemplos de la obra, marca o invención", "Cualquier registro o solicitud ya presentada", "Licencias o contratos sobre esos derechos", "Pruebas de la posible infracción"],
        ),
    },
    "HEALTHCARE": {
        "fr": (
            "Questions juridiques des patients, des professionnels et des établissements de santé.",
            ["Droits des patients et consentement", "Autorisations d’exercer et discipline", "Conformité réglementaire en santé", "Données de santé et confidentialité", "Contrats entre établissements et organismes payeurs"],
            ["Courriers médicaux, ordinaux ou réglementaires concernés", "Règlements ou contrats en cause", "Une chronologie des faits", "Les délais de réponse éventuels"],
        ),
        "es": (
            "Cuestiones jurídicas de pacientes, profesionales y entidades del sector sanitario.",
            ["Derechos del paciente y consentimiento", "Habilitaciones y régimen disciplinario", "Cumplimiento normativo sanitario", "Datos de salud y privacidad", "Contratos entre proveedores y aseguradoras"],
            ["Correspondencia médica, colegial o regulatoria relevante", "Normas o contratos implicados", "Una cronología de los hechos", "Cualquier plazo de respuesta"],
        ),
    },
    "GENERAL_PRACTICE": {
        "fr": (
            "Des professionnels qui traitent un large éventail de questions juridiques courantes et peuvent vous orienter vers un spécialiste si nécessaire.",
            ["Contrats et courriers du quotidien", "Petits litiges", "Testaments et procurations simples", "Premier conseil avant de choisir un spécialiste"],
            ["Une brève description de votre situation", "Tout document reçu ou signé", "Les dates clés", "Les noms des autres personnes concernées"],
        ),
        "es": (
            "Profesionales que atienden una amplia variedad de asuntos jurídicos cotidianos y pueden derivarle a un especialista cuando haga falta.",
            ["Contratos y cartas cotidianos", "Pequeños conflictos", "Testamentos y poderes sencillos", "Asesoramiento inicial antes de elegir un especialista"],
            ["Una breve descripción de su situación", "Cualquier documento recibido o firmado", "Fechas clave", "Nombres de otras personas implicadas"],
        ),
    },
    "COMMERCIAL": {
        "fr": (
            "Le volet juridique de la vie des affaires — contrats, relations commerciales et litiges entre entreprises.",
            ["Rédaction et relecture de contrats commerciaux", "Contrats de fourniture, de distribution et d’agence", "Conditions générales de vente", "Litiges commerciaux et recouvrement", "Commerce international"],
            ["Le contrat ou projet en discussion", "Les échanges avec l’autre entreprise", "Votre objectif et toute échéance", "Les noms de toutes les entreprises concernées"],
        ),
        "es": (
            "El aspecto jurídico de los negocios: contratos, relaciones comerciales y conflictos entre empresas.",
            ["Redacción y revisión de contratos mercantiles", "Contratos de suministro, distribución y agencia", "Condiciones generales de contratación", "Conflictos mercantiles y reclamación de deudas", "Comercio internacional"],
            ["El contrato o borrador en discusión", "La correspondencia con la otra empresa", "Su objetivo y cualquier plazo", "Los nombres de todas las empresas implicadas"],
        ),
    },
    "ARBITRATION": {
        "fr": (
            "Résoudre les litiges hors des tribunaux par l’arbitrage, la médiation et d’autres modes alternatifs.",
            ["Arbitrage commercial et d’investissement", "Médiation et règlement amiable", "Clauses compromissoires dans les contrats", "Exécution ou contestation des sentences arbitrales"],
            ["Le contrat et sa clause de règlement des litiges", "Notifications de litige ou d’arbitrage", "Un résumé du litige et des montants", "Les noms de toutes les parties"],
        ),
        "es": (
            "Resolver conflictos fuera de los tribunales mediante arbitraje, mediación y otros métodos alternativos.",
            ["Arbitraje comercial y de inversiones", "Mediación y acuerdos negociados", "Cláusulas de arbitraje en contratos", "Ejecución o impugnación de laudos"],
            ["El contrato y su cláusula de resolución de conflictos", "Notificaciones de conflicto o de arbitraje", "Un resumen del conflicto y de las cuantías", "Los nombres de todas las partes"],
        ),
    },
    "ADMINISTRATIVE": {
        "fr": (
            "Les relations avec l’administration — autorisations, prestations, marchés publics et contestation des décisions administratives.",
            ["Recours contre des décisions administratives", "Licences et autorisations", "Prestations sociales et services publics", "Marchés publics", "Questions constitutionnelles et de droit public"],
            ["La décision ou le courrier de l’administration", "Votre demande et les pièces justificatives", "Tout délai de recours indiqué", "Les échanges antérieurs avec l’administration"],
        ),
        "es": (
            "Las relaciones con la administración: permisos, prestaciones, contratación pública e impugnación de decisiones administrativas.",
            ["Recursos contra decisiones administrativas", "Licencias y permisos", "Prestaciones sociales y servicios públicos", "Contratación pública", "Cuestiones constitucionales y de derecho público"],
            ["La resolución o carta de la administración", "Su solicitud y los documentos justificativos", "Cualquier plazo de recurso indicado", "La correspondencia previa con la administración"],
        ),
    },
    "BANKING_FINANCE": {
        "fr": (
            "Les financements, les opérations financières et la réglementation des banques et services financiers.",
            ["Prêts et sûretés", "Financement de projets et d’actifs", "Réglementation et conformité financières", "Paiements et fintech", "Litiges avec des établissements financiers"],
            ["Contrats de prêt ou de crédit", "Relevés et échanges avec l’établissement", "Un résumé de l’opération ou du problème", "Dates clés"],
        ),
        "es": (
            "Financiación, operaciones financieras y regulación de bancos y servicios financieros.",
            ["Préstamos y garantías", "Financiación de proyectos y de activos", "Regulación y cumplimiento financiero", "Pagos y fintech", "Conflictos con entidades financieras"],
            ["Contratos de préstamo o crédito", "Extractos y correspondencia con la entidad", "Un resumen de la operación o del problema", "Fechas clave"],
        ),
    },
    "HUMAN_RIGHTS": {
        "fr": (
            "Protéger les droits et libertés fondamentaux devant les juridictions nationales et les instances régionales ou internationales.",
            ["Discrimination et égalité", "Liberté d’expression et de réunion", "Détention et droit à un procès équitable", "Saisine des commissions et cours des droits de l’homme", "Droits des réfugiés et des minorités"],
            ["Une chronologie des faits", "Toute décision, lettre ou pièce de procédure", "Les noms des personnes ou organismes concernés", "Tout délai qui vous a été indiqué"],
        ),
        "es": (
            "Proteger los derechos y libertades fundamentales ante tribunales nacionales y órganos regionales o internacionales.",
            ["Discriminación e igualdad", "Libertad de expresión y de reunión", "Detención y derecho a un juicio justo", "Denuncias ante comisiones y tribunales de derechos humanos", "Derechos de refugiados y minorías"],
            ["Una cronología de lo ocurrido", "Cualquier resolución, carta o documento judicial", "Los nombres de las personas u organismos implicados", "Cualquier plazo que le hayan indicado"],
        ),
    },
}


def add_translations(apps, schema_editor):
    PracticeArea = apps.get_model("professionals", "PracticeArea")
    for area in PracticeArea.objects.filter(code__in=TRANSLATIONS):
        guide = dict(area.guide_translations or {})
        changed = False
        for language, (summary, matters, checklist) in TRANSLATIONS[area.code].items():
            if guide.get(language):
                continue
            guide[language] = {
                "summary": summary,
                "typical_matters": matters,
                "preparation_checklist": checklist,
            }
            changed = True
        if changed:
            area.guide_translations = guide
            area.save(update_fields=["guide_translations"])


class Migration(migrations.Migration):
    dependencies = [("professionals", "0011_directoryinquiry_ai_triage")]

    operations = [migrations.RunPython(add_translations, migrations.RunPython.noop)]
