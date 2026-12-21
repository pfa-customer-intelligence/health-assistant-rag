"""Interface Streamlit : session T11, parcours T12 documents et T13 chat/historique."""

import os

import httpx
import streamlit as st

from frontend.chat import render_chat, render_history
from frontend.client import API_URL, ApiError, api_headers, api_request, clear_session, model_call_timeout
from frontend.documents import render_admin_documents, render_catalog
from frontend.analysis import render_analysis, render_search
from business.safety import DISCLAIMER

SESSION_KEYS = (
    "access_token", "user_id", "email", "role",
    "chat_answer", "chat_error", "chat_history", "chat_question_input",
)


def fetch_identity(token: str) -> dict:
    """Interroge `/auth/me` pour obtenir l'identité et le rôle du jeton."""
    response = httpx.get(
        f"{API_URL}/api/v1/auth/me",
        headers={"Authorization": f"Bearer {token}"},
        timeout=5.0,
        trust_env=False,
    )
    response.raise_for_status()
    identity = response.json()
    if not isinstance(identity, dict) or not isinstance(identity.get("role"), str):
        raise ValueError
    return identity


def render_login() -> None:
    """Formulaire de connexion ; stocke le jeton et l'identité en session."""
    st.header("Connexion")
    with st.form("login_form"):
        email = st.text_input("Email", key="login_email")
        password = st.text_input("Mot de passe", key="login_password", type="password")
        submitted = st.form_submit_button("Se connecter", key="login", disabled=not api_ready)

    if not submitted:
        return

    try:
        response = httpx.post(
            f"{API_URL}/api/v1/auth/login",
            json={"email": email, "password": password},
            timeout=10.0,
            trust_env=False,
        )
    except httpx.HTTPError:
        st.error("Connexion impossible. Vérifiez que l'API est disponible.")
        return

    if response.status_code == 401:
        st.error("Email ou mot de passe incorrect.")
        return
    if response.status_code != 200:
        st.error("La connexion a échoué.")
        return

    try:
        token = response.json().get("access_token")
        if not isinstance(token, str) or not token:
            raise ValueError
        identity = fetch_identity(token)
    except (httpx.HTTPError, ValueError):
        st.error("La connexion a échoué.")
        return

    st.session_state.update(
        access_token=token,
        user_id=identity.get("id"),
        email=identity.get("email", email),
        role=identity["role"],
    )
    st.rerun()


def render_diagnostic() -> None:
    """Diagnostic administrateur T05/T11 conservé sans bloquer les autres parcours."""
    st.header("Diagnostic du modèle local")
    if st.session_state.get("role") != "admin":
        st.info("Le diagnostic du modèle est réservé aux administrateurs.")
        return

    if st.button(
        "Vérifier le modèle local", key="check_model", type="primary", disabled=not api_ready
    ):
        with st.spinner("Vérification du modèle local…"):
            try:
                response = httpx.post(
                    f"{API_URL}/api/v1/diagnostics/model",
                    headers=api_headers(),
                    timeout=model_call_timeout(95.0),
                    trust_env=False,
                )
            except httpx.HTTPError:
                st.error(
                    "Le test a échoué. Vérifiez que le service Ollama et le modèle configuré "
                    "sont disponibles."
                )
                return

            if response.status_code == 401:
                clear_session()
                st.warning("Session expirée. Reconnectez-vous.")
                st.rerun()
            if response.status_code == 403:
                st.error("Cette action est réservée aux administrateurs.")
                return

            try:
                response.raise_for_status()
                result = response.json()
                if not isinstance(result, dict) or not all(
                    isinstance(result.get(field), str) and result[field]
                    for field in ("model", "reply")
                ):
                    raise ValueError
            except (httpx.HTTPError, ValueError):
                st.error(
                    "Le test a échoué. Vérifiez que le service Ollama et le modèle configuré "
                    "sont disponibles."
                )
            else:
                st.success("Le modèle local a répondu.")
                st.text(f"{result['model']} · {result['reply']}")


def render_session() -> None:
    """Navigation authentifiée : les parcours restent visibles pour les deux rôles."""
    role = st.session_state.get("role", "user")
    st.caption(f"Connecté : {st.session_state.get('email', '')} ({role})")
    if st.button("Se déconnecter", key="logout"):
        clear_session()
        st.rerun()

    # Le diagnostic reste visible sur la page principale (compatibilité T11) mais ne
    # masque plus les parcours : un `user` voit le message et continue.
    render_diagnostic()

    st.sidebar.title("Navigation")
    pages = ["Chat", "Historique", "Catalogue", "Recherche", "Résumé et classification"]
    if role == "admin":
        pages.append("Administration")
    page = st.sidebar.radio("Parcours", pages, key="navigation")

    if page == "Chat":
        render_chat()
    elif page == "Historique":
        render_history()
    elif page == "Catalogue":
        render_catalog()
    elif page == "Recherche":
        render_search()
    elif page == "Résumé et classification":
        render_analysis()
    else:
        render_admin_documents()


st.set_page_config(page_title="Assistant Santé — Vérification locale")
st.title("Assistant Santé")
st.caption("Hypertension artérielle · Accès authentifié · usage informatif")
st.warning(DISCLAIMER)

st.header("État des services")
try:
    response = httpx.get(f"{API_URL}/api/v1/health", timeout=3.0, trust_env=False)
    response.raise_for_status()
    api_ready = response.json() == {"status": "ok"}
except (httpx.HTTPError, ValueError):
    api_ready = False

if api_ready:
    st.success("L’API FastAPI répond.")
else:
    st.warning("L’API FastAPI est indisponible. Démarrez le backend puis actualisez la page.")

if st.session_state.get("access_token"):
    render_session()
    if not st.session_state.get("access_token"):
        st.rerun()
else:
    render_login()
