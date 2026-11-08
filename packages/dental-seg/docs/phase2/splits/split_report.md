# Candidate training split (K-24)

Training pool 1165 scans; 27 dropped as copies (23 content groups, 12 of them with an official test scan). Validation by patient: 38 of 763 patients (fraction 0.05, seed 42).

| subset | scans | sha256 of the sorted list |
|---|---|---|
| train | 1078 | `1d718e359b7be9e5…` |
| val | 60 | `6c1b2835ed5921c4…` |
| test | 600 | `1043276acd639ff6…` |

## Dropped

| scan | reason |
|---|---|
| 013Z9SM2_lower | same content as official test scan patient1_lower |
| 3Y8A14TI_upper | same content as official test scan WBR4UERA_upper |
| 4J24X0ES_lower | same content as official test scan BT6UVVI2_lower |
| BT6UVVI2_upper | same content as official test scan 4J24X0ES_upper |
| C2SF98X5_upper | same content as training scan 4A02S6L3_upper (kept) |
| E11NEPB6_upper | same content as official test scan X67M31XQ_upper |
| IFVHVDFO_lower | same content as training scan 3OHU0Q5V_lower (kept) |
| IFVHVDFO_upper | same content as training scan 3OHU0Q5V_upper (kept) |
| PY6M5YZ2_lower | same content as training scan 4OWAG3SG_lower (kept) |
| PY6M5YZ2_upper | same content as official test scan 4OWAG3SG_upper |
| T21AWMTR_upper | same content as training scan 9M60SBBP_upper (kept) |
| TZRY3HIX_lower | same content as training scan 230CAJXL_lower (kept) |
| TZRY3HIX_upper | same content as training scan 230CAJXL_upper (kept) |
| U8V34P1M_lower | same content as training scan OS06596E_lower (kept) |
| U8V34P1M_upper | same content as official test scan OS06596E_upper |
| V68KILV2_upper | same content as official test scan X2J0T3NG_upper |
| VQENDTP2_lower | same content as official test scan Z5SBGG6H_lower |
| WBR4UERA_lower | same content as official test scan 3Y8A14TI_lower |
| X2J0T3NG_lower | same content as official test scan V68KILV2_lower |
| X67M31XQ_lower | same content as training scan E11NEPB6_lower (kept) |
| XGTCZ6LH_lower | same content as training scan 3OHU0Q5V_lower (kept) |
| XGTCZ6LH_upper | same content as training scan 3OHU0Q5V_upper (kept) |
| Z27UU3OM_lower | same content as training scan E11NEPB6_lower (kept) |
| Z27UU3OM_upper | same content as official test scan X67M31XQ_upper |
| Z5SBGG6H_upper | same content as training scan VQENDTP2_upper (kept) |
| patient2_lower | same content as training scan WKDWFB4W_lower (kept) |
| patient2_upper | same content as official test scan WKDWFB4W_upper |

Scans without a fingerprint (not checked here; the pod run rebuilds the split with every fingerprint): 9 — 0142CYK4_lower, 4A02S6L3_lower, 6X2UD6H6_lower, 8XVU7PN9_lower, ANLLPLV7_lower, EKITH3BB_lower, FJPU30RL_lower, SAIQAN8Y_lower, SL5I9AXM_lower

Leakage problems: none
