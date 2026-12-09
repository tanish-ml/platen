# OpenStudio LLM Benchmark Report

- **Provider:** `OfflineOracleProvider (Simulated 1-Shot + Self-Repair)`
- **Tasks Executed:** 12
- **1-Shot Pass Rate:** 6/12 (50.0%)
- **Self-Repaired Pass Rate:** 12/12 (100.0%)
- **Total Wall Time:** 373.1 ms
- **Estimated Tokens:** 2771

| ID | Category | Task | 1-Shot | Repaired | Turns | Exceptions Caught | Time (ms) | Tokens |
| :--- | :--- | :--- | :---: | :---: | :---: | :--- | ---: | ---: |
| C1 | Canvas | Gradient Hero Card & WCAG Contrast | FAIL | PASS | 2 | `OS-E003:ContrastError` | 137.0 | 358 |
| C2 | Canvas | Rotated Accent Badge & Bounds Repair | FAIL | PASS | 2 | `OS-E001:SpatialBoundsError` | 8.3 | 354 |
| C3 | Canvas | Distributed 3-Card Row Without Overlap | FAIL | PASS | 2 | `OS-E002:LayerOverlapError` | 11.7 | 406 |
| D1 | Document | A4 Report with Native Bar Chart & Callout | PASS | PASS | 1 | `None` | 21.3 | 121 |
| D2 | Document | Markdown-to-Document Compiler with GFM Table | PASS | PASS | 1 | `None` | 16.9 | 120 |
| D3 | Document | 16:9 Slide Deck Overflow Recovery | FAIL | PASS | 2 | `OS-E101:LayoutOverflowError` | 36.0 | 325 |
| T1 | Timeline | Keyframed Opacity & Easing Intro | PASS | PASS | 1 | `None` | 19.2 | 132 |
| T2 | Timeline | Track Overlap Detection & Self-Repair | FAIL | PASS | 2 | `OS-E301:TimelineOverlapError` | 17.3 | 247 |
| T3 | Timeline | Multi-Track Slide Transition Sequence | PASS | PASS | 1 | `None` | 52.7 | 120 |
| X1 | Cross-App | Zero-Copy Canvas Embedded in 16:9 Document Grid | PASS | PASS | 1 | `None` | 24.3 | 140 |
| X2 | Cross-App | 3-Way Pipeline: Canvas -> Timeline -> Document | PASS | PASS | 1 | `None` | 15.4 | 176 |
| X3 | Cross-App | Cross-App Embed Width Overflow Self-Repair | FAIL | PASS | 2 | `OS-E101:LayoutOverflowError` | 12.8 | 272 |
