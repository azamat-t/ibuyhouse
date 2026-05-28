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

tab_chat, tab_stats, tab_voice, tab_mortgage = st.tabs(["Чат", "Статистика рынка", "Голосовой запрос", "Ипотека"])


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


# ════════════════════════════════════════════════════════════
# Tab 4 — Mortgage Advisor
# ════════════════════════════════════════════════════════════

with tab_mortgage:
    import json, math

    MORTGAGE_PATH = ROOT / "mortgage_programs.json"

    @st.cache_data
    def load_mortgage_programs() -> list[dict]:
        with open(MORTGAGE_PATH, encoding="utf-8") as f:
            return json.load(f)["programs"]

    def monthly_payment(principal: float, annual_rate_pct: float, years: int) -> float:
        """Annuity monthly payment formula."""
        if annual_rate_pct == 0:
            return principal / (years * 12)
        r = annual_rate_pct / 100 / 12
        n = years * 12
        return principal * r * (1 + r) ** n / ((1 + r) ** n - 1)

    def build_amortization(principal: float, annual_rate_pct: float, years: int) -> list[dict]:
        r = annual_rate_pct / 100 / 12
        n = years * 12
        pmt = monthly_payment(principal, annual_rate_pct, years)
        rows, balance = [], principal
        for mo in range(1, n + 1):
            interest = balance * r if r > 0 else 0
            principal_part = pmt - interest
            balance = max(0.0, balance - principal_part)
            rows.append({
                "Месяц": mo,
                "Год": (mo - 1) // 12 + 1,
                "Платёж": round(pmt),
                "Основной долг": round(principal_part),
                "Проценты": round(interest),
                "Остаток долга": round(balance),
            })
        return rows

    programs = load_mortgage_programs()

    st.subheader("Ипотечный советник")
    st.caption("Данные: банки РК 2024–2025 · Базовая ставка НБРК 14.25%")

    # ── Step 1: User profile ──────────────────────────────────────────────────
    st.markdown("### Ваша ситуация")
    c1, c2, c3 = st.columns(3)
    property_price = c1.number_input("Стоимость жилья (₸)", min_value=5_000_000, max_value=500_000_000,
                                      value=25_000_000, step=500_000, format="%d")
    down_payment   = c2.number_input("Первоначальный взнос (₸)", min_value=0, max_value=int(property_price),
                                      value=int(property_price * 0.2), step=500_000, format="%d")
    term_years     = c3.slider("Срок кредита (лет)", 5, 30, 20)

    c4, c5, c6 = st.columns(3)
    has_children3  = c4.checkbox("Многодетная семья (3+ детей)")
    first_mortgage = c5.checkbox("Первая ипотека / нет жилья", value=True)
    new_building   = c6.checkbox("Новостройка (первичный рынок)", value=True)

    monthly_income = st.number_input(
        "Ежемесячный доход семьи (₸)", min_value=100_000, max_value=5_000_000,
        value=500_000, step=50_000, format="%d",
        help="Используется для проверки доступности — платёж не должен превышать 40–50% дохода."
    )

    loan_amount = property_price - down_payment
    down_pct    = down_payment / property_price * 100

    st.divider()

    # ── Step 2: Filter & rank programs ───────────────────────────────────────
    st.markdown("### Подходящие программы")

    def is_eligible(p: dict) -> tuple[bool, list[str]]:
        reasons = []
        if loan_amount > p["max_loan_kzt"]:
            reasons.append(f"Сумма кредита {loan_amount/1e6:.1f} млн > лимит {p['max_loan_kzt']/1e6:.0f} млн")
        if down_pct < p["down_payment_pct"] - 0.5:
            reasons.append(f"Первоначальный взнос {down_pct:.0f}% < минимум {p['down_payment_pct']}%")
        if term_years > p["term_years_max"]:
            reasons.append(f"Срок {term_years} лет > максимум {p['term_years_max']} лет")
        prop_ok = ("primary" if new_building else "secondary") in p["property_types"]
        if not prop_ok:
            reasons.append("Тип жилья не подходит")
        if p["id"] == "zhas-otbasy" and not has_children3:
            reasons.append("Требуется 3+ детей")
        if p["id"] in ("7-20-25", "zhas-otbasy", "baspana-hit") and not first_mortgage:
            reasons.append("Требуется отсутствие жилья в собственности")
        return len(reasons) == 0, reasons

    eligible, ineligible = [], []
    for p in programs:
        rate = p["rate_min"]
        if rate == 0 and p["id"] == "kaspi-mortgage":
            rate = 0.0 if new_building else p["rate_max"]
        ok, reasons = is_eligible(p)
        pmt = monthly_payment(loan_amount, rate, min(term_years, p["term_years_max"]))
        total_paid = pmt * min(term_years, p["term_years_max"]) * 12
        overpay = total_paid - loan_amount
        (eligible if ok else ineligible).append({**p, "_rate": rate, "_pmt": pmt, "_overpay": overpay, "_reasons": reasons})

    eligible.sort(key=lambda x: x["_rate"])

    if not eligible:
        st.warning("По вашим параметрам не найдено подходящих программ. Попробуйте изменить сумму или взнос.")
    else:
        st.success(f"Найдено {len(eligible)} подходящих программ (из {len(programs)})")

        # Affordability check
        max_comfortable = monthly_income * 0.40
        for p in eligible:
            if p["_pmt"] > max_comfortable:
                st.warning(
                    f"Платёж по {p['program_name']} ({p['_pmt']:,.0f} ₸/мес) "
                    f"превышает 40% дохода ({max_comfortable:,.0f} ₸). Возможны трудности с одобрением."
                )
                break

        for p in eligible:
            type_badge = "🏛️ Государственная" if p["type"] == "government" else "🏦 Коммерческая"
            rate_str   = f"0% (новостройки)" if p["_rate"] == 0 else f"{p['_rate']}%"
            with st.expander(f"**{p['program_name']}** — {p['bank']}  |  {rate_str}  |  {p['_pmt']:,.0f} ₸/мес", expanded=p == eligible[0]):
                cols = st.columns(4)
                cols[0].metric("Ставка", rate_str)
                cols[1].metric("Платёж/мес", f"{p['_pmt']:,.0f} ₸")
                cols[2].metric("Переплата", f"{p['_overpay']/1_000_000:.1f} млн ₸")
                cols[3].metric("Тип", type_badge)

                st.markdown(f"**Плюсы:** {' · '.join(p['pros'])}")
                st.markdown(f"**Минусы:** {' · '.join(p['cons'])}")
                if p.get("special_conditions"):
                    st.info(p["special_conditions"])
                st.caption(f"[Подробнее на сайте банка]({p['url']})")

    st.divider()

    # ── Step 3: Calculator & amortization ────────────────────────────────────
    st.markdown("### Калькулятор платежей")

    prog_names = [f"{p['program_name']} ({p['bank']})" for p in eligible] if eligible else [p["program_name"] for p in programs]
    prog_map   = {f"{p['program_name']} ({p['bank']})": p for p in (eligible if eligible else programs)}
    selected_name = st.selectbox("Выберите программу", prog_names)
    sel = prog_map[selected_name]
    calc_rate = st.slider("Процентная ставка (%)", 0.0, 25.0, float(sel["rate_min"]), 0.1)
    calc_term = st.slider("Срок (лет)", 1, sel["term_years_max"], min(term_years, sel["term_years_max"]))

    pmt   = monthly_payment(loan_amount, calc_rate, calc_term)
    total = pmt * calc_term * 12
    over  = total - loan_amount

    mc = st.columns(4)
    mc[0].metric("Сумма кредита",   f"{loan_amount/1_000_000:.2f} млн ₸")
    mc[1].metric("Платёж в месяц",  f"{pmt:,.0f} ₸")
    mc[2].metric("Всего выплат",    f"{total/1_000_000:.2f} млн ₸")
    mc[3].metric("Переплата",       f"{over/1_000_000:.2f} млн ₸  ({over/loan_amount*100:.0f}%)")

    # Yearly summary chart
    rows = build_amortization(loan_amount, calc_rate, calc_term)
    df_am = pd.DataFrame(rows)
    yearly = df_am.groupby("Год").agg({"Основной долг": "sum", "Проценты": "sum"}).reset_index()
    st.bar_chart(yearly.set_index("Год")[["Основной долг", "Проценты"]])
    st.caption("График: ежегодно — основной долг vs проценты")

    with st.expander("Полный график амортизации по месяцам"):
        st.dataframe(
            df_am.style.format({"Платёж": "{:,.0f}", "Основной долг": "{:,.0f}",
                                "Проценты": "{:,.0f}", "Остаток долга": "{:,.0f}"}),
            height=400, use_container_width=True,
        )

    st.divider()

    # ── Step 4: AI Advisor ────────────────────────────────────────────────────
    st.markdown("### ИИ-советник по ипотеке")
    st.caption("Задайте вопрос по ипотечным программам или вашей ситуации.")

    if "mortgage_messages" not in st.session_state:
        st.session_state.mortgage_messages = []

    for msg in st.session_state.mortgage_messages:
        with st.chat_message(msg["role"]):
            st.markdown(msg["content"])

    mortgage_input = st.chat_input("Например: Какая программа лучше если у меня 3 детей и доход 400 000 тг?")
    if mortgage_input:
        st.session_state.mortgage_messages.append({"role": "user", "content": mortgage_input})
        with st.chat_message("user"):
            st.markdown(mortgage_input)
        with st.chat_message("assistant"):
            with st.spinner("Анализирую..."):
                context_payload = {
                    "question": mortgage_input,
                    "user_profile": {
                        "property_price_kzt": property_price,
                        "down_payment_kzt": down_payment,
                        "down_payment_pct": round(down_pct, 1),
                        "loan_amount_kzt": loan_amount,
                        "term_years": term_years,
                        "monthly_income_kzt": monthly_income,
                        "has_children_3plus": has_children3,
                        "first_mortgage": first_mortgage,
                        "new_building": new_building,
                    },
                    "eligible_programs": [
                        {
                            "name": p["program_name"],
                            "bank": p["bank"],
                            "rate": p["_rate"],
                            "monthly_payment": round(p["_pmt"]),
                            "overpay_mln": round(p["_overpay"] / 1e6, 1),
                        }
                        for p in eligible[:5]
                    ] if eligible else [],
                }
                try:
                    r = requests.post(f"{API_BASE}/api/mortgage-advisor", json=context_payload, timeout=60)
                    r.raise_for_status()
                    answer = r.json()["answer"]
                except Exception as e:
                    answer = f"Ошибка: {e}"
            st.markdown(answer)
        st.session_state.mortgage_messages.append({"role": "assistant", "content": answer})
        st.rerun()
