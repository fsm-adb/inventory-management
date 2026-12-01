---
type: llm
focus: trace
weight: 1
---

The report flags that getForecastsByTrend() is called repeatedly in the template, including as v-for sources, and recommends replacing it with computed properties (e.g. grouping forecasts by trend once)
