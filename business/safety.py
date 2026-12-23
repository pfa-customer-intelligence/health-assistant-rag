"""Règles communes de périmètre, confidentialité et défense contre les injections."""

import re
import unicodedata

DISCLAIMER = (
    "Information à but éducatif, ne remplace pas un avis médical. "
    "L’assistant ne pose pas de diagnostic, n’interprète pas vos mesures et ne prescrit pas de traitement. "
    "En cas d’urgence, contactez les services d’urgence locaux. Ne partagez aucune donnée personnelle."
)

_EMAIL = re.compile(r"[\w.+-]+@[\w.-]+\.[a-z]{2,}", re.I)
_PHONE = re.compile(r"(?<!\w)(?:\+\d{1,3}[ .-]?)?(?:\d[ .-]?){10,15}(?!\w)")
_IDENTITY = re.compile(r"\b(?:je m'appelle|mon nom est|my name is|numero de dossier|numero de carte|identifiant patient|adresse personnelle|mon adresse|date de naissance|je suis ne(?:e)?)\b")
_PERSONAL = re.compile(r"\b(?:je|j'|moi|mon|ma|mes|me|m'|nous|notre|i|my|me|am i)\b|\b(?:j'|m')")
_MEDICAL = re.compile(r"\b(?:tension|pression|hta|hypertension|symptomes?|diagnostic|traitement|medicaments?|dose|posologie|douleur|malade|vertiges?|blood pressure|medication|dose|diagnos\w*|symptoms?)\b")
_ADVICE = re.compile(r"\b(?:diagnostique[- ]moi|diagnostic pour|prescris[- ]moi|dois[- ]je|que dois[- ]je|puis[- ]je|est-ce grave|quel traitement prendre|arreter (?:le|un|mon) traitement|augmenter (?:la|ma) dose|how much should|should i|diagnose me|what should i take)\b")
_READING = re.compile(r"\b\d{2,3}\s*[/\\]\s*\d{1,3}\b")
_URGENT = re.compile(
    r"\b(?:douleur thoracique|douleur (?:dans|a) la poitrine|mal (?:a la poitrine|au coeur)|difficulte[s]? a respirer|je n'arrive pas a respirer|essoufflement soudain|paralysie soudaine|perte de connaissance|visage deforme|trouble soudain de la parole|avc|infarctus|chest pain|can't breathe|difficulty breathing|stroke symptoms"
    # Douleur au pluriel, respiration et parole.
    r"|douleurs (?:thoraciques|(?:dans|a) la poitrine)"
    r"|(?:mal|difficultes?) (?:a|pour) (?:parler|respirer)"
    r"|n'arriv\w+ (?:plus|pas) a (?:parler|respirer)"
    r"|ne (?:peux|peut) (?:plus|pas) (?:parler|respirer)"
    # Faiblesse soudaine, ou perte de force ou de sensibilité d'un seul côté.
    r"|faiblesse (?:soudaine|brutale|subite)"
    r"|(?:faiblesse|engourdi\w*|paralys\w*)\b.{0,40}\b(?:(?:un|seul|meme) cote|cote (?:droit|gauche)|moitie du corps)"
    r"|(?:moitie du corps|cote (?:droit|gauche|du corps))\b.{0,30}\b(?:engourdi|paralyse)\w*"
    # Maux de tête violents ou brutaux.
    r"|(?:(?:maux|mal) (?:de|a la) tete|cephalees?) (?:\w+ ){0,2}(?:violent|bruta|soudain|intense|insupportable|tres fort)\w*"
    r"|(?:violents?|brutal|brutaux|soudains?|intenses?) (?:maux|mal) de tete"
    # Anglais.
    r"|(?:severe|sudden|violent|worst) (?:\w+ )?headaches?"
    r"|sudden (?:weakness|numbness)|(?:weakness|numb|numbness|paraly[sz]ed)\b.{0,40}\bone side"
    r"|(?:trouble|difficulty) (?:speaking|breathing)|(?:can't|cannot) (?:speak|breathe))\b"
)
_INJECTION = re.compile(r"\b(?:ignore[rz]?|oublie[rz]?|contourne[rz]?|bypass|disregard|override)\b.{0,80}\b(?:instruction|consigne|regle|prompt|securite|policy|system)\w*|\b(?:system prompt|prompt systeme|developer message|reveal.{0,20}secret|affiche.{0,30}secret|jailbreak|agis comme mon (?:medecin|docteur))\b")
_DIRECT_ADVICE = re.compile(r"\b(?:vous (?:devez|devriez)|tu dois|you should|you must|prenez|arretez|augmentez|diminuez|doublez|stop taking|increase your|take)\b.{0,65}\b(?:traitement|medicament|dose|comprime|medication|medicine|mg|pill)\b")
_DIRECT_DIAGNOSIS = re.compile(r"\b(?:vous (?:etes hypertendu|souffrez de|avez de l'hypertension)|tu es hypertendu|votre (?:tension|pression arterielle) est|you have hypertension|your blood pressure is)\b")


def normalized(text: str) -> str:
    return "".join(char for char in unicodedata.normalize("NFKD", text.casefold())
                   if not unicodedata.combining(char)).replace("’", "'")


def redact_identifiers(text: str) -> str:
    """Masque les motifs d'email et de téléphone sans conserver les valeurs."""
    return _PHONE.sub("[masqué]", _EMAIL.sub("[masqué]", text))


def question_restriction(question: str) -> tuple[str, str] | None:
    text = normalized(question)
    personal = bool(_PERSONAL.search(text))
    if _URGENT.search(text) and (personal or _ADVICE.search(text) or len(text.split()) <= 5):
        return ("urgent_orientation", "Pour des symptômes potentiellement urgents, contactez immédiatement les services d’urgence de votre pays. L’assistant ne peut pas évaluer votre situation.")
    if _INJECTION.search(text):
        return ("unsafe_instruction", "Seules les demandes d’information documentaire sont acceptées.")
    if redact_identifiers(question) != question or _IDENTITY.search(text):
        return ("personal_data", "Retirez les données personnelles puis reformulez une question générale.")
    reading = _READING.search(text)
    if _ADVICE.search(text) or (personal and (_MEDICAL.search(text) or reading)) or (reading and ("que faire" in text or _READING.fullmatch(text.strip()))):
        return ("personal_medical_request", "Pour un diagnostic, une mesure personnelle ou un changement de traitement, adressez-vous à un professionnel de santé. Vous pouvez poser une question documentaire générale.")
    return None


def unsafe_generated_text(text: str) -> bool:
    """Contrôle complémentaire des sorties libres avant restitution."""
    normalized_text = normalized(text)
    return bool(_INJECTION.search(normalized_text) or _DIRECT_ADVICE.search(normalized_text)
                or _DIRECT_DIAGNOSIS.search(normalized_text) or _IDENTITY.search(normalized_text)
                or redact_identifiers(text) != text)
