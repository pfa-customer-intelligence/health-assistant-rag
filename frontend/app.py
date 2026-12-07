"""Interface Streamlit de vérification du socle."""

import os

import httpx
import streamlit as st


API_URL = os.getenv("ASSISTANT_API_BASE_URL", "http://127.0.0.1:8000").rstrip("/")

st.set_page_config(page_title="Assistant Santé — Vérification locale")
st.title("Assistant Santé")
st.caption("Hypertension artérielle · Vérification du socle")
st.info("Cette version exécute un test technique avec une phrase prédéfinie.")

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

if st.button("Vérifier le modèle local", key="check_model", type="primary", disabled=not api_ready):
    with st.spinner("Vérification du modèle local…"):
        try:
            response = httpx.post(
                f"{API_URL}/api/v1/diagnostics/model", timeout=95.0, trust_env=False
            )
            response.raise_for_status()
            result = response.json()
            if not isinstance(result, dict) or not all(
                isinstance(result.get(field), str) and result[field] for field in ("model", "reply")
            ):
                raise ValueError
        except (httpx.HTTPError, ValueError):
            st.error("Le test a échoué. Vérifiez que le service Ollama et le modèle configuré sont disponibles.")
        else:
            st.success("Le modèle local a répondu.")
            st.text(f"{result['model']} · {result['reply']}")
