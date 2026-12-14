"""Transactional emails in the recipient's language (English, French, Spanish).

Every email the platform sends is defined here, once per language, and sent with `send_email`,
which picks the recipient's preferred language from their profile (English when unknown).
Values that come from people (names, messages, firm names) are inserted as-is; only the
platform's own wording is translated. Dates use `format_when` so weekday and month names are
localized too.
"""

from datetime import datetime
from zoneinfo import ZoneInfo

from django.contrib.auth import get_user_model

from .services import dispatch_email

LANGUAGES = ("en", "fr", "es")
DEFAULT_LANGUAGE = "en"

# key -> language -> (subject, body). Placeholders use str.format names.
EMAILS: dict[str, dict[str, tuple[str, str]]] = {
    "platform.staff_added": {
        "en": (
            "You've joined the JusticeOS team",
            "{inviter} gave you platform access on JusticeOS ({roles}). "
            "Set your password or sign in here: {link}",
        ),
        "fr": (
            "Vous avez rejoint l'équipe JusticeOS",
            "{inviter} vous a donné un accès plateforme sur JusticeOS ({roles}). "
            "Définissez votre mot de passe ou connectez-vous ici : {link}",
        ),
        "es": (
            "Se ha unido al equipo de JusticeOS",
            "{inviter} le dio acceso a la plataforma JusticeOS ({roles}). "
            "Defina su contraseña o inicie sesión aquí: {link}",
        ),
    },
    "platform.staff_roles_changed": {
        "en": (
            "Your JusticeOS platform access changed",
            "A platform administrator changed your roles to: {roles}. Sign in: {link}",
        ),
        "fr": (
            "Votre accès à la plateforme JusticeOS a changé",
            "Un administrateur de la plateforme a modifié vos rôles : {roles}. Connexion : {link}",
        ),
        "es": (
            "Su acceso a la plataforma JusticeOS cambió",
            "Un administrador de la plataforma cambió sus roles a: {roles}. Inicie sesión: {link}",
        ),
    },
    "verification.status_changed": {
        "en": (
            "Your JusticeOS verification: {status}",
            'Your lawyer verification status is now "{status}". See what is done and what is '
            "left here: {link}",
        ),
        "fr": (
            "Votre vérification JusticeOS : {status}",
            "Le statut de vérification de votre profil d'avocat est maintenant « {status} ». "
            "Voyez ce qui est fait et ce qui reste ici : {link}",
        ),
        "es": (
            "Su verificación en JusticeOS: {status}",
            "El estado de verificación de su perfil de abogado es ahora «{status}». Vea lo que "
            "está hecho y lo que falta aquí: {link}",
        ),
    },
    "account.verify": {
        "en": (
            "Verify your JusticeOS email",
            "Confirm your email address by opening this link (it expires in 24 hours): {link}",
        ),
        "fr": (
            "Vérifiez votre adresse e-mail JusticeOS",
            "Confirmez votre adresse e-mail en ouvrant ce lien (il expire dans 24 heures) : {link}",
        ),
        "es": (
            "Verifique su correo electrónico de JusticeOS",
            "Confirme su dirección de correo abriendo este enlace (caduca en 24 horas): {link}",
        ),
    },
    "account.password_reset": {
        "en": (
            "Reset your JusticeOS password",
            "Choose a new password here (the link expires in 1 hour): {link}",
        ),
        "fr": (
            "Réinitialisez votre mot de passe JusticeOS",
            "Choisissez un nouveau mot de passe ici (le lien expire dans 1 heure) : {link}",
        ),
        "es": (
            "Restablezca su contraseña de JusticeOS",
            "Elija una nueva contraseña aquí (el enlace caduca en 1 hora): {link}",
        ),
    },
    "organization.member_added": {
        "en": (
            "You've been added to {organization} on JusticeOS",
            "{inviter} added you to {organization} as {role}. "
            "Set your password to get started: {link}",
        ),
        "fr": (
            "Vous avez été ajouté(e) à {organization} sur JusticeOS",
            "{inviter} vous a ajouté(e) à {organization} en tant que {role}. "
            "Définissez votre mot de passe pour commencer : {link}",
        ),
        "es": (
            "Le han añadido a {organization} en JusticeOS",
            "{inviter} le añadió a {organization} como {role}. "
            "Defina su contraseña para empezar: {link}",
        ),
    },
    "organization.member_added_direct": {
        "en": (
            "Your {organization} account on JusticeOS is ready",
            "{inviter} created your account at {organization} as {role}. Sign in with this email "
            "address and the temporary password your administrator gives you; you'll choose your "
            "own password straight away: {link}",
        ),
        "fr": (
            "Votre compte {organization} sur JusticeOS est prêt",
            "{inviter} a créé votre compte chez {organization} en tant que {role}. Connectez-vous "
            "avec cette adresse e-mail et le mot de passe temporaire remis par votre "
            "administrateur ; vous choisirez aussitôt votre propre mot de passe : {link}",
        ),
        "es": (
            "Su cuenta de {organization} en JusticeOS está lista",
            "{inviter} creó su cuenta en {organization} como {role}. Inicie sesión con este correo "
            "y la contraseña temporal que le dé su administrador; elegirá su propia contraseña "
            "enseguida: {link}",
        ),
    },
    "organization.invitation": {
        "en": (
            "{inviter} invited you to join {organization} on JusticeOS",
            "{inviter} invited you to join {organization} as {role}. Accept the invitation "
            "here (the link expires in 7 days): {link}",
        ),
        "fr": (
            "{inviter} vous invite à rejoindre {organization} sur JusticeOS",
            "{inviter} vous invite à rejoindre {organization} en tant que {role}. Acceptez "
            "l’invitation ici (le lien expire dans 7 jours) : {link}",
        ),
        "es": (
            "{inviter} le invitó a unirse a {organization} en JusticeOS",
            "{inviter} le invitó a unirse a {organization} como {role}. Acepte la invitación "
            "aquí (el enlace caduca en 7 días): {link}",
        ),
    },
    "invoice.issued": {
        "en": (
            "Invoice {number} from {firm}",
            "{firm} has issued invoice {number} for {amount}. "
            "Sign in to the JusticeOS client portal to view and pay it.",
        ),
        "fr": (
            "Facture {number} de {firm}",
            "{firm} a émis la facture {number} d’un montant de {amount}. "
            "Connectez-vous au portail client JusticeOS pour la consulter et la régler.",
        ),
        "es": (
            "Factura {number} de {firm}",
            "{firm} ha emitido la factura {number} por {amount}. "
            "Inicie sesión en el portal de clientes de JusticeOS para verla y pagarla.",
        ),
    },
    "inquiry.received": {
        "en": (
            "{urgent}New consultation request from {name}",
            "{name} ({contact}) contacted you through the JusticeOS directory.\n\n"
            "{details}\n{message}\n\nRun the conflict check in JusticeOS before accepting.",
        ),
        "fr": (
            "{urgent}Nouvelle demande de consultation de {name}",
            "{name} ({contact}) vous a contacté(e) via l’annuaire JusticeOS.\n\n"
            "{details}\n{message}\n\n"
            "Effectuez la vérification des conflits d’intérêts dans JusticeOS avant d’accepter.",
        ),
        "es": (
            "{urgent}Nueva solicitud de consulta de {name}",
            "{name} ({contact}) le contactó a través del directorio de JusticeOS.\n\n"
            "{details}\n{message}\n\n"
            "Realice la verificación de conflictos en JusticeOS antes de aceptar.",
        ),
    },
    "inquiry.accepted": {
        "en": (
            "{firm} added you as a client on JusticeOS",
            "{firm} has accepted your consultation request and added you as a client. Sign in "
            "to the client portal to see anything they share with you.",
        ),
        "fr": (
            "{firm} vous a ajouté(e) comme client sur JusticeOS",
            "{firm} a accepté votre demande de consultation et vous a ajouté(e) comme client. "
            "Connectez-vous au portail client pour voir ce qui est partagé avec vous.",
        ),
        "es": (
            "{firm} le añadió como cliente en JusticeOS",
            "{firm} aceptó su solicitud de consulta y le añadió como cliente. Inicie sesión en "
            "el portal de clientes para ver lo que compartan con usted.",
        ),
    },
    "inquiry.declined": {
        "en": (
            "Your consultation request to {firm}",
            "{firm} is unable to take on your request at this time. This is not a judgment on "
            "the merits of your matter. You can search the JusticeOS directory for other "
            "professionals. Time limits may apply to legal claims, so please seek advice "
            "promptly.",
        ),
        "fr": (
            "Votre demande de consultation auprès de {firm}",
            "{firm} n’est pas en mesure de donner suite à votre demande pour le moment. Ce "
            "n’est pas un jugement sur le fond de votre affaire. Vous pouvez rechercher d’autres "
            "professionnels dans l’annuaire JusticeOS. Des délais peuvent s’appliquer aux "
            "actions en justice : consultez rapidement.",
        ),
        "es": (
            "Su solicitud de consulta a {firm}",
            "{firm} no puede atender su solicitud en este momento. No es una valoración del "
            "fondo de su asunto. Puede buscar otros profesionales en el directorio de "
            "JusticeOS. Pueden aplicarse plazos a las acciones legales, así que busque "
            "asesoramiento cuanto antes.",
        ),
    },
    "task.assigned": {
        "en": (
            "New task assigned: {title}",
            "{assigner} assigned you a task in JusticeOS: {title}",
        ),
        "fr": (
            "Nouvelle tâche assignée : {title}",
            "{assigner} vous a assigné une tâche dans JusticeOS : {title}",
        ),
        "es": (
            "Nueva tarea asignada: {title}",
            "{assigner} le asignó una tarea en JusticeOS: {title}",
        ),
    },
    "booking.confirmed": {
        "en": (
            "Consultation confirmed: {when}",
            "Your {minutes}-minute consultation with {host} is confirmed for {when}.\n\n"
            "How to join ({location}): {detail}",
        ),
        "fr": (
            "Consultation confirmée : {when}",
            "Votre consultation de {minutes} minutes avec {host} est confirmée pour le "
            "{when}.\n\nComment participer ({location}) : {detail}",
        ),
        "es": (
            "Consulta confirmada: {when}",
            "Su consulta de {minutes} minutos con {host} está confirmada para el {when}.\n\n"
            "Cómo participar ({location}): {detail}",
        ),
    },
    "booking.new": {
        "en": (
            "New consultation booked: {name}, {when}",
            "{name} ({contact}) booked a {location} consultation for {when}.\n\n{message}",
        ),
        "fr": (
            "Nouvelle consultation réservée : {name}, {when}",
            "{name} ({contact}) a réservé une consultation ({location}) pour le {when}.\n\n"
            "{message}",
        ),
        "es": (
            "Nueva consulta reservada: {name}, {when}",
            "{name} ({contact}) reservó una consulta ({location}) para el {when}.\n\n{message}",
        ),
    },
    "booking.cancelled": {
        "en": (
            "Consultation cancelled: {when}",
            "The consultation on {when} was cancelled. {reason}",
        ),
        "fr": (
            "Consultation annulée : {when}",
            "La consultation du {when} a été annulée. {reason}",
        ),
        "es": (
            "Consulta cancelada: {when}",
            "La consulta del {when} fue cancelada. {reason}",
        ),
    },
    "client.account_connected": {
        "en": (
            "{firm} connected your JusticeOS account",
            "{firm} connected your account to their client file using the code you gave them. "
            "You'll see what they share with you in your client portal. If you don't recognise "
            "this firm, disconnect it from your portal.",
        ),
        "fr": (
            "{firm} a connecté votre compte JusticeOS",
            "{firm} a connecté votre compte à son dossier client avec le code que vous lui avez "
            "donné. Vous verrez ce qu’il partage avec vous dans votre portail client. Si vous ne "
            "connaissez pas ce cabinet, déconnectez-le depuis votre portail.",
        ),
        "es": (
            "{firm} conectó su cuenta de JusticeOS",
            "{firm} conectó su cuenta a su expediente de cliente con el código que usted le dio. "
            "Verá lo que comparta con usted en su portal de clientes. Si no reconoce este "
            "despacho, desconéctelo desde su portal.",
        ),
    },
    "contract.sent": {
        "en": (
            "{firm} sent you a contract to sign: {title}",
            '{firm} sent you "{title}" to review and sign electronically. Sign in to your '
            "JusticeOS client portal to read it, then sign or decline.",
        ),
        "fr": (
            "{firm} vous a envoyé un contrat à signer : {title}",
            "{firm} vous a envoyé « {title} » à relire et à signer électroniquement. Connectez-"
            "vous à votre portail client JusticeOS pour le lire, puis le signer ou le refuser.",
        ),
        "es": (
            "{firm} le envió un contrato para firmar: {title}",
            "{firm} le envió «{title}» para revisar y firmar electrónicamente. Inicie sesión en "
            "su portal de clientes de JusticeOS para leerlo y luego firmarlo o rechazarlo.",
        ),
    },
    "contract.completed": {
        "en": (
            "Signed by everyone: {title}",
            '"{title}" has been signed by everyone. The signed PDF, with its signature '
            "certificate, is available in JusticeOS.",
        ),
        "fr": (
            "Signé par tous : {title}",
            "« {title} » a été signé par toutes les parties. Le PDF signé, avec son certificat "
            "de signature, est disponible dans JusticeOS.",
        ),
        "es": (
            "Firmado por todos: {title}",
            "«{title}» fue firmado por todas las partes. El PDF firmado, con su certificado de "
            "firma, está disponible en JusticeOS.",
        ),
    },
    "contract.declined": {
        "en": (
            "{name} declined {title}",
            '{name} declined to sign "{title}". Open the contract in JusticeOS to see their '
            "reason and prepare a new version if needed.",
        ),
        "fr": (
            "{name} a refusé {title}",
            "{name} a refusé de signer « {title} ». Ouvrez le contrat dans JusticeOS pour voir "
            "le motif et préparer une nouvelle version si besoin.",
        ),
        "es": (
            "{name} rechazó {title}",
            "{name} rechazó firmar «{title}». Abra el contrato en JusticeOS para ver el motivo y "
            "preparar una nueva versión si es necesario.",
        ),
    },
    "deadline.reminder": {
        "en": (
            "Deadline reminder: {title}",
            "'{title}' for matter {matter} is due on {due}.",
        ),
        "fr": (
            "Rappel d’échéance : {title}",
            "« {title} » pour le dossier {matter} arrive à échéance le {due}.",
        ),
        "es": (
            "Recordatorio de plazo: {title}",
            "«{title}» del asunto {matter} vence el {due}.",
        ),
    },
}

# Short platform terms used inside emails.
TERMS: dict[str, dict[str, str]] = {
    "urgent_prefix": {"en": "URGENT: ", "fr": "URGENT : ", "es": "URGENTE: "},
    "label.area": {"en": "Area", "fr": "Domaine", "es": "Área"},
    "label.urgency": {"en": "Urgency", "fr": "Urgence", "es": "Urgencia"},
    "label.deadline": {
        "en": "Deadline mentioned",
        "fr": "Échéance mentionnée",
        "es": "Plazo mencionado",
    },
    "urgency.ROUTINE": {"en": "No set deadline", "fr": "Pas d’échéance", "es": "Sin plazo fijo"},
    "urgency.SOON": {
        "en": "Within a few weeks",
        "fr": "Dans les prochaines semaines",
        "es": "En las próximas semanas",
    },
    "urgency.URGENT": {"en": "Urgent (days)", "fr": "Urgent (jours)", "es": "Urgente (días)"},
    "location.TEAMS": {"en": "Microsoft Teams", "fr": "Microsoft Teams", "es": "Microsoft Teams"},
    "location.ZOOM": {"en": "Zoom", "fr": "Zoom", "es": "Zoom"},
    "location.GOOGLE_MEET": {"en": "Google Meet", "fr": "Google Meet", "es": "Google Meet"},
    "location.PHONE": {"en": "Phone call", "fr": "Appel téléphonique", "es": "Llamada"},
    "location.IN_PERSON": {"en": "In person", "fr": "En personne", "es": "En persona"},
    "location.OTHER": {"en": "Other", "fr": "Autre", "es": "Otro"},
}

_WEEKDAYS = {
    "fr": ("lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche"),
    "es": ("lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"),
}
_MONTHS = {
    "fr": (
        "janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre",
        "octobre", "novembre", "décembre",
    ),
    "es": (
        "enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre",
        "octubre", "noviembre", "diciembre",
    ),
}  # fmt: skip


def frontend_link(path: str, **query: str) -> str:
    """Absolute link into the web app for emails, e.g. frontend_link("/join", token=...)."""
    from urllib.parse import urlencode

    from django.conf import settings

    base = getattr(settings, "FRONTEND_BASE_URL", "http://localhost:3000").rstrip("/")
    return f"{base}{path}" + (f"?{urlencode(query)}" if query else "")


def normalize_language(code: str | None) -> str:
    base = (code or "").split("-")[0].lower()
    return base if base in LANGUAGES else DEFAULT_LANGUAGE


def language_for_user(user) -> str:
    """The user's preferred language from their profile, else English."""
    profile = getattr(user, "profile", None) if user is not None else None
    try:
        code = profile.language.code if profile and profile.language_id else None
    except Exception:  # a missing profile row raises RelatedObjectDoesNotExist
        code = None
    return normalize_language(code)


def language_for_email(email: str) -> str:
    """For recipients known only by address (portal users, prospects): their account's
    language when the address belongs to one, else English."""
    user = (
        get_user_model()
        .objects.select_related("profile__language")
        .filter(email__iexact=email)
        .first()
    )
    return language_for_user(user) if user else DEFAULT_LANGUAGE


def term(key: str, language: str) -> str:
    values = TERMS[key]
    return values.get(language) or values[DEFAULT_LANGUAGE]


def format_when(moment: datetime, tz_name: str, language: str) -> str:
    """'Monday 07 December 2026, 10:00 (Europe/Paris)' / 'lundi 7 décembre 2026, 10:00 (...)'."""
    try:
        zone = ZoneInfo(tz_name)
    except Exception:
        zone, tz_name = ZoneInfo("UTC"), "UTC"
    local = moment.astimezone(zone)
    if language in _WEEKDAYS:
        weekday = _WEEKDAYS[language][local.weekday()]
        month = _MONTHS[language][local.month - 1]
        return f"{weekday} {local.day} {month} {local.year}, {local:%H:%M} ({tz_name})"
    return f"{local:%A %d %B %Y, %H:%M} ({tz_name})"


def render_email(key: str, language: str, **params) -> tuple[str, str]:
    templates = EMAILS[key]
    subject, body = templates.get(language) or templates[DEFAULT_LANGUAGE]
    return subject.format(**params), body.format(**params).strip()


def send_email(*, key: str, user=None, recipient: str = "", language: str = "", **params) -> None:
    """Renders `key` in the recipient's language and queues it. Pass `user` when known;
    otherwise `recipient` (the address) and the language is looked up from it."""
    address = recipient or getattr(user, "email", "")
    if not address:
        return
    language = normalize_language(
        language or (language_for_user(user) if user else language_for_email(address))
    )
    subject, body = render_email(key, language, **params)
    dispatch_email(recipient=address, subject=subject, body=body)
