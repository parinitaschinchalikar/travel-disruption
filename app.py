"""Streamlit UI. Run:  streamlit run app.py"""
from datetime import date, timedelta

import streamlit as st

from tripcheck import ai
from tripcheck.airports import resolve
from tripcheck.pipeline import assess

st.set_page_config(page_title="Trip Disruption Check", page_icon="✈️", layout="centered")

COLORS = {"Low": "#1a7f37", "Moderate": "#b7791f", "High": "#c62828", "Unknown": "#5f6368"}
SEV_LABEL = {0: "none", 1: "minor", 2: "likely delays", 3: "likely cancellations"}


@st.cache_data(ttl=300, show_spinner=False)   # 5-minute cache so repeat clicks don't hammer free APIs
def run(iatas: tuple, iso_date: str):
    from tripcheck.airports import AIRPORTS
    return assess([AIRPORTS[i] for i in iatas], date.fromisoformat(iso_date))


def pick(label, key):
    """Text box -> list of candidate airports -> let the user choose if there are several."""
    text = st.text_input(label, key=key, placeholder="e.g. New York, JFK, SF")
    options = resolve(text)
    if not text:
        return None
    if not options:
        st.error(f"Couldn't find a US airport for '{text}'. Try a 3-letter code like ORD.")
        return None
    if len(options) == 1:
        return options[0]
    return st.selectbox(f"Which airport for '{text}'?", options, format_func=lambda a: a.label, key=key + "_sel")


st.title("✈️ Trip Disruption Check")
st.caption("Enter a US route and date. We check weather, FAA status, airport forecasts and news, then tell you "
           "what could go wrong, why we think so, and what to do.")

c1, c2 = st.columns(2)
with c1:
    origin = pick("From", "origin")
with c2:
    dest = pick("To", "dest")
c3, c4 = st.columns(2)
with c3:
    when = st.date_input("Travel date", value=date.today() + timedelta(days=1), min_value=date.today())
with c4:
    via_text = st.checkbox("Add a connection airport")
via = pick("Connection (hub)", "via") if via_text else None

if st.button("Check my trip", type="primary", disabled=not (origin and dest)):
    stops = [x for x in (origin, via, dest) if x]
    if len({s.iata for s in stops}) < len(stops):
        st.error("Two of your airports are the same. Please change one.")
        st.stop()
    with st.spinner("Checking weather, FAA status, airport forecasts and news... (news lookups are rate-limited, about 20 seconds)"):
        try:
            r = run(tuple(s.iata for s in stops), when.isoformat())
        except Exception as e:
            st.error(f"Something went wrong: {e}")
            st.stop()
    st.session_state["result"] = r

r = st.session_state.get("result")
if r:
    color = COLORS[r["level"]]
    st.markdown(
        f"<div style='background:{color};color:white;padding:18px 22px;border-radius:10px;margin-top:10px'>"
        f"<div style='font-size:14px;opacity:.9'>{r['route']} on {r['date']}</div>"
        f"<div style='font-size:30px;font-weight:700'>{'Could not assess this trip' if r['level'] == 'Unknown' else r['level'] + ' risk of disruption'}</div>"
        f"<div style='font-size:14px'>Confidence in this result: <b>{r['confidence']['label']}</b></div></div>",
        unsafe_allow_html=True)
    st.caption(r["confidence"]["why"])

    a = r["analysis"]
    if not r["ai_used"]:
        st.warning("The AI explanation is unavailable"
                   + (f" ({r['ai_error']})" if r["ai_error"] else "")
                   + ". Showing a simpler rules-based summary. The risk level above does not depend on the AI.")
    st.subheader("Summary")
    st.write(a["summary"])

    evidence_by_id = {e["id"]: e for e in r["evidence"]}

    def show_evidence(ids):
        for i in ids:
            e = evidence_by_id.get(i)
            if not e:
                continue
            link = f" - [source]({e['url']})" if e["url"] else ""
            st.markdown(f"**{i}** · {e['source']} · {e['airport']} · severity: {SEV_LABEL[e['severity']]}{link}  \n"
                        f"{e['title']}  \n_{e['detail']}_  \n"
                        f"<small>Applies: {e['window'] or 'n/a'} · fetched {e['fetched_at']}</small>",
                        unsafe_allow_html=True)

    st.subheader("What could go wrong")
    if not a["risks"]:
        st.info("No specific risks found in the data we could check. That is not a guarantee. See 'What we could not check' below.")
    for risk in a["risks"]:
        with st.expander(f"{risk['title']}  ·  likelihood: {risk['likelihood']}", expanded=True):
            st.write(risk["why"])
            st.markdown("**Evidence**")
            show_evidence(risk["evidence_ids"])

    st.subheader("What to do")
    for act in a["actions"]:
        st.markdown(f"- **{act['action']}**  \n  _{act['when'].replace('_', ' ')}: {act['reason']}_"
                    + (f"  \n  Evidence: {', '.join(act['evidence_ids'])}" if act["evidence_ids"] else ""))

    if a["caveats"]:
        st.subheader("Limits of this analysis")
        for c in a["caveats"]:
            st.markdown(f"- {c}")

    st.subheader("What we checked")
    icon = {"ok": "✅", "failed": "❌", "skipped": "⏭️"}
    for s in r["statuses"]:
        st.markdown(f"{icon[s['state']]} **{s['name']}**: {s['note']}")

    with st.expander("How the risk level was decided"):
        st.markdown("The level comes from fixed rules (not the AI): the worst airport finding sets the level, "
                    "two independent sources agreeing raises it to High, and news only counts if the AI confirmed it is relevant.")
        for line in r["rationale"]:
            st.markdown(f"- {line}")
        if a.get("validation_notes"):
            st.markdown("**AI output checks**")
            for n in a["validation_notes"]:
                st.markdown(f"- {n}")
    with st.expander("All evidence collected"):
        st.dataframe([{k: e[k] for k in ("id", "source", "airport", "severity", "title", "window", "fetched_at")}
                      for e in r["evidence"]], width="stretch")
    st.caption(f"AI provider: {ai.provider() or 'none'} · Data is live; results cached 5 minutes.")
