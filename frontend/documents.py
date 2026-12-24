"""Écrans Streamlit T12 : catalogue, dépôt et revue documentaire."""

from datetime import date

import httpx
import streamlit as st

from frontend.client import ApiError, api_request, read_source_pdf

CATEGORIES = (
    "definition_mesure", "facteurs_risque", "hygiene_vie",
    "traitements", "complications", "suivi",
)
# Une réconciliation peut traiter plusieurs versions et plusieurs lots d'embeddings.
# Les appels amont gardent leur délai individuel. Le client attend le résultat final.
INDEX_TIMEOUT = httpx.Timeout(30.0, read=None)

STATUS_LABELS = {
    "draft": "Brouillon", "validated": "Validé", "withdrawn": "Retiré",
}


def fetch_catalog(category: str | None = None, language: str | None = None, query: str | None = None):
    params = {}
    if category:
        params["category"] = category
    if language:
        params["language"] = language
    if query:
        params["q"] = query
    return api_request("GET", "/api/v1/documents", params=params)


def render_source_link(version_id: str, label: str = "Ouvrir la source") -> None:
    """Télécharge le PDF via FastAPI avec le Bearer, jamais par jeton en URL."""
    if st.button(label, key=f"source_{version_id}"):
        try:
            content, filename = read_source_pdf(version_id)
        except ApiError as exc:
            st.error(exc.message)
            return
        st.download_button(
            "Télécharger le PDF", data=content,
            file_name=filename, mime="application/pdf",
            key=f"download_{version_id}",
        )


def render_catalog() -> None:
    st.header("Catalogue documentaire")
    st.caption("Documents validés accessibles au compte connecté.")
    col1, col2, col3 = st.columns(3)
    with col1:
        category = st.selectbox(
            "Catégorie", ["", *CATEGORIES], key="catalog_category",
            format_func=lambda value: "Toutes" if not value else value,
        )
    with col2:
        language = st.text_input("Langue", key="catalog_language", placeholder="fr")
    with col3:
        query = st.text_input("Recherche", key="catalog_query")
    try:
        entries = fetch_catalog(category or None, language or None, query or None)
    except ApiError as exc:
        st.error(exc.message)
        return

    if not entries:
        st.info("Aucun document accessible avec ces critères.")
        return

    for entry in entries:
        with st.container(border=True):
            st.subheader(entry["title"])
            st.write(
                f"{entry['source']} · {entry['category']} · {entry['language']} · "
                f"v{entry['version_number']} · {entry['page_count']} pages"
            )
            status = STATUS_LABELS.get(entry["status"], entry["status"])
            details = f"Statut : {status}"
            if entry.get("reference"):
                details += f" · Référence : {entry['reference']}"
            if entry.get("publication_date"):
                details += f" · Publié le {entry['publication_date']}"
            st.caption(details)
            if entry.get("source_url"):
                st.link_button("Page web du catalogue", entry["source_url"])
            render_source_link(entry["version_id"])


def _metadata_fields() -> dict:
    reference = st.text_input("Référence de catalogue (facultatif)")
    title = st.text_input("Titre *")
    source = st.text_input("Organisme / source *")
    category = st.selectbox("Catégorie *", CATEGORIES)
    language = st.text_input("Langue", value="fr")
    source_url = st.text_input("URL du catalogue (facultatif)")
    publication = st.date_input(
        "Date de publication (facultatif)", value=None, min_value=date(1900, 1, 1),
    )
    return {
        "reference": reference or None, "title": title, "source": source,
        "category": category, "language": language or "fr",
        "source_url": source_url or None,
        "publication_date": publication.isoformat() if publication else None,
    }


def render_deposit() -> None:
    st.header("Déposer un document")
    st.caption("Administrateur : nouveau document ou nouvelle version d'un document existant.")
    mode = st.radio(
        "Type de dépôt", ["Nouveau document", "Nouvelle version"],
        horizontal=True, key="deposit_mode",
    )
    metadata = {}
    document_id = None
    if mode == "Nouveau document":
        metadata = _metadata_fields()
    else:
        document_id = st.text_input("UUID du document existant")
        st.caption("Les corrections restent dans le brouillon jusqu'à sa validation.")
        with st.expander("Corriger les métadonnées de la version"):
            st.caption("Les champs laissés vides sont hérités de la version en service.")
            metadata = {
                "title": st.text_input("Titre corrigé"),
                "source": st.text_input("Organisme / source corrigé"),
                "category": st.selectbox("Catégorie corrigée", ["", *CATEGORIES]),
                "language": st.text_input("Langue corrigée"),
                "source_url": st.text_input("URL du catalogue corrigée"),
            }
            publication = st.date_input(
                "Date de publication corrigée", value=None, min_value=date(1900, 1, 1),
            )
            if publication is not None:
                metadata["publication_date"] = publication.isoformat()
            metadata = {key: value for key, value in metadata.items() if value}
    uploaded = st.file_uploader("PDF *", type=["pdf"], key="deposit_pdf")
    if st.button("Déposer", key="deposit_submit", type="primary"):
        if uploaded is None:
            st.error("Sélectionnez un PDF.")
            return
        data = {key: value for key, value in metadata.items() if value is not None}
        if document_id:
            data["document_id"] = document_id.strip()
        try:
            with st.spinner("Contrôle et dépôt du PDF…"):
                result = api_request(
                    "POST", "/api/v1/documents", data=data,
                    files={"file": (uploaded.name, uploaded.getvalue(), "application/pdf")},
                )
        except ApiError as exc:
            st.error(exc.message)
            return
        st.success(
            f"Version v{result['version_number']} déposée en brouillon "
            f"({result['page_count']} pages)."
        )
        if result["sync_status"] == "failed":
            st.warning(f"Index non synchronisé : {result.get('sync_error')}")


def render_review() -> None:
    st.header("Revue et indexation")
    try:
        entries = fetch_catalog()
    except ApiError as exc:
        st.error(exc.message)
        return
    if not entries:
        st.info("Aucun document déposé.")
        return

    versions = {entry["version_id"]: entry for entry in entries}
    # Le navigateur renvoie le libellé, qui contient le statut : réaffecter la version
    # choisie lui envoie le libellé à jour, sinon la liste revient à la première option.
    if st.session_state.get("review_version") in versions:
        st.session_state["review_version"] = st.session_state["review_version"]
    selected = st.selectbox(
        "Version", list(versions), key="review_version",
        format_func=lambda key: (
            f"{versions[key]['title']} · v{versions[key]['version_number']} · "
            f"{STATUS_LABELS.get(versions[key]['status'], versions[key]['status'])}"
            f" · {key}"
        ),
    )
    entry = versions[selected]
    st.write(
        f"Document `{entry['document_id']}` — version `{entry['version_id']}` — "
        f"statut : {entry['status']}"
    )
    render_source_link(entry["version_id"], label="Consulter le PDF de cette version")
    col1, col2 = st.columns(2)
    with col1:
        if st.button(
            "Valider cette version", key="validate_version",
            disabled=entry["status"] != "draft",
        ):
            _transition("validate", entry["version_id"])
    with col2:
        if st.button(
            "Retirer cette version", key="withdraw_version",
            disabled=entry["status"] != "validated",
        ):
            _transition("withdraw", entry["version_id"])


def _transition(action: str, version_id: str) -> None:
    try:
        with st.spinner("Transition et synchronisation de l'index…"):
            result = api_request(
                "POST", f"/api/v1/documents/versions/{version_id}/{action}",
                timeout=INDEX_TIMEOUT,
            )
    except ApiError as exc:
        if exc.code == "transport_error":
            st.warning("Résultat inconnu. Consultez le statut de la version avant de réessayer.")
        else:
            st.error(exc.message)
        return
    if result["sync_status"] == "synchronized":
        st.success(
            f"Statut : {STATUS_LABELS.get(result['status'], result['status'])}. "
            f"Index synchronisé ({result['sync_indexed']} version(s) indexée(s), "
            f"{result['sync_removed']} retirée(s))."
        )
    else:
        st.warning(
            f"Statut documentaire : {result['status']}. "
            f"La synchronisation de l'index a échoué : {result.get('sync_error')}"
        )


def render_admin_documents() -> None:
    tab_deposit, tab_review, tab_index = st.tabs(
        ["Dépôt", "Revue et versions", "Index"],
    )
    with tab_deposit:
        render_deposit()
    with tab_review:
        render_review()
    with tab_index:
        st.header("Synchronisation de l'index")
        st.caption(
            "Reprise idempotente après un échec : équivalent de "
            "`python -m ai_service.indexing`."
        )
        if st.button("Réconcilier l'index", key="reconcile_index"):
            try:
                with st.spinner("Synchronisation de l'index…"):
                    result = api_request(
                        "POST", "/api/v1/documents/index/reconcile", timeout=INDEX_TIMEOUT,
                    )
            except ApiError as exc:
                if exc.code == "transport_error":
                    st.warning("Résultat inconnu. La réconciliation peut être relancée sans doublon.")
                else:
                    st.error(exc.message)
                return
            if result["status"] == "synchronized":
                st.success(
                    f"Index aligné : {result['indexed']} indexée(s), "
                    f"{result['removed']} retirée(s)."
                )
            else:
                st.error(f"Échec de synchronisation : {result.get('error')}")
