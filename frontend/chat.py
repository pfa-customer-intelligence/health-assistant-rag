"""Écrans Streamlit T13 : question, sources consultables et historique personnel."""

import streamlit as st
import re

from frontend.client import ApiError, api_request, model_call_timeout, read_source_pdf


def _plain_markdown(text: str) -> str:
    return re.sub(r"([\\`*_{}\[\]()<>#!|~$])", r"\\\1", text)


def _render_citation(citation: dict) -> None:
    """Affiche titre, organisme, pages, extrait et accès à la source si permis."""
    pages = (
        f"page {citation['page_start']}"
        if citation["page_start"] == citation["page_end"]
        else f"pages {citation['page_start']}–{citation['page_end']}"
    )
    with st.container(border=True):
        st.markdown(
            f"**[{citation['number']}] {_plain_markdown(citation['title'])}** — {_plain_markdown(citation['source'])}"
        )
        st.caption(
            f"{citation.get('reference') or 'Sans référence'} · {pages} · "
            f"version {citation['version_id']}"
        )
        st.markdown(_plain_markdown(citation["excerpt"]))
        if citation.get("source_url"):
            st.link_button("Page web du catalogue", citation["source_url"])
        if st.button("Ouvrir le PDF source", key=f"chat_pdf_{citation['passage_id']}"):
            try:
                content, filename = read_source_pdf(citation["version_id"])
            except ApiError as exc:
                st.warning(
                    f"{exc.message} La provenance, la page et l’extrait restent affichés."
                )
            else:
                st.download_button(
                    "Télécharger le PDF", data=content, file_name=filename,
                    mime="application/pdf",
                    key=f"chat_download_{citation['passage_id']}",
                )


def render_answer(result: dict) -> None:
    status = result["status"]
    if status == "answered":
        st.markdown(_plain_markdown(result["answer"]))
    elif status == "clarification_required":
        st.info(result["message"])
    else:
        st.warning(result["message"])
    st.caption(result["disclaimer"])
    if result["citations"]:
        st.subheader("Sources consultées")
        for citation in result["citations"]:
            _render_citation(citation)


def render_chat() -> None:
    st.header("Poser une question documentaire")
    st.info(
        "Assistant informatif : il répond à partir du corpus validé, sans diagnostic, "
        "interprétation de mesure personnelle ni prescription."
    )
    question = st.text_area(
        "Votre question", key="chat_question_input", max_chars=2000,
        placeholder="Ex. : Quels facteurs de risque sont décrits dans le corpus ?",
    )
    if st.button("Envoyer", key="ask_question", type="primary"):
        if not question.strip():
            st.error("Saisissez une question.")
        else:
            st.session_state.pop("chat_error", None)
            try:
                with st.spinner("Recherche et génération de la réponse…"):
                    st.session_state["chat_answer"] = api_request(
                        "POST", "/api/v1/questions",
                        json={"question": question}, timeout=model_call_timeout(120.0),
                    )
            except ApiError as exc:
                st.session_state.pop("chat_answer", None)
                st.session_state["chat_error"] = exc.message
            st.rerun()

    if st.session_state.get("chat_error"):
        st.error(st.session_state["chat_error"])
    result = st.session_state.get("chat_answer")
    if result:
        render_answer(result)


def render_history() -> None:
    st.header("Historique personnel")
    st.caption("Les nouvelles entrées conservent les sources. Le texte libre reste dans le chat.")
    try:
        entries = api_request("GET", "/api/v1/history")
    except ApiError as exc:
        st.error(exc.message)
        return
    st.session_state["chat_history"] = entries
    if not entries:
        st.info("Aucune interaction conservée pour ce compte.")
        return
    for entry in entries:
        with st.expander(f"{entry['created_at']} — {_plain_markdown(entry['question'][:120])}"):
            st.markdown(_plain_markdown(entry["answer"]))
            for citation in entry["citations"]:
                if citation.get("title"):
                    st.markdown(_plain_markdown(f"{citation['title']} — {citation.get('source') or ''}"))
                st.caption(
                    f"[{citation['rank']}] Version {citation['document_version_id']} · "
                    f"page {citation['page']}"
                )
                st.markdown(_plain_markdown(citation["excerpt"]))
                if st.button(
                    "Ouvrir la source citée",
                    key=f"history_pdf_{citation['id']}",
                ):
                    try:
                        content, filename = read_source_pdf(
                            citation["document_version_id"]
                        )
                    except ApiError:
                        st.warning(
                            "Fichier indisponible ou retiré : la provenance, la page "
                            "et l’extrait restent conservés."
                        )
                    else:
                        st.download_button(
                            "Télécharger le PDF", data=content, file_name=filename,
                            mime="application/pdf",
                            key=f"history_download_{citation['id']}",
                        )
