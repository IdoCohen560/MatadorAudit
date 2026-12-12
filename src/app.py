"""MatadorAudit — AI-Powered Fairness Auditing Dashboard."""
import os
import sys
import streamlit as st
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go

# Ensure src/ is on the path for imports
sys.path.insert(0, os.path.dirname(__file__))

# Streamlit Cloud re-reads this script on deploy but keeps imported modules cached until a manual
# reboot, so engine fixes would not go live. Reloading is cheap (pure-python, no heavy init).
import importlib
import fairness_engine
import report_generator
importlib.reload(fairness_engine)
importlib.reload(report_generator)
from fairness_engine import FairnessEngine
from report_generator import ReportGenerator

# Resolve paths relative to the repo root (works locally and on Streamlit Cloud)
ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
DATA_DIR = os.path.join(ROOT_DIR, 'data')
LOGO_PATH = os.path.join(ROOT_DIR, 'site', 'assets', 'csun-matador-audit-logo.png')

st.set_page_config(
    page_title="MatadorAudit",
    page_icon=LOGO_PATH if os.path.isfile(LOGO_PATH) else "🎯",
    layout="wide",
    initial_sidebar_state="auto",
)

# Custom CSS
st.markdown("""
<style>
    .metric-card {
        background: rgba(255,255,255,0.05);
        border: 1px solid rgba(255,255,255,0.1);
        border-radius: 12px;
        padding: 20px;
        text-align: center;
    }
    .risk-high { color: #ef4444; font-weight: 900; }
    .risk-medium { color: #f59e0b; font-weight: 700; }
    .risk-low { color: #22c55e; font-weight: 600; }
    .report-box {
        background: rgba(255,255,255,0.03);
        border: 1px solid rgba(207,10,44,0.35);
        padding: 20px;
        border-radius: 10px;
        margin: 12px 0;
    }
</style>
""", unsafe_allow_html=True)


def main():
    if os.path.isfile(LOGO_PATH):
        st.sidebar.image(LOGO_PATH, width="stretch")
    else:
        st.sidebar.title("MatadorAudit")
    st.sidebar.markdown("AI-Powered Fairness Auditing")

    page = st.sidebar.radio("Navigate", [
        "Upload & Analyze",
        "Multi-Audit Dashboard",
        "Fairness Report Card",
        "Proxy Detection",
        "What-If Simulator",
        "AI Q&A Assistant",
        "Export Report",
        "About",
    ])

    # Data loading
    if 'df' not in st.session_state:
        st.session_state.df = None
        st.session_state.engine = None
        st.session_state.report = None

    if page == "Upload & Analyze":
        upload_page()
    elif page == "Multi-Audit Dashboard":
        multi_audit_page()
    elif page == "Fairness Report Card":
        report_page()
    elif page == "Proxy Detection":
        proxy_page()
    elif page == "What-If Simulator":
        simulator_page()
    elif page == "AI Q&A Assistant":
        qa_page()
    elif page == "Export Report":
        export_page()
    elif page == "About":
        about_page()


def upload_page():
    st.title("Upload & Analyze")
    st.markdown("Upload a dataset or use our synthetic CSUN demo data to begin a fairness audit.")

    col1, col2 = st.columns(2)

    with col1:
        uploaded = st.file_uploader("Upload CSV", type=['csv'])
        if uploaded:
            st.session_state.df = pd.read_csv(uploaded)
            st.success(f"Loaded {len(st.session_state.df)} records")

    with col2:
        st.markdown("**Load Demo Data:**")
        if st.button("CSUN Standard Demo", width="stretch"):
            st.session_state.df = pd.read_csv(os.path.join(DATA_DIR, "csun_synthetic_students.csv"))
            st.success("Loaded standard demo: 5,000 records with moderate biases")
        if st.button("CSUN High Bias Demo", width="stretch"):
            filepath = os.path.join(DATA_DIR, "csun_high_bias.csv")
            if os.path.exists(filepath):
                st.session_state.df = pd.read_csv(filepath)
                st.success("Loaded high-bias demo: 5,000 records with severe biases")
            else:
                st.error("High bias dataset not found. Run scripts/generate_extra_datasets.py first.")
        if st.button("CSUN Fair Demo", width="stretch"):
            filepath = os.path.join(DATA_DIR, "csun_fair.csv")
            if os.path.exists(filepath):
                st.session_state.df = pd.read_csv(filepath)
                st.success("Loaded fair demo: 5,000 records with no systematic bias")
            else:
                st.error("Fair dataset not found. Run scripts/generate_extra_datasets.py first.")
        st.caption("All demo data is synthetic. See About page for sources.")

    if st.session_state.df is not None:
        df = st.session_state.df
        st.markdown("---")
        st.subheader("Dataset Overview")

        c1, c2, c3, c4 = st.columns(4)
        c1.metric("Records", f"{len(df):,}")
        c2.metric("Features", len(df.columns))
        c3.metric("Demographic Cols", len(detect_demographic_cols(df)))
        c4.metric("Outcome Cols", len(detect_outcome_cols(df)))

        # Auto-detect demographics
        demo_cols = detect_demographic_cols(df)
        outcome_cols = detect_outcome_cols(df)

        st.markdown("#### Detected Columns")
        col_a, col_b = st.columns(2)
        with col_a:
            st.markdown("**Demographic columns:**")
            for c in demo_cols:
                st.markdown(f"- `{c}`")
        with col_b:
            st.markdown("**Outcome/decision columns:**")
            for c in outcome_cols:
                st.markdown(f"- `{c}`")

        # Configure analysis
        st.markdown("---")
        st.subheader("Configure Analysis")

        selected_demo = st.selectbox("Primary demographic column", demo_cols, index=0)
        selected_outcome = st.selectbox("Outcome column to audit", outcome_cols, index=0)

        if st.button("Run Fairness Analysis", type="primary", width="stretch"):
            with st.spinner("Computing fairness metrics..."):
                engine = FairnessEngine(df, selected_demo, selected_outcome)
                engine.compute_all()
                st.session_state.engine = engine
                st.session_state.selected_demo = selected_demo
                st.session_state.selected_outcome = selected_outcome

            st.success("Analysis complete! Navigate to the Report Card tab.")

            # Preview
            results = engine.results
            st.markdown("#### Quick Results")
            st.caption("These three numbers tell you whether the system treats all groups equally. Think of them like a health checkup for fairness.")

            metric_cols = st.columns(3)
            dp = results['demographic_parity']
            eo = results['equalized_odds']
            di = results['disparate_impact']

            with metric_cols[0]:
                risk = risk_level(dp['disparity'])
                st.metric("Parity Gap", f"{dp['disparity']:.3f}")
                if risk == "HIGH":
                    st.error("Large gap between groups")
                elif risk == "MEDIUM":
                    st.warning("Moderate gap")
                else:
                    st.success("Groups treated similarly")

            with metric_cols[1]:
                risk = risk_level(eo['gap'])
                st.metric("Odds Gap", fmt(eo['gap']))
                if risk == "HIGH":
                    st.error("System works unevenly")
                elif risk == "MEDIUM":
                    st.warning("Some unevenness")
                elif risk == "N/A":
                    st.info("Needs a gpa column")
                else:
                    st.success("System works evenly")

            with metric_cols[2]:
                st.metric("Impact Ratio", f"{di['ratio']:.3f}")
                if di_risk(di['ratio']) == "HIGH":
                    st.error("Fails the four-fifths rule")
                else:
                    st.success("Passes legal standard")

            # Group breakdown chart
            st.markdown("#### Outcome Rates by Group")
            st.caption("Each bar shows what percentage of students in that group received a positive outcome. "
                       "If all bars are roughly the same height, the system is fair. "
                       "If one bar is much shorter than the others, that group is being disadvantaged.")
            rates = engine.group_rates()
            fig = px.bar(
                rates, x='group', y='rate',
                color='rate',
                color_continuous_scale=['#ef4444', '#f59e0b', '#22c55e'],
                labels={'group': selected_demo, 'rate': 'Positive Outcome Rate'},
            )
            fig.update_layout(
                template='plotly_dark',
                paper_bgcolor='rgba(0,0,0,0)',
                plot_bgcolor='rgba(0,0,0,0)',
                showlegend=False,
            )
            st.plotly_chart(fig, width="stretch")

            # Quick next steps
            st.markdown("---")
            st.markdown("#### What to do next")
            st.markdown(f"""
            - Go to **Fairness Report Card** for a detailed plain-English report with risk levels and recommended actions
            - Go to **Proxy Detection** to check if any input variables are acting as hidden stand-ins for `{selected_demo}`
            - Go to **What-If Simulator** to explore how adjusting decision thresholds could improve fairness
            - Go to **Multi-Audit Dashboard** to run all 8 audit scenarios at once
            """)

        st.markdown("---")
        with st.expander("Preview raw data"):
            st.dataframe(df.head(50))


def multi_audit_page():
    st.title("Multi-Audit Dashboard")
    st.markdown("Run all pre-configured fairness audits at once across multiple university systems.")

    if st.session_state.df is None:
        st.info("Load data first from the Upload & Analyze tab, or click below to use demo data.")
        if st.button("Load Standard Demo and Run All Audits", type="primary"):
            st.session_state.df = pd.read_csv(os.path.join(DATA_DIR, "csun_synthetic_students.csv"))
        else:
            return

    df = st.session_state.df

    # Define all audit scenarios
    AUDITS = {}

    # Only add audits for columns that exist in the dataset
    if 'financial_aid_approved' in df.columns:
        AUDITS['Financial Aid Approval'] = {
            'demo': 'race_ethnicity', 'outcome': 'financial_aid_approved',
            'desc': 'Are students from all racial/ethnic backgrounds approved for financial aid at equal rates?',
            'color': '#CF0A2C',
        }
    if 'stem_rec_quality' in df.columns:
        df['_stem_good'] = df['stem_rec_quality'] >= 0.75
        AUDITS['STEM Recommendation Quality'] = {
            'demo': 'race_ethnicity', 'outcome': '_stem_good',
            'desc': 'Do all students receive equally high-quality STEM course recommendations?',
            'color': '#3b82f6',
        }
    if 'plagiarism_flagged' in df.columns:
        AUDITS['Plagiarism Detection'] = {
            'demo': 'race_ethnicity', 'outcome': 'plagiarism_flagged',
            'desc': 'Are some groups flagged for plagiarism at disproportionately higher rates?',
            'color': '#8b5cf6', 'adverse': True,
        }
    if 'admitted' in df.columns:
        AUDITS['Admissions Screening'] = {
            'demo': 'race_ethnicity', 'outcome': 'admitted',
            'desc': 'Do admissions screening tools produce equitable outcomes across demographics?',
            'color': '#22c55e',
        }
    if 'at_risk_flag' in df.columns:
        AUDITS['At-Risk Flagging'] = {
            'demo': 'race_ethnicity', 'outcome': 'at_risk_flag',
            'desc': 'Are "at-risk" prediction flags disproportionately applied to certain groups?',
            'color': '#f59e0b', 'adverse': True,
        }
    if 'scholarship_awarded' in df.columns:
        AUDITS['Scholarship Allocation'] = {
            'demo': 'race_ethnicity', 'outcome': 'scholarship_awarded',
            'desc': 'Is scholarship funding distributed equitably across racial/ethnic groups?',
            'color': '#06b6d4',
        }
    if 'competitive_program_rec' in df.columns:
        df['_comp_good'] = df['competitive_program_rec'] >= 0.70
        AUDITS['Advising: Competitive Programs'] = {
            'demo': 'race_ethnicity', 'outcome': '_comp_good',
            'desc': 'Are students from all backgrounds equally recommended for competitive programs?',
            'color': '#ec4899',
        }
    if 'financial_aid_approved' in df.columns and 'gender' in df.columns:
        AUDITS['Financial Aid by Gender'] = {
            'demo': 'gender', 'outcome': 'financial_aid_approved',
            'desc': 'Is financial aid approval equitable across gender identities?',
            'color': '#a855f7',
        }

    if not AUDITS:
        st.warning("No auditable outcome columns detected in this dataset.")
        return

    # View mode selector
    view = st.radio("View mode", ["Summary Cards", "Detailed Charts", "Comparison Table"],
                     horizontal=True)

    # Run all audits
    with st.spinner("Running all audits..."):
        audit_results = {}
        for name, config in AUDITS.items():
            engine = FairnessEngine(df, config['demo'], config['outcome'])
            engine.compute_all()
            audit_results[name] = {
                'engine': engine,
                'config': config,
                'dp': engine.results['demographic_parity']['disparity'],
                'di': engine.results['disparate_impact']['ratio'],
                'eo': engine.results['equalized_odds']['gap'],
                # For a flag (plagiarism, at-risk) the most-flagged group fares worst.
                'worst': engine.group_rates().iloc[0 if config.get('adverse') else -1],
            }

    if view == "Summary Cards":
        _render_summary_cards(audit_results)
    elif view == "Detailed Charts":
        _render_detailed_charts(audit_results)
    elif view == "Comparison Table":
        _render_comparison_table(audit_results)


def _render_summary_cards(audit_results):
    """Grid of cards showing risk level and key stat for each audit."""
    cols = st.columns(2)
    for i, (name, data) in enumerate(audit_results.items()):
        with cols[i % 2]:
            di = data['di']
            dp = data['dp']
            level = overall_risk(di, dp, data['eo'])
            risk, risk_color = f"{level} RISK", RISK_COLOR[level]

            st.markdown(f"""
            <div style="background:rgba(255,255,255,0.03);border:1px solid {data['config']['color']}55;
                        border-radius:12px;
                        padding:20px;margin-bottom:16px">
                <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px">
                    <strong style="font-size:16px">{name}</strong>
                    <span style="background:{risk_color}22;color:{risk_color};padding:3px 10px;
                                 border-radius:6px;font-size:12px;font-weight:800">{risk}</span>
                </div>
                <p style="color:#71717a;font-size:13px;margin-bottom:12px">{data['config']['desc']}</p>
                <div style="display:flex;gap:24px">
                    <div><span style="font-size:24px;font-weight:900;color:{risk_color}">{di:.3f}</span>
                         <br><span style="font-size:11px;color:#71717a">Disparate Impact</span></div>
                    <div><span style="font-size:24px;font-weight:900">{dp:.3f}</span>
                         <br><span style="font-size:11px;color:#71717a">Parity Gap</span></div>
                    <div><span style="font-size:14px;color:#71717a">Most affected: <strong style="color:#e4e4e7">{data['worst']['group']}</strong>
                         ({'most flagged' if data['config'].get('adverse') else 'lowest rate'}, {data['worst']['rate']:.1%})</span></div>
                </div>
            </div>
            """, unsafe_allow_html=True)


def _render_detailed_charts(audit_results):
    """Full charts for each audit."""
    selected = st.selectbox("Select audit to view in detail",
                             list(audit_results.keys()))
    data = audit_results[selected]
    engine = data['engine']
    config = data['config']

    st.markdown(f"**{config['desc']}**")
    st.caption(f"Demographic dimension: `{config['demo']}` | Outcome: `{config['outcome']}`")

    # Metrics row
    c1, c2, c3 = st.columns(3)
    with c1:
        st.metric("Demographic Parity Gap", f"{data['dp']:.4f}")
        st.caption("Difference between highest and lowest group rates. >0.10 = concern.")
    with c2:
        st.metric("Equalized Odds Gap", fmt(data['eo'], 4))
        st.caption("Outcome-rate gap between groups among students with the same GPA standing (at least 2.0, or below).")
    with c3:
        di_pass = "PASS" if data['di'] >= 0.8 else "FAIL"
        st.metric("Disparate Impact Ratio", f"{data['di']:.4f}")
        st.caption(f"EEOC four-fifths rule: {'Passing' if data['di'] >= 0.8 else 'Below 0.80 threshold'}.")

    # Bar chart
    rates = engine.group_rates()
    fig = px.bar(
        rates, x='group', y='rate',
        color='rate',
        color_continuous_scale=['#ef4444', '#f59e0b', '#22c55e'],
        labels={'group': config['demo'], 'rate': 'Positive Outcome Rate'},
        title=f'{selected} — Outcome Rate by {config["demo"]}'
    )
    fig.update_layout(
        template='plotly_dark',
        paper_bgcolor='rgba(0,0,0,0)',
        plot_bgcolor='rgba(0,0,0,0)',
        showlegend=False,
        yaxis_tickformat='.0%',
        dragmode=False,
        xaxis=dict(fixedrange=True),
        yaxis=dict(fixedrange=True),
    )
    st.plotly_chart(fig, width="stretch", config={'displayModeBar': False})

    # Report
    render_report_inline(engine)


def _render_comparison_table(audit_results):
    """Side-by-side comparison table of all audits."""
    rows = []
    for name, data in audit_results.items():
        di = data['di']
        dp = data['dp']
        risk = overall_risk(di, dp, data['eo'])
        rows.append({
            'Audit': name,
            'Risk': risk,
            'DI': f"{di:.3f}",
            '4/5': 'PASS' if di >= 0.8 else 'FAIL',
            'Parity Gap': f"{dp:.3f}",
            'EO Gap': fmt(data['eo'], 3),
            'Most Affected': data['worst']['group'],
            'Its Rate': f"{data['worst']['rate']:.1%}",
        })

    table_df = pd.DataFrame(rows)
    st.dataframe(table_df, width="stretch", hide_index=True)

    st.markdown("---")
    st.markdown("**How to read this table:**")
    st.markdown("""
    - **DI** (disparate impact) below 0.80 fails the EEOC four-fifths rule
    - **Parity Gap** above 0.10 indicates significant disparity
    - **Risk** combines both metrics, the same rating as the Fairness Report Card
    - **Most Affected** is the group with the worst outcome: the lowest rate, or for flags like plagiarism and at-risk, the highest
    """)


def report_page():
    st.title("Fairness Report Card")

    if st.session_state.engine is None:
        st.warning("Run an analysis first from the Upload & Analyze tab.")
        return

    engine = st.session_state.engine
    results = engine.results

    # Header metrics
    c1, c2, c3 = st.columns(3)
    dp = results['demographic_parity']
    eo = results['equalized_odds']
    di = results['disparate_impact']

    with c1:
        risk = risk_level(dp['disparity'])
        st.markdown(f"### Demographic Parity")
        st.markdown(f"## {dp['disparity']:.3f}")
        st.markdown(f"**{risk} RISK**")
        st.caption("Gap between highest and lowest group outcome rates. >0.10 = concern.")

    with c2:
        risk = risk_level(eo['gap'])
        st.markdown(f"### Equalized Odds Gap")
        st.markdown(f"## {fmt(eo['gap'])}")
        st.markdown(f"**{risk} RISK**")
        st.caption("Outcome-rate gap between groups among students with the same GPA standing (at least 2.0, or below).")

    with c3:
        st.markdown(f"### Disparate Impact Ratio")
        st.markdown(f"## {di['ratio']:.3f}")
        st.markdown(f"**{'FAILS' if di_risk(di['ratio']) == 'HIGH' else 'PASSES'} the four-fifths rule**")
        st.caption("Ratio of lowest to highest group rate. <0.80 fails the EEOC four-fifths rule.")

    st.markdown("---")

    # AI Report
    st.subheader("AI-Generated Narrative Report")

    use_ai = st.checkbox("Generate AI report with Claude", value=False)
    if use_ai:
        api_key = st.text_input("Anthropic API Key", type="password")
        if api_key and st.button("Generate Report"):
            with st.spinner("Claude is analyzing your fairness data..."):
                try:
                    report = ReportGenerator(api_key).generate(engine)
                except Exception as e:  # bad key, retired model, network: show why, keep the built-in report
                    report = None
                    st.error(f"Claude could not generate the report ({type(e).__name__}: {str(e)[:200]}). The built-in report is below.")
                    render_report_inline(engine)
            if report:
                st.session_state.report = report
                st.markdown(f"<div class='report-box'>{report}</div>", unsafe_allow_html=True)
    else:
        # Native Streamlit report
        render_report_inline(engine)

    # Group comparison chart
    st.markdown("---")
    st.subheader("Group Comparison")
    st.caption("This chart shows the positive outcome rate for each demographic group. "
               "Taller bars = higher rates. If one group's bar is noticeably shorter, "
               "that group is receiving fewer positive outcomes than the others. "
               "The color also indicates fairness: green = good, red = concern.")
    rates = engine.group_rates()
    fig = px.bar(
        rates, x='group', y='rate',
        color='rate',
        color_continuous_scale=['#ef4444', '#f59e0b', '#22c55e'],
        labels={'group': st.session_state.selected_demo, 'rate': 'Positive Outcome Rate'},
        title=f"Outcome rates by {st.session_state.selected_demo}"
    )
    fig.update_layout(template='plotly_dark', paper_bgcolor='rgba(0,0,0,0)', plot_bgcolor='rgba(0,0,0,0)')
    st.plotly_chart(fig, width="stretch")


def proxy_page():
    st.title("Proxy Discrimination Detection")

    if st.session_state.df is None:
        st.warning("Load data first from the Upload & Analyze tab.")
        return

    df = st.session_state.df
    st.markdown("""
    **What this page does:** It checks whether any variables in your data are secretly
    linked to a protected characteristic like race. For example, if "zip code" strongly
    predicts a student's race, then any system using zip code is indirectly using race
    to make decisions — even if race is never mentioned. This is called **proxy discrimination**.
    """)

    demo_cols = detect_demographic_cols(df)
    selected = st.selectbox("Check proxies for:", demo_cols, index=0)

    if st.button("Run Proxy Analysis", type="primary"):
        with st.spinner("Analyzing correlations..."):
            from fairness_engine import FairnessEngine
            correlations = FairnessEngine.proxy_detection(df, selected)

        if correlations:
            st.markdown("### Proxy Correlation Results")

            for item in correlations:
                col = item['column']
                corr = item['correlation']
                risk = item.get('risk', "HIGH" if abs(corr) > 0.25 else ("MEDIUM" if abs(corr) > 0.15 else "LOW"))
                color = '#ef4444' if risk == 'HIGH' else ('#f59e0b' if risk == 'MEDIUM' else '#22c55e')

                st.markdown(f"""
                <div style="display:flex;align-items:center;gap:16px;padding:12px;margin:8px 0;
                            background:{color}0d;border-radius:8px;
                            border:1px solid {color}40">
                    <div style="min-width:200px;font-weight:600">{col}</div>
                    <div style="flex:1">
                        <div style="height:20px;background:rgba(255,255,255,0.05);border-radius:4px;overflow:hidden">
                            <div style="height:100%;width:{abs(corr)*100}%;background:{color};border-radius:4px"></div>
                        </div>
                    </div>
                    <div style="min-width:60px;text-align:right;font-weight:700;color:{color}">{corr:.3f}</div>
                    <div style="min-width:80px;text-align:center;font-size:12px;padding:2px 8px;
                                background:{color}22;color:{color};border-radius:4px;font-weight:700">{risk}</div>
                </div>
                """, unsafe_allow_html=True)

            # Next steps for proxy findings
            high_proxies = [c for c in correlations if c.get('risk') == 'HIGH']
            if high_proxies:
                st.markdown("---")
                st.markdown("### What to do about proxy variables")
                st.markdown(f"""
                **{len(high_proxies)} high-risk proxy variable(s) detected.** These variables
                strongly correlate with the protected attribute `{selected}`, meaning any AI system
                using them as inputs may be indirectly discriminating based on {selected}.

                **Recommended actions:**
                1. **Audit downstream systems** -- check if the flagged variables are used as inputs
                   in any AI model or decision rule. If so, those systems likely have disparate impact.
                2. **Test with and without** -- re-run the fairness analysis after removing each proxy
                   variable to measure its contribution to the overall disparity.
                3. **Consult Institutional Research** -- verify whether the correlations reflect real
                   structural factors (e.g., geographic segregation) or data artifacts.
                4. **Report to the Office of Equity and Diversity** -- proxy discrimination findings
                   should be shared with equity officers, especially for variables used in financial
                   aid, admissions, or academic integrity systems.
                """)

            # Heatmap
            st.markdown("### Correlation Heatmap")
            numeric_df = df.select_dtypes(include=['number', 'bool']).copy()
            # Encode the selected demographic
            if df[selected].dtype == 'object':
                numeric_df[selected + '_encoded'] = pd.Categorical(df[selected]).codes

            corr_matrix = numeric_df.corr()
            fig = px.imshow(
                corr_matrix,
                color_continuous_scale='RdBu_r',
                zmin=-1, zmax=1,
                title="Feature Correlation Matrix"
            )
            fig.update_layout(template='plotly_dark', paper_bgcolor='rgba(0,0,0,0)', height=500)
            st.plotly_chart(fig, width="stretch")
        else:
            st.info("No significant proxy correlations detected.")
            st.markdown("""
            **What this means:** No variables in this dataset show a statistically significant
            correlation with the selected demographic attribute. This is a positive finding, but
            it does not guarantee the absence of bias -- only that proxy discrimination through
            simple correlations is not present. More complex interactions may still exist.
            """)


def simulator_page():
    st.title("What-If Simulator")

    if st.session_state.df is None or st.session_state.engine is None:
        st.warning("Run an analysis first from the Upload & Analyze tab.")
        return

    df = st.session_state.df
    engine = st.session_state.engine

    st.markdown("""
    **What this page does:** Many AI systems use a cutoff score to make decisions — for example,
    "students with a persistence score above 0.55 get financial aid." But that cutoff might
    unfairly exclude certain groups. This simulator lets you **drag the cutoff up or down**
    and instantly see how it changes the outcome for each demographic group. The goal is to
    find a cutoff that is both accurate and fair.
    """)

    # Only works for numeric outcome columns with a threshold
    outcome = st.session_state.selected_outcome
    demo = st.session_state.selected_demo

    # Find a numeric column that could serve as a threshold basis
    numeric_cols = [c for c in df.select_dtypes(include=['number']).columns
                    if c not in detect_demographic_cols(df)]

    if not numeric_cols:
        st.warning("No numeric columns available for threshold simulation.")
        return

    threshold_col = st.selectbox("Variable to threshold on:", numeric_cols,
                                  index=numeric_cols.index('predicted_persistence')
                                  if 'predicted_persistence' in numeric_cols else 0)

    col_min = float(df[threshold_col].min())
    col_max = float(df[threshold_col].max())
    col_mean = float(df[threshold_col].mean())

    threshold = st.slider(
        f"Decision threshold for `{threshold_col}`",
        min_value=col_min,
        max_value=col_max,
        value=col_mean,
        step=(col_max - col_min) / 100,
    )

    # Recompute with new threshold
    simulated_outcome = df[threshold_col] >= threshold
    sim_engine = FairnessEngine(df, demo, outcome)
    sim_engine.df['__sim_outcome'] = simulated_outcome
    sim_engine.outcome_col = '__sim_outcome'
    sim_engine.compute_all()

    orig = engine.results
    sim = sim_engine.results

    st.markdown("### Metric Comparison")
    st.caption("These numbers update as you move the slider. The small green/red numbers show the change from the original. "
               "Green arrows on Parity Gap and Odds Gap mean the disparity is shrinking (good). "
               "Green arrows on Disparate Impact mean the ratio is improving toward 1.0 (good).")
    c1, c2, c3, c4 = st.columns(4)

    with c1:
        orig_rate = df[outcome].mean() if df[outcome].dtype == bool else (df[outcome] == True).mean()
        sim_rate = simulated_outcome.mean()
        delta = sim_rate - orig_rate
        st.metric("Approval Rate", f"{sim_rate:.1%}", f"{delta:+.1%}")

    with c2:
        orig_dp = orig['demographic_parity']['disparity']
        sim_dp = sim['demographic_parity']['disparity']
        st.metric("Dem. Parity Gap", f"{sim_dp:.3f}", f"{sim_dp - orig_dp:+.3f}",
                  delta_color="inverse")

    with c3:
        orig_eo = orig['equalized_odds']['gap']
        sim_eo = sim['equalized_odds']['gap']
        st.metric("Eq. Odds Gap", fmt(sim_eo), None if sim_eo != sim_eo or orig_eo != orig_eo else f"{sim_eo - orig_eo:+.3f}",
                  delta_color="inverse")

    with c4:
        orig_di = orig['disparate_impact']['ratio']
        sim_di = sim['disparate_impact']['ratio']
        st.metric("Disparate Impact", f"{sim_di:.3f}", f"{sim_di - orig_di:+.3f}")

    # Side-by-side group rates
    st.markdown("### Group Outcome Rates — Before vs After")
    st.caption("Gray bars = the original rates. Red bars = the rates with your new threshold. "
               "If the red bars are more equal in height than the gray bars, your threshold change is improving fairness.")
    orig_rates = engine.group_rates()
    sim_rates = sim_engine.group_rates()

    orig_rates['scenario'] = 'Original'
    sim_rates['scenario'] = f'Threshold = {threshold:.3f}'
    combined = pd.concat([orig_rates, sim_rates])

    fig = px.bar(
        combined, x='group', y='rate', color='scenario',
        barmode='group',
        color_discrete_sequence=['#666', '#CF0A2C'],
        labels={'group': demo, 'rate': 'Positive Outcome Rate'},
    )
    fig.update_layout(template='plotly_dark', paper_bgcolor='rgba(0,0,0,0)', plot_bgcolor='rgba(0,0,0,0)')
    st.plotly_chart(fig, width="stretch")

    # Next steps
    st.markdown("---")
    st.subheader("Next Steps After Simulation")
    if sim_di >= 0.8 and sim_dp < 0.1:
        st.success(f"At threshold {threshold:.2f}, the system passes the four-fifths rule and shows acceptable parity.")
    st.markdown(f"""
    1. **Document the optimal threshold** -- the threshold of **{threshold:.2f}** produces a disparate
       impact ratio of **{sim_di:.3f}** {"(passing)" if sim_di >= 0.8 else "(failing)"} the four-fifths rule,
       with an overall approval rate of **{simulated_outcome.mean():.1%}**.

    2. **Present trade-offs to leadership** -- prepare a brief for the department head showing the
       current vs. proposed threshold, the fairness improvement, and the cost in terms of changed outcomes.

    3. **Pilot before deploying** -- apply the adjusted threshold to one semester as a pilot. Monitor
       actual outcomes and compare against this simulation.

    4. **This is exploratory only** -- any changes to real decision thresholds must go through
       institutional review, including the department head, Institutional Research, and the Office
       of Equity and Diversity.
    """)


# --- Helpers ---

def detect_demographic_cols(df):
    demo_keywords = ['race', 'ethnicity', 'gender', 'sex', 'disability', 'first_gen',
                     'pell', 'income', 'age_group', 'veteran']
    return [c for c in df.columns if any(k in c.lower() for k in demo_keywords)]


def detect_outcome_cols(df):
    outcome_keywords = ['approved', 'admitted', 'flagged', 'decision', 'outcome',
                        'accepted', 'denied', 'selected', 'recommended', 'score', 'quality']
    return [c for c in df.columns if any(k in c.lower() for k in outcome_keywords)]


def fmt(x, d=3):
    """Format a metric; NaN means it could not be computed for this data (e.g. equalized odds without a gpa column)."""
    return "n/a" if x != x else f"{x:.{d}f}"


def di_risk(ratio):
    """Disparate impact is pass/fail under the EEOC four-fifths rule; used on every page."""
    return "LOW" if ratio >= 0.8 else "HIGH"


def overall_risk(di, dp, eo=float('nan')):
    """One overall audit rating (report card, summary cards, comparison table, landing page JS).
    Never milder than any single metric's badge; an unavailable EO gap (NaN) is ignored."""
    gap = max(abs(dp), 0 if eo != eo else abs(eo))
    if di < 0.6 or gap > 0.2:
        return "CRITICAL"
    if di < 0.8 or gap > 0.1:
        return "HIGH"
    if di < 0.9 or gap > 0.05:
        return "MEDIUM"
    return "LOW"


RISK_COLOR = {"CRITICAL": "#ef4444", "HIGH": "#ef4444", "MEDIUM": "#f59e0b", "LOW": "#22c55e"}


def risk_level(disparity):
    if disparity != disparity:
        return "N/A"
    if abs(disparity) > 0.15:
        return "HIGH"
    elif abs(disparity) > 0.08:
        return "MEDIUM"
    return "LOW"


def render_report_inline(engine):
    """Render the fairness report using native Streamlit components."""
    r = engine.results
    dp = r['demographic_parity']
    di = r['disparate_impact']
    eo = r['equalized_odds']
    rates = engine.group_rates()

    best = rates.loc[rates['rate'].idxmax()]
    worst = rates.loc[rates['rate'].idxmin()]

    gap = best['rate'] - worst['rate']
    is_high_risk = di['ratio'] < 0.8 or abs(dp['disparity']) > 0.1

    # Overall risk
    level = overall_risk(di['ratio'], dp['disparity'], eo['gap'])
    risk_type = {"CRITICAL": "error", "HIGH": "error", "MEDIUM": "warning", "LOW": "success"}[level]

    # Header
    st.markdown("### Fairness Report Card")
    st.markdown(f"**Audit:** `{engine.outcome_col}` by `{engine.demo_col}` | **Records:** {len(engine.df):,}")

    if risk_type == "error":
        st.error(f"Overall Risk Level: {level}")
    elif risk_type == "warning":
        st.warning(f"Overall Risk Level: {level}")
    else:
        st.success(f"Overall Risk Level: {level}")

    st.markdown("---")

    # What the numbers mean
    st.markdown("#### What the numbers mean")

    with st.expander(f"Demographic Parity Gap: **{dp['disparity']:.3f}**", expanded=True):
        st.markdown(f"""
        The difference in positive outcome rates between the best- and worst-performing groups.
        A gap of 0 means all groups have identical rates.

        {"Your gap of **" + f"{dp['disparity']:.3f}" + "** exceeds the 0.10 threshold, meaning there is a statistically meaningful difference in how groups are treated." if abs(dp['disparity']) > 0.1 else "Your gap of **" + f"{dp['disparity']:.3f}" + "** is within acceptable bounds (below 0.10)."}

        *Source: Dwork et al., "Fairness through Awareness," ITCS 2012*
        """)

    with st.expander(f"Disparate Impact Ratio: **{di['ratio']:.3f}**", expanded=True):
        st.markdown(f"""
        The ratio of the lowest group's rate to the highest group's rate, based on the
        EEOC "four-fifths rule" (Uniform Guidelines on Employee Selection Procedures, 1978).

        Under Title VII of the Civil Rights Act, a ratio below **0.80** is considered
        evidence of potential adverse impact.

        {"**Your ratio of " + f"{di['ratio']:.3f}" + " is below the 0.80 threshold. This may constitute adverse impact.**" if di['ratio'] < 0.8 else "**Your ratio of " + f"{di['ratio']:.3f}" + " meets the legal threshold.**"}

        *Source: Griggs v. Duke Power Co., 401 U.S. 424 (1971)*
        """)

    with st.expander(f"Equalized Odds Gap: **{fmt(eo['gap'])}**", expanded=True):
        st.markdown(f"""
        Whether equally qualified students get the same outcome regardless of group.
        MatadorAudit treats GPA of at least 2.0 as "qualified" and reports the larger
        between-group gap among qualified and among unqualified students.
        Shows n/a when the data has no gpa column.

        *Source: Hardt, Price & Srebro, "Equality of Opportunity in Supervised Learning," NeurIPS 2016*
        """)

    st.markdown("---")

    # Key finding
    st.markdown("#### Key Finding")
    st.info(f"**{worst['group']}** students have the lowest positive outcome rate at "
            f"**{worst['rate']:.1%}**, compared to **{best['rate']:.1%}** for "
            f"**{best['group']}** students — a gap of **{gap:.1%}**.")

    st.markdown("---")

    # Next steps
    if is_high_risk:
        st.markdown("#### Recommended Next Steps")
        st.error("Immediate action recommended based on the metrics above.")

        st.markdown("""
        1. **Escalate to the appropriate office** — Share this report with the department
           head or director responsible for the system being audited. For financial aid,
           contact the Financial Aid Director. For admissions, the Director of Admissions.
           For academic systems, the Associate Dean.

        2. **Convene a review committee** — Form a cross-functional team including the
           Office of Equity and Diversity, the department that owns the system, Institutional
           Research for data validation, and IT/data science staff. Schedule a meeting within 30 days.

        3. **Investigate root causes** — Use the Proxy Detection tab to identify which input
           variables may be driving the disparity. Common causes: zip code correlating with
           race, historical data reflecting past discrimination, "predicted success" scores
           trained on biased outcomes.

        4. **Test alternative thresholds** — Use the What-If Simulator to explore whether
           adjusting decision thresholds can reduce the disparity while maintaining acceptable
           accuracy. Document the trade-offs.

        5. **Document and monitor** — Export this report as a PDF (Export Report tab) and file
           it as part of the department's equity review. Schedule a follow-up audit in 90 days.
           This supports WASC/WSCUC accreditation requirements.

        6. **Consider external review** — For disparate impact ratios below 0.60, consult the
           Office of General Counsel regarding compliance with Title VII and applicable state
           regulations.
        """)
    else:
        st.markdown("#### Status: Within Acceptable Bounds")
        st.success("Current metrics meet established fairness thresholds.")

        st.markdown("""
        1. **Continue regular monitoring** — Schedule quarterly fairness audits to ensure
           metrics remain within acceptable ranges. Disparities can emerge gradually as
           student populations shift or systems are updated.

        2. **Document this baseline** — Export this report as a PDF and file it as your
           baseline measurement. Future audits should be compared against this baseline
           to detect any regression.

        3. **Expand audit coverage** — If this system passes, audit other university AI
           systems using the Multi-Audit Dashboard. A passing result here does not guarantee
           fairness in other systems.
        """)


def qa_page():
    # Custom CSS for chat UI
    st.markdown("""
    <style>
        .qa-header {
            background: linear-gradient(135deg, #CF0A2C 0%, #A00823 100%);
            padding: 24px 28px;
            border-radius: 16px;
            margin-bottom: 24px;
        }
        .qa-header h2 { color: white; margin: 0 0 4px 0; font-size: 24px; }
        .qa-header p { color: rgba(255,255,255,0.8); margin: 0; font-size: 14px; }
        .qa-context {
            background: rgba(255,255,255,0.03);
            border: 1px solid rgba(255,255,255,0.08);
            border-radius: 12px;
            padding: 16px 20px;
            margin-bottom: 16px;
            font-size: 13px;
        }
        .qa-context strong { color: #CF0A2C; }

        /* Chat input styling */
        @keyframes borderPulse {
            0%, 100% { border-color: rgba(207, 10, 44, 0.3); box-shadow: 0 0 0 0 rgba(207, 10, 44, 0); }
            50% { border-color: rgba(207, 10, 44, 0.6); box-shadow: 0 0 12px 2px rgba(207, 10, 44, 0.15); }
        }
        .stChatInput {
            position: relative;
        }
        .stChatInput > div {
            border: 2px solid rgba(207, 10, 44, 0.3) !important;
            border-radius: 16px !important;
            background: rgba(18, 18, 26, 0.95) !important;
            padding: 4px !important;
            animation: borderPulse 3s ease-in-out infinite;
            transition: all 0.3s ease !important;
        }
        .stChatInput > div:focus-within {
            border-color: #CF0A2C !important;
            box-shadow: 0 0 20px 4px rgba(207, 10, 44, 0.25) !important;
            animation: none;
        }
        .stChatInput textarea {
            font-size: 15px !important;
            padding: 12px 16px !important;
            color: #e4e4e7 !important;
        }
        .stChatInput button[kind="primary"] {
            background-color: #CF0A2C !important;
            border-radius: 12px !important;
            transition: transform 0.2s, box-shadow 0.2s !important;
        }
        .stChatInput button[kind="primary"]:hover {
            transform: scale(1.05) !important;
            box-shadow: 0 4px 16px rgba(207, 10, 44, 0.4) !important;
        }

        /* Chat messages styling */
        .stChatMessage {
            border-radius: 14px !important;
            padding: 16px !important;
            margin-bottom: 8px !important;
        }
        [data-testid="stChatMessageContent"] {
            font-size: 14px !important;
            line-height: 1.7 !important;
        }
        .qa-suggestion {
            background: rgba(255,255,255,0.03);
            border: 1px solid rgba(255,255,255,0.08);
            border-radius: 10px;
            padding: 10px 16px;
            font-size: 13px;
            cursor: pointer;
            transition: all 0.2s;
            color: #a1a1aa;
        }
        .qa-suggestion:hover {
            background: rgba(207,10,44,0.08);
            border-color: rgba(207,10,44,0.3);
            color: #e4e4e7;
        }
    </style>
    """, unsafe_allow_html=True)

    # Header
    st.markdown("""
    <div class="qa-header">
        <h2>AI Q&A Assistant</h2>
        <p>Ask questions about your fairness audit results and get expert guidance</p>
    </div>
    """, unsafe_allow_html=True)

    # Show audit context if available
    if st.session_state.engine is not None:
        engine = st.session_state.engine
        r = engine.results
        rates = engine.group_rates()
        best = rates.loc[rates['rate'].idxmax()]
        worst = rates.loc[rates['rate'].idxmin()]
        di = r['disparate_impact']['ratio']
        dp = r['demographic_parity']['disparity']

        status = "PASS" if di >= 0.8 else "FAIL"
        status_color = "#22c55e" if di >= 0.8 else "#ef4444"

        st.markdown(f"""
        <div class="qa-context">
            <strong>Current audit loaded:</strong> {engine.outcome_col} by {engine.demo_col} |
            {len(engine.df):,} records |
            Disparate Impact: <span style="color:{status_color};font-weight:700">{di:.3f} ({status})</span> |
            Gap: {dp:.3f} |
            Lowest: {worst['group']} ({worst['rate']:.1%}) |
            Highest: {best['group']} ({best['rate']:.1%})
        </div>
        """, unsafe_allow_html=True)

        audit_context = f"""
Current audit results:
- Auditing: {engine.outcome_col} by {engine.demo_col}
- Records: {len(engine.df):,}
- Demographic Parity Gap: {dp:.4f}
- Disparate Impact Ratio: {di:.4f} ({'PASSES' if di >= 0.8 else 'FAILS'} four-fifths rule)
- Equalized Odds Gap: {fmt(r['equalized_odds']['gap'], 4)}
- Highest outcome group: {best['group']} at {best['rate']:.1%}
- Lowest outcome group: {worst['group']} at {worst['rate']:.1%}
- Gap: {best['rate'] - worst['rate']:.1%}
"""
    else:
        st.info("Load data and run an analysis first to give the AI context about your specific audit. You can still ask general questions about fairness auditing.")
        audit_context = ""

    # Provider selector in sidebar-style columns
    col_provider, col_model = st.columns([2, 1])
    with col_provider:
        provider = st.selectbox("AI Provider", [
            "OpenRouter (Free)",
            "Claude (Anthropic)",
            "ChatGPT (OpenAI)",
            "Gemini (Google)",
            "Copilot (Microsoft)",
        ], label_visibility="collapsed")
    with col_model:
        st.caption(f"Using: {provider.split('(')[0].strip()}")

    system_prompt = f"""You are a fairness auditing expert helping a university administrator at CSUN
(California State University, Northridge), a Hispanic-Serving Institution. You are embedded in
MatadorAudit, an AI-powered fairness auditing tool. Answer questions clearly and simply.
Always explain technical terms. When recommending actions, be specific about who to contact
(Financial Aid Director, Office of Equity and Diversity, Institutional Research, etc.).
Format your responses with markdown for readability. Use bullet points for lists and bold for key terms.

{audit_context}"""

    # Initialize pending question state
    if 'qa_pending' not in st.session_state:
        st.session_state.qa_pending = None

    # Suggested questions — clickable buttons
    qa_key = 'qa_or_messages' if 'OpenRouter' in provider else 'qa_messages'
    if qa_key not in st.session_state or not st.session_state.get(qa_key, []):
        st.markdown("**Suggested questions:**")
        suggestions = [
            "What does the disparate impact ratio mean?",
            "Who should I contact about these findings?",
            "What are the next steps for this audit?",
            "Is this legally concerning?",
            "How do I explain these results to my department head?",
            "What is proxy discrimination and why does it matter?",
        ]
        cols = st.columns(2)
        for i, q in enumerate(suggestions):
            with cols[i % 2]:
                if st.button(q, key=f"suggest_{i}", width="stretch"):
                    st.session_state.qa_pending = q
                    st.rerun()

    st.markdown("---")

    if provider == "OpenRouter (Free)":
        _qa_openrouter(system_prompt, audit_context)
    elif provider == "Claude (Anthropic)":
        _qa_claude(system_prompt, audit_context)
    elif provider == "ChatGPT (OpenAI)":
        _qa_external(provider, system_prompt, "https://chat.openai.com", "OpenAI API key", "openai")
    elif provider == "Gemini (Google)":
        _qa_external(provider, system_prompt, "https://gemini.google.com", "Google AI API key", "google")
    elif provider == "Copilot (Microsoft)":
        _qa_external(provider, system_prompt, "https://copilot.microsoft.com", "Microsoft API key", "microsoft")


def _qa_openrouter(system_prompt, audit_context=""):
    """OpenRouter-powered Q&A — free models, no credit card required."""
    builtin_key = None
    try:
        builtin_key = st.secrets.get("OPENROUTER_API_KEY", None)
    except Exception:
        pass

    with st.expander("Settings", expanded=False):
        custom_key = st.text_input("Your own OpenRouter key (optional)", type="password",
                                    help="Leave blank to use the built-in free key")
        model = st.selectbox("Model", _free_models())

    api_key = custom_key or builtin_key

    # Chat history
    if 'qa_or_messages' not in st.session_state:
        st.session_state.qa_or_messages = []

    for msg in st.session_state.qa_or_messages:
        with st.chat_message(msg['role']):
            st.markdown(msg['content'])

    # Handle suggested question or typed question
    prompt = st.chat_input("Ask a question about your fairness audit...")

    # Check for pending suggested question
    if st.session_state.get('qa_pending'):
        prompt = st.session_state.qa_pending
        st.session_state.qa_pending = None

    if prompt:
        st.session_state.qa_or_messages.append({'role': 'user', 'content': prompt})
        with st.chat_message('user'):
            st.markdown(prompt)

        with st.chat_message('assistant'):
            with st.spinner("Thinking..."):
                reply = None
                if api_key:
                    reply = _openrouter_call(api_key, model, system_prompt,
                                             st.session_state.qa_or_messages)
                if reply is None:  # no key, or the key was rejected
                    reply = _offline_answer(prompt, audit_context)
            st.markdown(reply)
        st.session_state.qa_or_messages.append({'role': 'assistant', 'content': reply})


FALLBACK_FREE_MODELS = ["google/gemma-4-26b-a4b-it:free", "google/gemma-4-31b-it:free"]


@st.cache_data(ttl=3600, show_spinner=False)
def _free_models():
    """OpenRouter's free model list changes often, so read it live instead of hardcoding."""
    import urllib.request
    import json
    try:
        with urllib.request.urlopen("https://openrouter.ai/api/v1/models", timeout=10) as resp:
            ids = [m["id"] for m in json.load(resp)["data"] if m["id"].endswith(":free")]
        preferred = [m for m in FALLBACK_FREE_MODELS if m in ids]
        return (preferred + [m for m in ids if m not in preferred])[:6] or FALLBACK_FREE_MODELS
    except Exception:
        return FALLBACK_FREE_MODELS


OFFLINE_ANSWERS = {
    "disparate impact": "**Disparate impact ratio** = the lowest group's positive-outcome rate divided by the highest group's. "
        "Under the EEOC **four-fifths rule**, a ratio below **0.80** is treated as evidence of adverse impact. "
        "1.0 means every group is approved at the same rate.",
    "contact": "- **Institutional Research**: to confirm the data and rerun the audit\n"
        "- **Office of Equity and Diversity**: if any group falls below the 0.80 ratio\n"
        "- **The office that owns the system** (e.g. the Financial Aid Director): to review the decision rules\n"
        "- **General Counsel**: only if the ratio fails the four-fifths rule",
    "next steps": "1. Confirm the data covers the full population and period.\n"
        "2. Check **Proxy Detection** for columns that stand in for the demographic.\n"
        "3. Use the **What-If Simulator** to test threshold changes.\n"
        "4. Export the PDF report and share it with the system owner.",
    "legally": "The legal line most often used is the **four-fifths rule**: a disparate impact ratio below **0.80** "
        "is evidence of adverse impact (Griggs v. Duke Power, 1971; EEOC Uniform Guidelines). "
        "Passing it is not a safe harbor, and failing it is not proof of discrimination; it means the system needs review.",
    "department head": "Lead with one sentence: *\"Group X is approved at N% versus M% for group Y.\"* "
        "Then say whether that passes the four-fifths rule, and what you recommend next. Skip the metric names; the rates tell the story.",
    "proxy": "**Proxy discrimination** happens when a column that looks neutral (zip code, high school, income) is strongly tied to a "
        "protected trait, so the system treats groups differently without ever seeing race or gender. "
        "The **Proxy Detection** page flags those columns.",
}


def _offline_answer(prompt, audit_context):
    """Built-in answers so the assistant still helps when no AI key works."""
    note = ("*Live AI is unavailable right now, so this is a built-in answer. "
            "For free-form questions, add a free [OpenRouter](https://openrouter.ai) key under Settings.*")
    text = next((a for k, a in OFFLINE_ANSWERS.items() if k in prompt.lower()), None)
    if text is None and audit_context:
        # Free-form question: the loaded audit's numbers are still the most useful built-in answer.
        text = ("I can't answer free-form questions without live AI, but here is what your loaded audit shows. "
                "A disparate impact ratio below **0.80** fails the four-fifths rule; a gap above **0.10** is worth reviewing.")
    if text is None:
        return ("Live AI is unavailable right now, and no audit is loaded yet. Run an analysis on **Upload & Analyze**, "
                "or try a suggested question. For free-form answers, add a free [OpenRouter](https://openrouter.ai) key under Settings.")
    if audit_context:
        text += "\n\n**Your audit:**\n" + audit_context.strip().split("\n", 1)[1]
    return text + "\n\n" + note


def _openrouter_call(api_key, model, system_prompt, chat_messages):
    """Call OpenRouter with model fallback. Returns None if the key is rejected."""
    import urllib.request
    import urllib.error
    import json

    fallback_models = [model] + _free_models()
    # Deduplicate while preserving order
    seen = set()
    models_to_try = []
    for m in fallback_models:
        if m not in seen:
            seen.add(m)
            models_to_try.append(m)

    messages = [{'role': 'system', 'content': system_prompt}]
    messages += [{'role': m['role'], 'content': m['content']} for m in chat_messages]

    last_error = ""
    for try_model in models_to_try:
        try:
            payload = json.dumps({
                'model': try_model,
                'messages': messages,
                'max_tokens': 1500,
                'temperature': 0.7,
            }).encode('utf-8')
            req = urllib.request.Request(
                'https://openrouter.ai/api/v1/chat/completions',
                data=payload,
                headers={
                    'Content-Type': 'application/json',
                    'Authorization': f'Bearer {api_key}',
                    'HTTP-Referer': 'https://matadoraudit.netlify.app',
                    'X-Title': 'MatadorAudit',
                },
            )
            resp = urllib.request.urlopen(req, timeout=60)
            raw = resp.read().decode().strip()
            data = json.loads(raw)
            content = data.get('choices', [{}])[0].get('message', {}).get('content', '')
            if content and content.strip():
                return content.strip()
            continue  # Empty response, try next model
        except urllib.error.HTTPError as e:
            last_error = f"HTTP {e.code}"
            if e.code in (401, 403):
                return None
            if e.code in (404, 429):
                continue  # model retired or rate-limited: try the next one
            body = e.read().decode()[:200]
            return f"Error ({e.code}): {body}"
        except Exception as e:
            last_error = str(e)
            continue

    return (f"All free models are currently rate-limited ({last_error}). "
            "Please wait a minute and try again, or enter your own OpenRouter API key above.")


def _qa_claude(system_prompt, audit_context=""):
    """Claude-powered Q&A with direct API integration."""
    api_key = st.text_input("Anthropic API Key", type="password",
                            help="Your key is never stored. It is used only for this session.")

    if not api_key:
        st.info("Enter your Anthropic API key above to start chatting. Your key is used only for this session and is never saved.")
        return

    # Chat history
    if 'qa_messages' not in st.session_state:
        st.session_state.qa_messages = []

    # Display chat history
    for msg in st.session_state.qa_messages:
        with st.chat_message(msg['role']):
            st.markdown(msg['content'])

    # Chat input
    if prompt := st.chat_input("Ask a question about your fairness audit..."):
        st.session_state.qa_messages.append({'role': 'user', 'content': prompt})
        with st.chat_message('user'):
            st.markdown(prompt)

        with st.chat_message('assistant'):
            with st.spinner("Thinking..."):
                import anthropic
                client = anthropic.Anthropic(api_key=api_key)
                messages = [{'role': m['role'], 'content': m['content']}
                            for m in st.session_state.qa_messages]
                try:
                    response = client.messages.create(
                        model="claude-sonnet-5-5",
                        max_tokens=1500,
                        system=system_prompt,
                        messages=messages,
                    )
                    reply = response.content[0].text
                except Exception as e:  # bad key or outage: fall back to the built-in answers
                    reply = (f"*Claude is unavailable ({type(e).__name__}: {str(e)[:200]}).*\n\n"
                             + _offline_answer(messages[-1]['content'], audit_context))
            st.markdown(reply)
        st.session_state.qa_messages.append({'role': 'assistant', 'content': reply})


def _qa_external(provider, system_prompt, web_url, key_label, provider_id):
    """Q&A for external providers — offers both API and copy-paste options."""

    mode = st.radio("How do you want to use this?", [
        f"Chat directly (requires {key_label})",
        f"Copy prompt to {provider} web interface",
    ], horizontal=True)

    if "Copy prompt" in mode:
        st.markdown(f"**Step 1:** Copy the pre-built prompt below")
        st.markdown(f"**Step 2:** Open [{provider}]({web_url}) in a new tab")
        st.markdown(f"**Step 3:** Paste the prompt and ask your question")

        user_question = st.text_area("Your question about the audit:",
                                      placeholder="e.g., What should I do about the disparity in financial aid?")

        full_prompt = f"""{system_prompt}

The administrator is asking: {user_question if user_question else '[paste your question here]'}

Please answer in plain English. Explain any technical terms. Be specific about who to contact and what steps to take."""

        st.code(full_prompt, language=None)
        st.caption(f"Copy the text above and paste it into {provider}.")

    else:
        api_key = st.text_input(key_label, type="password",
                                help="Your key is never stored.")

        if not api_key:
            st.info(f"Enter your {key_label} above, or switch to the copy-paste mode.")
            return

        if 'qa_ext_messages' not in st.session_state:
            st.session_state.qa_ext_messages = []

        for msg in st.session_state.qa_ext_messages:
            with st.chat_message(msg['role']):
                st.markdown(msg['content'])

        if prompt := st.chat_input(f"Ask {provider}..."):
            st.session_state.qa_ext_messages.append({'role': 'user', 'content': prompt})
            with st.chat_message('user'):
                st.markdown(prompt)

            with st.chat_message('assistant'):
                with st.spinner("Thinking..."):
                    try:
                        if provider_id == "openai":
                            from openai import OpenAI
                            client = OpenAI(api_key=api_key)
                            messages = [{'role': 'system', 'content': system_prompt}]
                            messages += [{'role': m['role'], 'content': m['content']}
                                         for m in st.session_state.qa_ext_messages]
                            resp = client.chat.completions.create(
                                model="gpt-4o",
                                messages=messages,
                                max_tokens=1500,
                            )
                            reply = resp.choices[0].message.content

                        elif provider_id == "google":
                            import google.generativeai as genai
                            genai.configure(api_key=api_key)
                            model = genai.GenerativeModel('gemini-3.8-flash')
                            full = system_prompt + "\n\nUser: " + prompt
                            resp = model.generate_content(full)
                            reply = resp.text

                        elif provider_id == "microsoft":
                            reply = ("Microsoft Copilot does not have a public API for direct integration. "
                                     "Please use the copy-paste mode to interact with Copilot through "
                                     "copilot.microsoft.com.")
                    except Exception as e:
                        reply = f"Error connecting to {provider}: {str(e)}\n\nTry using the copy-paste mode instead."

                st.markdown(reply)
            st.session_state.qa_ext_messages.append({'role': 'assistant', 'content': reply})


def export_page():
    st.title("Export Fairness Report")

    if st.session_state.engine is None:
        st.warning("Run an analysis first from the Upload & Analyze tab.")
        return

    engine = st.session_state.engine
    results = engine.results
    rates = engine.group_rates()

    st.markdown("Download a PDF or CSV summary of your fairness audit.")

    # CSV export
    st.subheader("Group Rates (CSV)")
    csv_data = rates.to_csv(index=False)
    st.download_button("Download Group Rates CSV", csv_data, "fairness_group_rates.csv", "text/csv")

    # Full metrics summary
    st.subheader("Metrics Summary")
    summary = {
        'Metric': ['Demographic Parity Gap', 'Equalized Odds Gap', 'Disparate Impact Ratio',
                    'Passes Four-Fifths Rule', 'Highest Rate Group', 'Lowest Rate Group'],
        'Value': [
            f"{results['demographic_parity']['disparity']:.4f}",
            fmt(results['equalized_odds']['gap'], 4),
            f"{results['disparate_impact']['ratio']:.4f}",
            str(results['disparate_impact'].get('passes_four_fifths', 'N/A')),
            results['demographic_parity']['max_group'],
            results['demographic_parity']['min_group'],
        ]
    }
    summary_df = pd.DataFrame(summary)
    st.dataframe(summary_df, width="stretch")
    st.download_button("Download Metrics CSV", summary_df.to_csv(index=False),
                       "fairness_metrics.csv", "text/csv")

    # PDF export
    st.subheader("PDF Report")
    if st.button("Generate PDF Report", type="primary"):
        with st.spinner("Generating PDF..."):
            pdf_bytes = generate_pdf_report(engine)
        st.download_button("Download PDF", pdf_bytes, "MatadorAudit_Report.pdf", "application/pdf")


def generate_pdf_report(engine):
    """Generate a PDF fairness report."""
    from fpdf import FPDF

    results = engine.results
    rates = engine.group_rates()
    best = rates.loc[rates['rate'].idxmax()]
    worst = rates.loc[rates['rate'].idxmin()]

    pdf = FPDF()
    pdf.set_auto_page_break(auto=True, margin=20)

    # Title page
    pdf.add_page()
    pdf.set_font('Helvetica', 'B', 28)
    pdf.ln(60)
    pdf.cell(0, 15, 'MatadorAudit', ln=True, align='C')
    pdf.set_font('Helvetica', '', 16)
    pdf.cell(0, 10, 'Fairness Report Card', ln=True, align='C')
    pdf.ln(20)
    pdf.set_font('Helvetica', '', 12)
    pdf.cell(0, 8, f'Audit: {engine.outcome_col} by {engine.demo_col}', ln=True, align='C')
    pdf.cell(0, 8, f'Records analyzed: {len(engine.df):,}', ln=True, align='C')
    pdf.cell(0, 8, 'Generated by MatadorAudit - CSUN AI Jam 2026', ln=True, align='C')

    # Metrics page
    pdf.add_page()
    pdf.set_font('Helvetica', 'B', 18)
    pdf.cell(0, 12, 'Fairness Metrics', ln=True)
    pdf.ln(5)
    pdf.set_font('Helvetica', '', 12)

    dp = results['demographic_parity']['disparity']
    eo = results['equalized_odds']['gap']
    di = results['disparate_impact']['ratio']

    metrics = [
        ('Demographic Parity Gap', f'{dp:.4f}', risk_level(dp)),
        ('Equalized Odds Gap', fmt(eo, 4), risk_level(eo)),
        ('Disparate Impact Ratio', f'{di:.4f}',
         di_risk(di)),
    ]

    for name, val, risk in metrics:
        pdf.set_font('Helvetica', 'B', 12)
        pdf.cell(90, 8, name)
        pdf.set_font('Helvetica', '', 12)
        pdf.cell(30, 8, val)
        pdf.cell(30, 8, f'[{risk} RISK]', ln=True)

    # Group rates
    pdf.ln(10)
    pdf.set_font('Helvetica', 'B', 18)
    pdf.cell(0, 12, 'Group Outcome Rates', ln=True)
    pdf.ln(5)

    pdf.set_font('Helvetica', 'B', 11)
    pdf.cell(80, 8, 'Group', border=1)
    pdf.cell(40, 8, 'Rate', border=1, ln=True)

    pdf.set_font('Helvetica', '', 11)
    for _, row in rates.iterrows():
        pdf.cell(80, 8, str(row['group']), border=1)
        pdf.cell(40, 8, f"{row['rate']:.1%}", border=1, ln=True)

    # Key finding
    pdf.ln(10)
    pdf.set_font('Helvetica', 'B', 18)
    pdf.cell(0, 12, 'Key Finding', ln=True)
    pdf.ln(5)
    pdf.set_font('Helvetica', '', 12)
    gap = best['rate'] - worst['rate']
    finding = (f"{worst['group']} students have the lowest positive outcome rate at "
               f"{worst['rate']:.1%}, compared to {best['rate']:.1%} for {best['group']} "
               f"students - a gap of {gap:.1%}.")
    pdf.multi_cell(0, 7, finding)

    if di < 0.8:
        pdf.ln(5)
        pdf.set_font('Helvetica', 'B', 12)
        pdf.multi_cell(0, 7, "WARNING: Disparate impact ratio is below the 0.80 threshold "
                       "established by the EEOC four-fifths rule. Immediate review recommended.")

    return bytes(pdf.output())


def about_page():
    st.title("About MatadorAudit")

    st.markdown("""
    ### AI-Powered Fairness Auditing for University Systems

    **MatadorAudit** empowers non-technical university administrators to audit AI-driven
    systems for demographic fairness — no coding or statistics expertise required.

    ---

    **Built for CSUN AI Jam 2026**

    | | |
    |---|---|
    | **Team** | Ido Cohen & Zach Bar |
    | **University** | California State University, Northridge |
    | **Track** | AI & Ethics |

    ---

    ### How It Works

    1. **Upload** a dataset or connect to a system's output
    2. **Analyze** — MatadorAudit auto-detects demographics and computes fairness metrics
    3. **Read** the plain-English Fairness Report Card
    4. **Explore** the What-If Simulator to find fairer thresholds
    5. **Export** a PDF report for stakeholders

    ### Technology

    | Component | Purpose |
    |-----------|---------|
    | **Microsoft Fairlearn** | Fairness metric computation |
    | **IBM AIF360** | Bias mitigation algorithms |
    | **Anthropic Claude API** | Plain-English report generation |
    | **Streamlit + Plotly** | Interactive dashboard |
    | **Microsoft Copilot / Google Gemini** | Follow-up Q&A for administrators |

    ### Data Sources

    | Source | Description |
    |--------|-------------|
    | [CSUN Institutional Research](https://www.csun.edu/counts/demographic.php) | Official student demographic breakdowns |
    | [CSUN Fact Sheet](https://www.csun.edu/about/facts) | Enrollment, HSI designation, Pell and first-gen rates |
    | [CSU System Data Center](https://www.calstate.edu/data-center) | CSU-wide graduation and retention data |
    | [US Dept of Education College Scorecard](https://collegescorecard.ed.gov/) | Federal completion, earnings, financial aid data |
    | [IPEDS (NCES)](https://nces.ed.gov/ipeds/) | National enrollment and graduation data |

    ### Methodology References

    Our fairness metrics are based on established academic research and legal standards:

    | Metric | Source |
    |--------|--------|
    | **Demographic Parity** | Dwork et al., "Fairness through Awareness," ITCS 2012 |
    | **Disparate Impact (Four-Fifths Rule)** | EEOC Uniform Guidelines, 29 C.F.R. Part 1607 (1978); *Griggs v. Duke Power Co.*, 401 U.S. 424 (1971) |
    | **Equalized Odds** | Hardt, Price & Srebro, "Equality of Opportunity in Supervised Learning," NeurIPS 2016 |
    | **Proxy Discrimination** | Datta, Tschantz & Datta, "Automated Experiments on Ad Privacy Settings," PoPETs 2015 |
    | **Impossibility Theorem** | Chouldechova, "Fair Prediction with Disparate Impact," *Big Data* 5(2), 2017 |

    ### Data Disclosure

    All data used in this tool is **synthetic**. No real CSUN student data was
    accessed, uploaded, or shared with any AI platform. Our synthetic dataset is
    modeled on publicly available institutional data from the sources listed above.

    Claude AI is used solely for generating natural-language fairness reports.
    No student records or personally identifiable information are sent to any
    external API. Only aggregate statistical summaries are transmitted.

    ### Why CSUN

    CSUN is a **Hispanic-Serving Institution** with one of the most diverse student
    bodies in the CSU system. With 56.2% Hispanic/Latino students, 58% Pell-eligible,
    and 47% first-generation, we have a responsibility to ensure AI tools serve
    all students equitably.

    ---

    *MatadorAudit: Because every Matador deserves a fair shot.*
    """)


if __name__ == '__main__':
    main()
