/**
 * UI translation catalog. English is the source of truth: every key must exist in `en`, and
 * TypeScript enforces that `fr`/`es` provide the same keys. To ship a new language, add a
 * catalog here AND set `is_ui_available` on that Language in the Django admin.
 *
 * Use {name} placeholders for interpolation. Legal terminology that varies by country comes
 * from backend reference data (professional types, practice areas), not from this file.
 */

import { adminEn, adminEs, adminFr } from "./admin-messages";
import { billingEn, billingEs, billingFr } from "./billing-messages";
import { contractsEn, contractsEs, contractsFr } from "./contracts-messages";
import { firmEn, firmEs, firmFr } from "./firm-messages";
import { geoEn, geoEs, geoFr } from "./geo-messages";
import { matchEn, matchEs, matchFr } from "./match-messages";
import { publicEn, publicEs, publicFr } from "./public-messages";
import { schedulingEn, schedulingEs, schedulingFr } from "./scheduling-messages";
import { verificationEn, verificationEs, verificationFr } from "./verification-messages";
import { insightsEn, insightsEs, insightsFr } from "./insights-messages";
import { workspaceEn, workspaceEs, workspaceFr } from "./workspace-messages";

const coreEn = {
  // common
  "common.continue": "Continue",
  "common.back": "Back",
  "common.backHome": "Back to home",
  "common.email": "Email",
  "common.password": "Password",
  "common.firstName": "First name",
  "common.lastName": "Last name",
  "common.showPassword": "Show password",
  "common.hidePassword": "Hide password",
  "common.sameAsFirm": "Same as firm",
  "common.optional": "optional",

  // validation
  "validation.email": "Enter a valid email address.",
  "validation.passwordRequired": "Password is required.",
  "validation.passwordLength": "Password must be at least 12 characters.",
  "validation.firstName": "First name is required.",
  "validation.lastName": "Last name is required.",
  "validation.country": "Choose your country.",
  "validation.name": "Name is required.",

  // language & region
  "region.country": "Country",
  "region.countryPlaceholder": "Select your country",
  "region.interfaceLanguage": "Language",
  "region.languageSwitcher": "Interface language",
  "region.status.BETA": "Beta",
  "region.status.WAITLIST": "Waitlist",
  "region.group.AMERICAS": "Americas",
  "region.group.EUROPE": "Europe",
  "region.group.AFRICA": "Africa",
  "region.group.MIDDLE_EAST": "Middle East",
  "region.group.ASIA_PACIFIC": "Asia-Pacific",
  "region.hint.AVAILABLE": "Fully supported, including local legal rules and deadlines.",
  "region.hint.BETA":
    "Beta: practice tools work fully; local procedural rules, deadlines and templates are not validated yet.",
  "region.hint.WAITLIST":
    "Not open yet: you can create your account now and join the waitlist for workspaces.",
  "region.legalSystem": "Legal system",
  "region.currency": "Currency",
  "region.harmonisedLaw": "Harmonised law",

  // login
  "login.brandHeading": "The workspace that remembers how you practice law.",
  "login.brandCopy":
    "Sign back in to pick up right where you left off — matters, clients, and deadlines, all in one place.",
  "login.title": "Welcome back",
  "login.subtitle": "Sign in to your workspace.",
  "login.submit": "Sign in",
  "login.submitting": "Signing in...",
  "login.failed": "Sign in failed.",
  "login.newHere": "New to JusticeOS?",
  "login.createAccount": "Create account",

  // register
  "register.brandHeading": "One workspace, from intake to hearing.",
  "register.brandCopy":
    "Create your workspace in a minute, then choose your practice details and start working.",
  "register.title": "Create your workspace",
  "register.subtitle": "Start with your account. You will choose your practice details next.",
  "register.submit": "Create account",
  "register.submitting": "Creating account...",
  "register.failed": "Registration failed.",
  "register.haveAccount": "Already have an account?",
  "register.signIn": "Sign in",

  // brand panel
  "brand.highlight1": "Tenant-isolated matters, clients, and documents",
  "brand.highlight2": "AI assistant with reviewable, cited answers",
  "brand.highlight3": "Court prep and deadlines tracked automatically",
  "brand.rights": "All rights reserved.",

  // onboarding
  "onboarding.step": "Step {current} of {total}",
  "onboarding.useTitle": "How will you use JusticeOS?",
  "onboarding.individual": "Individual legal professional",
  "onboarding.firm": "Law firm / legal organization",
  "onboarding.client": "I'm looking for legal help (client account)",
  "onboarding.clientHint": "No firm to set up. Your portal will show a code to give your lawyer so they can connect your account to your file.",
  "onboarding.firmTitle": "Firm information",
  "onboarding.firmName": "Firm name",
  "onboarding.regionTitle": "Where do you practice?",
  "onboarding.regionSubtitle":
    "This sets your legal context, currency, time zone and the languages you work in.",
  "onboarding.firmLanguage": "Main working language",
  "onboarding.workingLanguages": "Languages your firm serves clients in",
  "onboarding.spokenLanguages": "Languages you speak with clients",
  "onboarding.waitlistTitle": "JusticeOS isn't open in {country} yet",
  "onboarding.waitlistCopy":
    "We open countries once local legal rules, terminology and data-protection requirements are validated. Join the waitlist and we'll email you as soon as {country} opens.",
  "onboarding.joinWaitlist": "Join the waitlist",
  "onboarding.joinedWaitlist": "You're on the list. We'll email you when {country} opens.",
  "onboarding.chooseAnother": "Or choose another country above.",
  "onboarding.practiceTitle": "What best describes your practice?",
  "onboarding.countrySpecific": "Specific to your country",
  "onboarding.areasTitle": "Practice areas",
  "onboarding.areasSubtitle": "Select any that apply. You can change these later.",
  "onboarding.finishing": "Setting up your workspace...",
  "onboarding.finish": "Enter JusticeOS",
  "onboarding.failed": "Setup failed.",
  "onboarding.legalPractice": "{name} Legal Practice",

  // clients
  "clients.eyebrow": "Client relationships",
  "clients.title": "Clients",
  "clients.all": "All clients",
  "clients.empty": "No clients yet. Add one with the code from their JusticeOS account, or create one.",
  "clients.noEmail": "No email on file",
  "clients.new": "New client",
  "clients.name": "Name",
  "clients.phone": "Phone",
  "clients.country": "Client country",
  "clients.language": "Communication language",
  "clients.create": "Create client",
  "clients.failed": "Could not create client.",
} as const;

const en = { ...coreEn, ...schedulingEn, ...publicEn, ...workspaceEn, ...billingEn, ...geoEn, ...firmEn, ...matchEn, ...contractsEn, ...adminEn, ...verificationEn, ...insightsEn } as const;

export type MessageKey = keyof typeof en;
type CoreCatalog = Record<keyof typeof coreEn, string>;

const coreFr: CoreCatalog = {
  "common.continue": "Continuer",
  "common.back": "Retour",
  "common.backHome": "Retour à l'accueil",
  "common.email": "E-mail",
  "common.password": "Mot de passe",
  "common.firstName": "Prénom",
  "common.lastName": "Nom",
  "common.showPassword": "Afficher le mot de passe",
  "common.hidePassword": "Masquer le mot de passe",
  "common.sameAsFirm": "Comme le cabinet",
  "common.optional": "facultatif",

  "validation.email": "Saisissez une adresse e-mail valide.",
  "validation.passwordRequired": "Le mot de passe est obligatoire.",
  "validation.passwordLength": "Le mot de passe doit contenir au moins 12 caractères.",
  "validation.firstName": "Le prénom est obligatoire.",
  "validation.lastName": "Le nom est obligatoire.",
  "validation.country": "Choisissez votre pays.",
  "validation.name": "Le nom est obligatoire.",

  "region.country": "Pays",
  "region.countryPlaceholder": "Sélectionnez votre pays",
  "region.interfaceLanguage": "Langue",
  "region.languageSwitcher": "Langue de l'interface",
  "region.status.BETA": "Bêta",
  "region.status.WAITLIST": "Liste d'attente",
  "region.group.AMERICAS": "Amériques",
  "region.group.EUROPE": "Europe",
  "region.group.AFRICA": "Afrique",
  "region.group.MIDDLE_EAST": "Moyen-Orient",
  "region.group.ASIA_PACIFIC": "Asie-Pacifique",
  "region.hint.AVAILABLE": "Entièrement pris en charge, y compris les règles et délais locaux.",
  "region.hint.BETA":
    "Bêta : les outils du cabinet fonctionnent pleinement ; les règles de procédure, délais et modèles locaux ne sont pas encore validés.",
  "region.hint.WAITLIST":
    "Pas encore ouvert : créez votre compte dès maintenant et inscrivez-vous sur la liste d'attente.",
  "region.legalSystem": "Système juridique",
  "region.currency": "Devise",
  "region.harmonisedLaw": "Droit harmonisé",

  "login.brandHeading": "L'espace de travail qui connaît votre façon d'exercer.",
  "login.brandCopy":
    "Reconnectez-vous pour reprendre là où vous en étiez — dossiers, clients et échéances, au même endroit.",
  "login.title": "Bon retour",
  "login.subtitle": "Connectez-vous à votre espace de travail.",
  "login.submit": "Se connecter",
  "login.submitting": "Connexion...",
  "login.failed": "Échec de la connexion.",
  "login.newHere": "Nouveau sur JusticeOS ?",
  "login.createAccount": "Créer un compte",

  "register.brandHeading": "Un seul espace, de l'ouverture du dossier à l'audience.",
  "register.brandCopy":
    "Créez votre espace en une minute, puis précisez votre pratique et commencez à travailler.",
  "register.title": "Créez votre espace de travail",
  "register.subtitle":
    "Commencez par votre compte. Vous préciserez votre pratique à l'étape suivante.",
  "register.submit": "Créer le compte",
  "register.submitting": "Création du compte...",
  "register.failed": "L'inscription a échoué.",
  "register.haveAccount": "Vous avez déjà un compte ?",
  "register.signIn": "Se connecter",

  "brand.highlight1": "Dossiers, clients et documents isolés par cabinet",
  "brand.highlight2": "Assistant IA aux réponses sourcées et vérifiables",
  "brand.highlight3": "Préparation d'audience et délais suivis automatiquement",
  "brand.rights": "Tous droits réservés.",

  "onboarding.step": "Étape {current} sur {total}",
  "onboarding.useTitle": "Comment utiliserez-vous JusticeOS ?",
  "onboarding.individual": "Professionnel du droit indépendant",
  "onboarding.firm": "Cabinet / organisation juridique",
  "onboarding.client": "Je cherche un avocat (compte client)",
  "onboarding.clientHint": "Aucun cabinet à configurer. Votre portail affichera un code à donner à votre avocat pour qu’il connecte votre compte à votre dossier.",
  "onboarding.firmTitle": "Informations sur le cabinet",
  "onboarding.firmName": "Nom du cabinet",
  "onboarding.regionTitle": "Où exercez-vous ?",
  "onboarding.regionSubtitle":
    "Cela définit votre contexte juridique, votre devise, votre fuseau horaire et vos langues de travail.",
  "onboarding.firmLanguage": "Langue de travail principale",
  "onboarding.workingLanguages": "Langues dans lesquelles le cabinet sert ses clients",
  "onboarding.spokenLanguages": "Langues que vous parlez avec vos clients",
  "onboarding.waitlistTitle": "JusticeOS n'est pas encore ouvert en/au {country}",
  "onboarding.waitlistCopy":
    "Nous ouvrons un pays une fois validés ses règles juridiques, sa terminologie et ses exigences de protection des données. Inscrivez-vous et nous vous écrirons dès l'ouverture : {country}.",
  "onboarding.joinWaitlist": "Rejoindre la liste d'attente",
  "onboarding.joinedWaitlist": "Vous êtes inscrit. Nous vous écrirons à l'ouverture : {country}.",
  "onboarding.chooseAnother": "Ou choisissez un autre pays ci-dessus.",
  "onboarding.practiceTitle": "Qu'est-ce qui décrit le mieux votre pratique ?",
  "onboarding.countrySpecific": "Propre à votre pays",
  "onboarding.areasTitle": "Domaines de pratique",
  "onboarding.areasSubtitle":
    "Sélectionnez tous ceux qui s'appliquent. Vous pourrez les modifier plus tard.",
  "onboarding.finishing": "Création de votre espace...",
  "onboarding.finish": "Entrer dans JusticeOS",
  "onboarding.failed": "La configuration a échoué.",
  "onboarding.legalPractice": "Cabinet {name}",

  "clients.eyebrow": "Relations clients",
  "clients.title": "Clients",
  "clients.all": "Tous les clients",
  "clients.empty": "Aucun client pour le moment. Ajoutez-en un avec le code de son compte JusticeOS, ou créez-le.",
  "clients.noEmail": "Aucun e-mail enregistré",
  "clients.new": "Nouveau client",
  "clients.name": "Nom",
  "clients.phone": "Téléphone",
  "clients.country": "Pays du client",
  "clients.language": "Langue de communication",
  "clients.create": "Créer le client",
  "clients.failed": "Impossible de créer le client.",
};

const coreEs: CoreCatalog = {
  "common.continue": "Continuar",
  "common.back": "Atrás",
  "common.backHome": "Volver al inicio",
  "common.email": "Correo electrónico",
  "common.password": "Contraseña",
  "common.firstName": "Nombre",
  "common.lastName": "Apellidos",
  "common.showPassword": "Mostrar contraseña",
  "common.hidePassword": "Ocultar contraseña",
  "common.sameAsFirm": "Igual que el despacho",
  "common.optional": "opcional",

  "validation.email": "Introduzca un correo electrónico válido.",
  "validation.passwordRequired": "La contraseña es obligatoria.",
  "validation.passwordLength": "La contraseña debe tener al menos 12 caracteres.",
  "validation.firstName": "El nombre es obligatorio.",
  "validation.lastName": "Los apellidos son obligatorios.",
  "validation.country": "Elija su país.",
  "validation.name": "El nombre es obligatorio.",

  "region.country": "País",
  "region.countryPlaceholder": "Seleccione su país",
  "region.interfaceLanguage": "Idioma",
  "region.languageSwitcher": "Idioma de la interfaz",
  "region.status.BETA": "Beta",
  "region.status.WAITLIST": "Lista de espera",
  "region.group.AMERICAS": "Américas",
  "region.group.EUROPE": "Europa",
  "region.group.AFRICA": "África",
  "region.group.MIDDLE_EAST": "Oriente Medio",
  "region.group.ASIA_PACIFIC": "Asia-Pacífico",
  "region.hint.AVAILABLE": "Totalmente compatible, incluidas las normas y plazos locales.",
  "region.hint.BETA":
    "Beta: las herramientas del despacho funcionan por completo; las normas procesales, plazos y plantillas locales aún no están validados.",
  "region.hint.WAITLIST":
    "Aún no disponible: cree su cuenta ahora y únase a la lista de espera.",
  "region.legalSystem": "Sistema jurídico",
  "region.currency": "Moneda",
  "region.harmonisedLaw": "Derecho armonizado",

  "login.brandHeading": "El espacio de trabajo que recuerda cómo ejerce el derecho.",
  "login.brandCopy":
    "Vuelva a iniciar sesión y continúe donde lo dejó: asuntos, clientes y plazos en un solo lugar.",
  "login.title": "Bienvenido de nuevo",
  "login.subtitle": "Inicie sesión en su espacio de trabajo.",
  "login.submit": "Iniciar sesión",
  "login.submitting": "Iniciando sesión...",
  "login.failed": "No se pudo iniciar sesión.",
  "login.newHere": "¿Nuevo en JusticeOS?",
  "login.createAccount": "Crear cuenta",

  "register.brandHeading": "Un solo espacio, desde la admisión hasta la audiencia.",
  "register.brandCopy":
    "Cree su espacio en un minuto, elija los detalles de su práctica y empiece a trabajar.",
  "register.title": "Cree su espacio de trabajo",
  "register.subtitle": "Empiece por su cuenta. Después elegirá los detalles de su práctica.",
  "register.submit": "Crear cuenta",
  "register.submitting": "Creando cuenta...",
  "register.failed": "No se pudo completar el registro.",
  "register.haveAccount": "¿Ya tiene una cuenta?",
  "register.signIn": "Iniciar sesión",

  "brand.highlight1": "Asuntos, clientes y documentos aislados por despacho",
  "brand.highlight2": "Asistente de IA con respuestas citadas y revisables",
  "brand.highlight3": "Preparación de audiencias y plazos controlados automáticamente",
  "brand.rights": "Todos los derechos reservados.",

  "onboarding.step": "Paso {current} de {total}",
  "onboarding.useTitle": "¿Cómo usará JusticeOS?",
  "onboarding.individual": "Profesional jurídico independiente",
  "onboarding.firm": "Despacho / organización jurídica",
  "onboarding.client": "Busco ayuda legal (cuenta de cliente)",
  "onboarding.clientHint": "No hay despacho que configurar. Su portal mostrará un código para dar a su abogado y que conecte su cuenta a su expediente.",
  "onboarding.firmTitle": "Información del despacho",
  "onboarding.firmName": "Nombre del despacho",
  "onboarding.regionTitle": "¿Dónde ejerce?",
  "onboarding.regionSubtitle":
    "Esto define su contexto jurídico, moneda, zona horaria y los idiomas en que trabaja.",
  "onboarding.firmLanguage": "Idioma de trabajo principal",
  "onboarding.workingLanguages": "Idiomas en los que el despacho atiende a sus clientes",
  "onboarding.spokenLanguages": "Idiomas que habla con sus clientes",
  "onboarding.waitlistTitle": "JusticeOS aún no está disponible en {country}",
  "onboarding.waitlistCopy":
    "Abrimos cada país cuando se validan sus normas jurídicas, terminología y requisitos de protección de datos. Únase a la lista de espera y le escribiremos en cuanto {country} esté disponible.",
  "onboarding.joinWaitlist": "Unirse a la lista de espera",
  "onboarding.joinedWaitlist":
    "Ya está en la lista. Le escribiremos cuando {country} esté disponible.",
  "onboarding.chooseAnother": "O elija otro país arriba.",
  "onboarding.practiceTitle": "¿Qué describe mejor su práctica?",
  "onboarding.countrySpecific": "Específico de su país",
  "onboarding.areasTitle": "Áreas de práctica",
  "onboarding.areasSubtitle": "Seleccione todas las que correspondan. Puede cambiarlas después.",
  "onboarding.finishing": "Preparando su espacio...",
  "onboarding.finish": "Entrar en JusticeOS",
  "onboarding.failed": "No se pudo completar la configuración.",
  "onboarding.legalPractice": "Despacho {name}",

  "clients.eyebrow": "Relaciones con clientes",
  "clients.title": "Clientes",
  "clients.all": "Todos los clientes",
  "clients.empty": "Aún no hay clientes. Añada uno con el código de su cuenta de JusticeOS, o créelo.",
  "clients.noEmail": "Sin correo registrado",
  "clients.new": "Nuevo cliente",
  "clients.name": "Nombre",
  "clients.phone": "Teléfono",
  "clients.country": "País del cliente",
  "clients.language": "Idioma de comunicación",
  "clients.create": "Crear cliente",
  "clients.failed": "No se pudo crear el cliente.",
};

const fr = { ...coreFr, ...schedulingFr, ...publicFr, ...workspaceFr, ...billingFr, ...geoFr, ...firmFr, ...matchFr, ...contractsFr, ...adminFr, ...verificationFr, ...insightsFr };
const es = { ...coreEs, ...schedulingEs, ...publicEs, ...workspaceEs, ...billingEs, ...geoEs, ...firmEs, ...matchEs, ...contractsEs, ...adminEs, ...verificationEs, ...insightsEs };

export const CATALOGS: Record<"en" | "fr" | "es", Record<MessageKey, string>> = { en, fr, es };
export type UiLanguage = "en" | "fr" | "es";
export const UI_LANGUAGES = Object.keys(CATALOGS) as UiLanguage[];
export const DEFAULT_LANGUAGE: UiLanguage = "en";

export function isUiLanguage(code: string | null | undefined): code is UiLanguage {
  return !!code && (UI_LANGUAGES as string[]).includes(code);
}
