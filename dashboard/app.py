from datetime import date, datetime
from pathlib import Path

import pandas as pd
import plotly.express as px
import streamlit as st

st.set_page_config(page_title="Qanun Pulse", layout="wide")

DATA = Path(__file__).parent / "data"
NEEDED = ["documents", "versions", "relations", "metrics"]


@st.cache_data(ttl=60)
def load(name: str) -> pd.DataFrame:
    return pd.read_csv(DATA / f"{name}.csv")


def show(df: pd.DataFrame) -> None:
    # st.dataframe() segfaulted in this container; st.table renders static HTML.
    st.table(df.reset_index(drop=True))


if any(not (DATA / f"{n}.csv").exists() for n in NEEDED):
    st.error(
        "No exported data yet. Run the pipeline "
        "(Airflow at http://localhost:8081, or the export module), then refresh."
    )
    st.stop()

stamp = datetime.fromtimestamp((DATA / "documents.csv").stat().st_mtime)
st.sidebar.caption(f"Data exported {stamp:%Y-%m-%d %H:%M}")
st.sidebar.caption("All numbers come from the warehouse marts, exported to CSV.")

st.title("Qanun Pulse")
st.caption("Egyptian legislation: coverage, version timeline, amendment graph, text metrics.")

coverage_tab, timeline_tab, relations_tab, metrics_tab = st.tabs(
    ["Coverage", "Version timeline", "Amendments", "Text metrics"]
)

# ---------------------------------------------------------------- coverage
with coverage_tab:
    docs = load("documents")
    docs["articles"] = docs["articles"].fillna(0).astype(int)
    docs["text_available"] = docs["text_available"].fillna(False).astype(bool)

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Documents known", len(docs))
    c2.metric("Documents with text", int((docs["articles"] > 0).sum()))
    c3.metric("Articles", int(docs["articles"].sum()))
    c4.metric("Chain documents", int(docs["in_chain"].sum()))

    st.caption(
        "32 documents = 24 with articles + 8 chain documents that are scans. "
        "A zero here is the finding, not a bug."
    )

    chart = docs.sort_values("articles")
    fig = px.bar(
        chart,
        x="articles",
        y="document_key",
        orientation="h",
        color="in_chain",
        hover_data=["title_ar", "doc_type", "title_source"],
        labels={"document_key": "document", "in_chain": "in version chain"},
        height=760,
    )
    st.plotly_chart(fig, width="stretch")

    with st.expander("Show document table"):
        show(
            docs[
                [
                    "document_key",
                    "title_ar",
                    "doc_type",
                    "in_chain",
                    "text_available",
                    "articles",
                    "title_source",
                ]
            ].sort_values("articles", ascending=False)
        )

# ---------------------------------------------------------------- timeline
with timeline_tab:
    versions = load("versions")
    versions["valid_from"] = pd.to_datetime(versions["valid_from"], errors="coerce")
    versions["valid_to"] = pd.to_datetime(versions["valid_to"], errors="coerce")

    chains = (
        versions[["base_document_key"]]
        .drop_duplicates()
        .sort_values("base_document_key")["base_document_key"]
        .tolist()
    )
    chain = st.selectbox("Document chain", chains)
    sub = versions[versions["base_document_key"] == chain].sort_values("version_no")

    display = sub.assign(
        valid_from=sub["valid_from"].dt.date,
        valid_to=sub["valid_to"].dt.date,
    )[
        [
            "version_no",
            "version_doc_id",
            "date_status",
            "end_status",
            "valid_from",
            "valid_to",
            "is_current",
        ]
    ]
    show(display)

    as_of = st.date_input("As of", value=date.today())
    d = pd.Timestamp(as_of)

    known = sub[sub["date_status"] == "known"]
    in_force = known[(known["valid_from"] <= d) & (known["valid_to"] > d)]

    if not in_force.empty:
        row = in_force.iloc[-1]
        st.success(
            f"In force on {as_of}: **{row['version_doc_id']}** "
            f"(version {int(row['version_no'])})"
        )
    elif known["valid_from"].min() > d:
        st.info("That date is before the first known version of this document.")
    elif (sub["end_status"] == "unknown").any():
        st.warning(
            "Indeterminate: a later version exists, but the archive does not "
            "state its effective date. The warehouse refuses to guess."
        )
    else:
        st.warning("No version covers that date.")

    plot = known.copy()
    plot["end"] = plot["valid_to"].clip(upper=pd.Timestamp.today())
    plot["label"] = "v" + plot["version_no"].astype(int).astype(str) + " · " + plot["version_doc_id"]

    fig = px.timeline(
        plot,
        x_start="valid_from",
        x_end="end",
        y="label",
        color="end_status",
        height=340,
    )
    fig.update_yaxes(autorange="reversed")
    st.plotly_chart(fig, width="stretch")
    st.caption("Open-ended windows are drawn to today; undated versions are not drawn.")

# ---------------------------------------------------------------- relations
with relations_tab:
    rel = load("relations")
    types = sorted(rel["relation_type"].unique())
    chosen = st.multiselect("Relation type", types, default=types)

    cols = st.columns(len(types))
    for col, rtype in zip(cols, types):
        col.metric(rtype, int((rel["relation_type"] == rtype).sum()))

    view = rel[rel["relation_type"].isin(chosen)].sort_values(
        ["relation_type", "source_document_key"]
    )
    show(
        view[
            [
                "relation_type",
                "source_document_key",
                "target_document_key",
                "is_derived",
                "evidence",
            ]
        ]
    )
    st.caption(
        "is_derived = False are the edges stored in the seed; "
        "is_derived = True are inverses generated by dbt."
    )

# ---------------------------------------------------------------- metrics
with metrics_tab:
    metrics = load("metrics")
    CHOICES = {
        "Average words per article": "avg_words_per_article",
        "Average sentence length (words)": "avg_sentence_length_words",
        "Long-word ratio": "long_word_ratio",
        "Legal-term density (per 1000 words)": "term_density_per_1000_words",
        "Lexical diversity": "lexical_diversity",
        "Total articles": "total_articles",
    }

    choice = st.selectbox("Metric", list(CHOICES))
    column = CHOICES[choice]
    data = metrics.sort_values(column)

    fig = px.bar(
        data,
        x="document_key",
        y=column,
        color="doc_type",
        hover_data=["title_ar"],
        title=choice,
        height=480,
    )
    fig.update_xaxes(tickangle=-45)
    st.plotly_chart(fig, width="stretch")

    st.caption(
        f"{len(data)} documents with text, computed from marts.fct_article "
        f"({int(data['total_articles'].sum())} articles)."
    )

    with st.expander("Show data"):
        show(metrics[["document_key", "title_ar", "doc_type", column]])