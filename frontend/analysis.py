"""Recherche documentaire et analyse de versions validées (T14)."""

import streamlit as st

from frontend.client import ApiError, api_request


def render_reference(reference: dict, number: int | None = None) -> None:
    prefix = f"[{number}] " if number is not None else ""
    st.text(f"{prefix}{reference['title']} — {reference['source']}")
    st.caption(f"{reference.get('reference', '')} · pages {reference['page_start']}–{reference['page_end']}")
    if reference.get("source_url"):
        st.link_button("Consulter la source", reference["source_url"])


def render_search() -> None:
    st.header("Recherche documentaire")
    with st.form("document_search"):
        question = st.text_input("Sujet à rechercher", max_chars=2000)
        limit = st.number_input("Nombre de passages", min_value=1, max_value=10, value=4)
        submitted = st.form_submit_button("Rechercher")
    if not submitted:
        return
    if not question.strip():
        st.warning("Saisissez un sujet de recherche.")
        return
    try:
        with st.spinner("Recherche dans le corpus validé…"):
            result = api_request("POST", "/api/v1/search", json={"question": question, "limit": limit})
    except ApiError as exc:
        st.error(exc.message)
        return
    if result["status"] == "no_results":
        st.info("Aucun passage suffisamment pertinent dans le corpus validé.")
        return
    for passage in result["passages"]:
        with st.container(border=True):
            render_reference(passage["reference"])
            st.text(passage["text"])
            st.caption(f"Distance sémantique : {passage['distance']:.3f}")


def render_analysis() -> None:
    st.header("Résumé et classification")
    try:
        documents = api_request("GET", "/api/v1/documents")
    except ApiError as exc:
        st.error(exc.message)
        return
    eligible = {doc["version_id"]: doc for doc in documents if doc["status"] == "validated"}
    if not eligible:
        st.info("Aucun document validé disponible pour l’analyse.")
        return
    selected = st.selectbox("Document validé", list(eligible),
        format_func=lambda key: f"{eligible[key]['title']} · v{eligible[key]['version_number']}")
    document = eligible[selected]
    st.caption(f"{document['source']} · {document['page_count']} pages")
    operation = st.radio("Fonction", ["Résumé", "Classification"], horizontal=True)
    payload = {"version_id": selected}
    if operation == "Résumé" and st.checkbox("Limiter à une plage de pages"):
        first = st.number_input("Première page", 1, document["page_count"], 1, key=f"first_{selected}")
        last = st.number_input("Dernière page", 1, document["page_count"], document["page_count"], key=f"last_{selected}")
        if first > last:
            st.warning("La première page doit précéder la dernière.")
            return
        payload.update(first_page=first, last_page=last)
    if not st.button("Lancer l’analyse", type="primary"):
        return
    path = "/api/v1/summarize" if operation == "Résumé" else "/api/v1/classify"
    try:
        with st.spinner("Analyse documentaire en cours…"):
            result = api_request("POST", path, json=payload, timeout=900.0)
    except ApiError as exc:
        st.error(exc.message)
        return
    if result.get("message"):
        st.warning(result["message"])
    if operation == "Résumé":
        if result.get("summary"):
            st.text(result["summary"])
        if result.get("covered_first_page"):
            st.caption(f"Pages couvertes : {result['covered_first_page']}–{result['covered_last_page']}")
        references = result["citations"]
    else:
        if result.get("primary_category"):
            st.success(f"Catégorie proposée : {result['primary_category']}")
        if result["secondary_categories"]:
            st.write("Catégories secondaires :", ", ".join(result["secondary_categories"]))
        if result.get("justification"):
            st.text(result["justification"])
        st.caption("Proposition documentaire à vérifier par un humain.")
        references = result["evidence"]
    st.caption(f"Passages utilisés : {result['passages_used']}/{result['passages_selected']}")
    for limit in result["limits"]:
        st.info(limit)
    for item in references:
        render_reference(item["reference"], item.get("number"))
