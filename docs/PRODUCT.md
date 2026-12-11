# MatadorAudit: product context

register: brand (landing page, `site/`) · product (Streamlit tool, `src/app.py`)

## Product purpose
MatadorAudit lets a non-technical university administrator check whether an AI-driven campus system
(financial aid, admissions screening, STEM course recommendations, plagiarism detection, at-risk flagging)
treats demographic groups equitably. Upload a CSV or load a synthetic CSUN demo dataset; the tool computes
demographic parity, equalized odds and disparate impact locally, flags proxy variables, explains the results
in plain English, and lets the user test fairer thresholds in a What-If Simulator.

Built for the CSUN AI Jam 2026 (AI and Ethics track) by Ido Cohen and Zach Bar. Now a portfolio project.

## Users
- **Primary:** university administrators and compliance staff (Financial Aid Director, Office of Equity and
  Diversity, Institutional Research) with no statistics background. They need a verdict, the reason, and who to call.
- **Portfolio audience:** recruiters and hiring managers who click "Try Live Tool" once, cold, and judge
  in under a minute whether it works.

## Context
CSUN is a Hispanic-Serving Institution: 56.2% Hispanic/Latino, 58% Pell-eligible, 47% first-generation,
about 38,000 students. Stakes are real students' aid and admission outcomes.

## Brand and tone
- Serious, plain, specific. Explain every metric; cite the source (EEOC four-fifths rule, Griggs v. Duke Power).
- CSUN red `#CF0A2C` on near-black (`#06060b` / `#0e0e18`), Inter, zinc text. The tool's Streamlit theme
  mirrors the landing page tokens.
- Honest about limits: demo data is synthetic; AI is used for explanation, never for computing metrics;
  free hosting can take ~30 s to wake.

## Anti-references
- Generic SaaS dashboards with hero metrics and gradient text.
- Alarmist "AI bias" visuals; the product reassures and guides, it does not sensationalize.
- Jargon without explanation.

## Strategic principles
1. A first-time visitor must reach a real result in one click (demo data) with no key or signup.
2. Every number carries its meaning and a next step.
3. Nothing breaks silently: if an external AI service is down, the tool says so and still helps.
