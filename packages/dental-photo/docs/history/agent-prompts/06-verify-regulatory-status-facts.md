# Verify regulatory status facts

- Тип агента: `general-purpose`
- Хід чату: 1-1

## Промпт (дослівно)

````text
Task: verify current (as of October 2026) regulatory facts relevant to an AI dental photo-analysis module — clinician decision-support software inside an orthodontic clear-aligner planning SaaS, markets Ukraine and the EU. For each question give a concise answer and the official source URL you actually opened; write NOT VERIFIED where you could not confirm. Never answer from memory.

1. EU MDR 2017/745, Annex VIII, Rule 11: exact classification logic for software (IIa / IIb / III conditions). MDCG 2019-11 guidance on qualification and classification of medical device software (and any revision, e.g. rev.1 in 2025): what it says about decision-support software; is orthodontic treatment-planning decision support typically class IIa?
2. EU AI Act (Regulation (EU) 2024/1689): applicability to AI systems that are (safety components of) medical devices needing notified-body conformity assessment (Art. 6(1), Annex I); the original application date of those high-risk obligations; and the status of the "Digital Omnibus" proposal (November 2025) that would delay high-risk obligations — adopted or not as of 2026, and the resulting dates.
3. Ukraine: Technical Regulation on medical devices (Cabinet of Ministers Resolution No. 753 of 2 October 2013) — still in force in 2026? Has a new technical regulation harmonised with EU MDR been adopted (2023–2026)? Give resolution number, date and transition period if so.
4. Ukraine personal data: Law "On Personal Data Protection" No. 2297-VI (2010) — current status; GDPR-aligned draft law No. 8153 — adopted? date? effective date?
5. GDPR: definition of biometric data (Art. 4(14)) and Art. 9; does processing facial photographs for clinical measurement (not for unique identification) fall under "biometric data" special category? Cite Recital 51 and any EDPB guidance.
6. Is there an EU adequacy decision for Ukraine (as of 2026)? If not, what mechanism applies to transfers EU→Ukraine (SCCs)?
7. Current editions of: IEC 62304 (was a 2nd edition published, and when?), ISO 14971:2019, ISO 13485:2016 (+A11:2021?), IEC 62366-1:2015+A1:2020, IEC 82304-1:2016, ISO/IEC 42001:2023; MDCG 2020-1 (clinical evaluation of MDSW).

Output: a markdown table (question | answer | status | URL), then ≤8 bullets of practical implications for the product design. Keep under ~1200 words.
````
