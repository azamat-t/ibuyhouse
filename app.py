"""
Streamlit web frontend for the Korter Almaty real-estate assistant.

Run:
    streamlit run app.py

Tabs:
  1. Chat        — RAG pipeline Q&A with conversation history
  2. Market      — Aggregate statistics from 242 listings (charts + metrics)
  3. Voice       — Upload audio → Whisper STT → RAG pipeline
"""

import os
from pathlib import Path

import pandas as pd
import requests
import streamlit as st
from dotenv import load_dotenv

load_dotenv()

ROOT = Path(__file__).parent
API_BASE = os.getenv("API_BASE", "http://localhost:8000")

st.set_page_config(
    page_title="Korter Almaty — Поиск новостроек",
    page_icon=None,
    layout="wide",
)

# ── API helpers ───────────────────────────────────────────────────────────────

def api_chat(question: str, k: int) -> str:
    r = requests.post(f"{API_BASE}/api/chat", json={"question": question, "k": k}, timeout=60)
    r.raise_for_status()
    return r.json()["answer"]


@st.cache_data(ttl=300)
def api_stats() -> dict:
    r = requests.get(f"{API_BASE}/api/stats", timeout=10)
    r.raise_for_status()
    return r.json()


def api_voice(file_bytes: bytes, filename: str, k: int) -> dict:
    r = requests.post(
        f"{API_BASE}/api/voice",
        files={"file": (filename, file_bytes)},
        params={"k": k},
        timeout=120,
    )
    r.raise_for_status()
    return r.json()


# ── Sidebar ───────────────────────────────────────────────────────────────────

with st.sidebar:
    st.title("Korter Almaty")
    st.caption("242 новостройки · korter.kz")
    st.divider()

    k = st.slider("Глубина поиска (k)", min_value=1, max_value=15, value=6,
                  help="Количество документов, извлекаемых из Qdrant. "
                       "k=6 оптимально по результатам A/B эксперимента.")

    st.divider()
    st.markdown("**Примеры запросов**")
    EXAMPLES = [
        "ЖК до 20 млн, уже сданные",
        "Новостройки в Бостандыкском районе",
        "Что строит BAZIS-A?",
        "Сравни Mereke и Medeu City",
        "Самые дорогие ЖК Алматы",
        "ЖК с горным видом",
        "Сколько ЖК на стадии проекта?",
    ]
    for ex in EXAMPLES:
        if st.button(ex, use_container_width=True, key=f"ex_{ex}"):
            st.session_state.pending_query = ex

    st.divider()
    if st.button("Очистить историю чата", use_container_width=True):
        st.session_state.messages = []
        st.rerun()

    st.divider()
    st.caption("LLM: claude-sonnet-4-6 · temp=0.2\n"
               "Embeddings: text-embedding-3-small\n"
               "VectorDB: Qdrant (local)")

# ── Tabs ──────────────────────────────────────────────────────────────────────

tab_chat, tab_stats, tab_voice = st.tabs(["Чат", "Статистика рынка", "Голосовой запрос"])


# ════════════════════════════════════════════════════════════
# Tab 1 — Chat
# ════════════════════════════════════════════════════════════

with tab_chat:
    st.subheader("Помощник по недвижимости Алматы")
    st.caption("Задайте вопрос на русском или английском. Ответы основаны на данных korter.kz.")

    if "messages" not in st.session_state:
        st.session_state.messages = []

    # Render existing conversation
    for msg in st.session_state.messages:
        with st.chat_message(msg["role"]):
            st.markdown(msg["content"])

    # Determine query: typed input OR example button click
    typed = st.chat_input("Ваш вопрос…")
    query = typed or st.session_state.pop("pending_query", None)

    if query:
        st.session_state.messages.append({"role": "user", "content": query})
        with st.chat_message("user"):
            st.markdown(query)

        with st.chat_message("assistant"):
            with st.spinner("Ищу подходящие ЖК…"):
                answer = api_chat(query, k)
            st.markdown(answer)

        st.session_state.messages.append({"role": "assistant", "content": answer})
        st.rerun()


# ════════════════════════════════════════════════════════════
# Tab 2 — Market Stats
# ════════════════════════════════════════════════════════════

with tab_stats:
    st.subheader("Рынок новостроек Алматы")
    st.caption("Данные scraped с korter.kz · 242 объекта")

    try:
        stats = api_stats()
    except Exception as e:
        st.error(f"Не удалось загрузить статистику с API сервера: {e}")
        st.stop()

    totals = stats["totals"]
    prices = stats["prices"]

    # ── Top metrics ──
    total    = totals["total"]
    ready    = totals["ready"]
    building = totals["building"]
    project  = totals["project"]
    on_sale  = totals["on_sale"]

    cols = st.columns(5)
    cols[0].metric("Всего ЖК", total)
    cols[1].metric("Сдано", ready, f"{ready*100//total}%")
    cols[2].metric("Строится", building, f"{building*100//total}%")
    cols[3].metric("Проект", project)
    cols[4].metric("В продаже", on_sale)

    st.divider()

    # ── Charts row ──
    col_l, col_r = st.columns(2)

    with col_l:
        st.markdown("#### По статусу строительства")
        df_status = pd.DataFrame({
            "Статус": ["Сдан", "Строится", "Проект"],
            "Количество": [ready, building, project],
        }).set_index("Статус")
        st.bar_chart(df_status)

    with col_r:
        st.markdown("#### По районам (топ-10)")
        df_dist = pd.DataFrame(stats["districts"]).rename(
            columns={"name": "Район", "count": "ЖК"}
        ).set_index("Район")
        st.bar_chart(df_dist)

    st.divider()

    # ── Price distribution ──
    st.markdown("#### Ценовое распределение")

    dist = prices.get("distribution", [])
    if dist:
        df_price = pd.DataFrame(dist).rename(
            columns={"label": "Ценовой диапазон", "count": "Количество ЖК"}
        ).set_index("Ценовой диапазон")
        st.bar_chart(df_price)

        pcols = st.columns(4)
        pcols[0].metric("Минимум",         f"{prices['min']/1_000_000:.1f} млн ₸")
        pcols[1].metric("25-й перцентиль", f"{prices['p25']/1_000_000:.0f} млн ₸")
        pcols[2].metric("Медиана",         f"{prices['median']/1_000_000:.0f} млн ₸")
        pcols[3].metric("Максимум",        f"{prices['max']/1_000_000_000:.2f} млрд ₸")

    st.divider()

    # ── Top cheapest / most expensive ──
    col_cheap, col_exp = st.columns(2)

    STATUS_RU = {"ready": "Сдан", "construction": "Строится", "project": "Проект"}

    with col_cheap:
        st.markdown("#### Самые доступные ЖК")
        rows_cheap = [
            {
                "ЖК": l["name"],
                "Цена от (млн ₸)": round(l["price"] / 1_000_000, 1),
                "Статус": STATUS_RU.get(l["status"], "—"),
            }
            for l in stats["cheapest"]
        ]
        st.dataframe(pd.DataFrame(rows_cheap), hide_index=True, use_container_width=True)

    with col_exp:
        st.markdown("#### Самые дорогие ЖК")
        rows_exp = [
            {"ЖК": l["name"], "Цена от": l["priceLabel"] + " ₸", "Район": l["district"]}
            for l in stats["most_expensive"]
        ]
        st.dataframe(pd.DataFrame(rows_exp), hide_index=True, use_container_width=True)


# ════════════════════════════════════════════════════════════
# Tab 3 — Voice Query
# ════════════════════════════════════════════════════════════

with tab_voice:
    st.subheader("Голосовой запрос")
    st.write(
        "Загрузите аудиофайл с вопросом на русском языке. "
        "Речь будет распознана через **OpenAI Whisper** и передана в RAG-пайплайн."
    )

    st.info(
        "Сгенерировать тестовый аудиофайл на macOS:\n\n"
        "```bash\n"
        'say -v Milena "Какие ЖК уже сданы в Медеуском районе?" -o query.aiff\n'
        "```"
    )

    uploaded = st.file_uploader(
        "Аудиофайл",
        type=["mp3", "wav", "m4a", "ogg", "webm", "aiff", "mp4"],
        help="Поддерживаемые форматы: mp3, wav, m4a, ogg, webm, aiff",
    )

    k_voice = st.slider("Глубина поиска (k)", 1, 15, 6, key="k_voice")

    if uploaded:
        st.audio(uploaded)
        if st.button("Распознать и найти", type="primary"):
            try:
                with st.spinner("Распознавание и поиск ЖК…"):
                    result = api_voice(uploaded.getvalue(), uploaded.name, k_voice)

                st.success(f"Распознанный текст: **{result['transcript']}**")
                st.markdown("### Ответ")
                st.markdown(result["answer"])

            except Exception as e:
                st.error(f"Ошибка: {e}")
