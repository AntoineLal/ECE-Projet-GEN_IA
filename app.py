"""Démo RénoPilote (vidéo) : la même question posée aux quatre niveaux.

    streamlit run app.py

Les réponses déjà calculées sont relues dans le cache : rejouer la démo sur
les exemples du jeu de test ne consomme pas d'appel API.
"""
from __future__ import annotations

import streamlit as st

from renopilote import config
from renopilote.chunking import load_passages
from renopilote.levels import run
from renopilote.llm import LLM

LEVELS = {0: "Niveau 0 · LLM seul", 1: "Niveau 1 · RAG hybride",
          2: "Niveau 2 · Agent outillé", 3: "Niveau 3 · Agent + reranking"}
EXEMPLES = [
    "Un propriétaire bailleur peut-il bénéficier de MaPrimeRénov' Rénovation d'ampleur ?",
    "En métropole, peut-on encore obtenir MaPrimeRénov' Parcours par geste pour isoler les murs de sa maison ?",
    "Nous sommes 4 à Nantes avec 38 000 € de revenu fiscal de référence. Quelle est notre "
    "catégorie MaPrimeRénov', et combien toucherons-nous pour une pompe à chaleur air/eau ?",
    "Mon logement a le DPE n° 2693E3039146A. Puis-je encore le louer, et jusqu'à quand ?",
    "Quel est le montant de l'aide de la région Bretagne pour isoler les combles ?",
]

st.set_page_config(page_title="RénoPilote", page_icon="🏠", layout="wide")
st.title("RénoPilote")
st.caption("Assistant rénovation énergétique · sources : Service-Public.gouv.fr, BOFiP, "
           "ADEME (Licence Ouverte 2.0)")

with st.sidebar:
    level = st.radio("Niveau", list(LEVELS), format_func=LEVELS.get, index=3)
    mock = st.toggle("Faux LLM (aucun appel API)", value=config.MOCK_LLM or not config.OPENAI_API_KEY)
    st.caption(f"Modèle : {'mock' if mock else config.LLM_MODEL}")

choice = st.selectbox("Exemple", ["(question libre)"] + EXEMPLES)
question = st.text_area("Question", value="" if choice == "(question libre)" else choice)

if "pending" not in st.session_state:
    st.session_state.pending = None


def confirm(tool: str, args: dict) -> bool:
    """Action irréversible : on n'exécute qu'après un clic de l'utilisateur."""
    approved = st.session_state.get("approved") == (tool, str(args))
    if not approved:
        st.session_state.pending = (tool, args)
    return approved


if st.button("Demander", type="primary") and question.strip():
    st.session_state.approved = None
    st.session_state.last = run(level, question, LLM(mock=mock), confirm=confirm)
    st.session_state.last_q, st.session_state.last_level = question, level

if st.session_state.pending:
    tool, args = st.session_state.pending
    st.warning(f"L'agent veut exécuter **{tool}** avec {args}. Confirmer ?")
    col1, col2 = st.columns(2)
    if col1.button("Confirmer"):
        st.session_state.approved = (tool, str(args))
        st.session_state.pending = None
        st.session_state.last = run(st.session_state.last_level, st.session_state.last_q,
                                    LLM(mock=mock), confirm=confirm)
    if col2.button("Refuser"):
        st.session_state.pending = None

trace = st.session_state.get("last")
if trace:
    st.subheader("Réponse")
    st.markdown(trace["answer"])
    st.caption(f"{trace['llm_calls']} appel(s) LLM · {trace['prompt_tokens'] + trace['completion_tokens']} "
               f"tokens · {trace['total_latency_s']} s · {trace['cost_usd']:.4f} $")
    if trace["tool_calls"]:
        with st.expander(f"Outils appelés ({len(trace['tool_calls'])})"):
            for c in trace["tool_calls"]:
                st.json(c)
    if trace["passages"]:
        passages = {p["id"]: p for p in load_passages()}
        with st.expander(f"Passages montrés au LLM ({len(trace['passages'])})"):
            for n, pid in enumerate(trace["passages"], start=1):
                p = passages[pid]
                st.markdown(f"**[{n}] {p['title']}** — {p['section']}  \n"
                            f"[{p['source']}, {p['date']}]({p['url']})")
                st.text(p["text"])
