# Evaluation on `test` (16 scans)

| Metric | Value | MVP threshold | Pass |
| --- | --- | --- | --- |
| mIoU | 0.898 | >= 0.9 | no |
| Tooth identification (IoU >= 0.5, same FDI) | 0.945 | >= 0.95 | no |
| Tooth/gingiva boundary ASSD, mm | 0.114 | <= 0.2 | yes |

Boundary HD95: 1.066 mm. Mean time per scan: 1.2 s. Scans flagged for review: 100%.

3DTeethSeg'22 metrics: TSA 0.9888, exp(-TLA) 0.9301, TIR 0.9724, score 0.9638.
