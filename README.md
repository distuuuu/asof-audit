# asof-audit

A small, offline Python command-line checker for **point-in-time integrity** in quantitative backtests. It audits timestamp evidence, not model profitability. No market credentials or network calls. All examples are synthetic.

## Quick start

Python 3.10+; standard library only. From the repository root:

```sh
python3 -m asof_audit events examples/events_good.csv
python3 -m asof_audit events examples/events_bad.csv --json
python3 -m asof_audit folds examples/folds_good.csv --embargo-seconds 3600
python3 -m unittest discover -s tests -v
```

The bad example deliberately uses closing data at 10:15; the checker returns exit 1, with FUTURE_DATA. Exit 0 = supplied rows pass; exit 1 = violations / no evidence; exit 2 = unreadable or structurally invalid input. Use --json in automation.

### Event evidence (one row per feature observation used in a decision)

| Field | Meaning |
|---|---|
| id | Unique nonempty evidence row identifier |
| event_at | Actual historical observation time (not a scheduled future event) |
| published_at | Earliest publication of this exact observation/revision |
| received_at | First verified receipt of this exact observation/revision |
| decision_at | Actual decision timestamp |

Require event ≤ publication ≤ receipt ≤ decision. All timestamps must include explicit offsets (ISO 8601 date + T + time + Z/offset). Equality at receipt and decision is allowed at supplied precision; if order within the timestamp is unknown, the upstream producer must preserve sequence or reject it. Do not fabricate or infer timestamp metadata from today's downloads or file modification time.

### Fold evidence (one row per chronological validation fold)

| Field | Meaning |
|---|---|
| id | Unique fold identifier |
| train_last_label_at | Latest verified availability of any training label, not merely its observation date |
| fit_at | Timestamp when model fitting completed |
| eval_first_decision_at | First evaluation decision |
| eval_last_decision_at | Last evaluation decision |

Require label availability ≤ fit < first evaluation decision, label availability < first evaluation, and first ≤ last; optional minimum gap in seconds between last training label availability and first evaluation.

## What this does not prove

This tool cannot discover undocumented feature lineage, revised/vendor data, omitted rows, survivorship bias, globally fit preprocessors, adaptive holdout reuse, trading feasibility, economic value, or whether timestamps themselves are authentic. Fold checks rely on correct aggregate boundaries and do not certify full purged cross-validation. Forecasts with future target dates, unlike historical observations, need different provenance; do not represent target timestamps as historical facts. A passing report means only these declared ordering constraints held on the supplied evidence.

## Contributing

Please use synthetic reproducible fixtures in issues and pull requests. Never submit credentials, private holdings, customer data, licensed data, or proprietary strategy code. Tests: `python3 -m unittest discover -s tests -v`.

Sources for background: [QuantConnect data time](https://www.quantconnect.com/docs/v2/writing-algorithms/importing-data/streaming-data/custom-securities/key-concepts); [scikit-learn TimeSeriesSplit](https://scikit-learn.org/stable/modules/generated/sklearn.model_selection.TimeSeriesSplit). The implementation is original and does not depend on these projects.

## 中文介绍

它专门检查回测数据和训练验证的时间边界：上午 10:15 决策却使用 15:00 收盘后才收到的日线，必须被识别。运行坏样例可看到 FUTURE_DATA。所有例子均为人工构造，不使用真实市场数据，不提供投资建议。结果通过不等于策略可靠或盈利。

## License

[MIT](LICENSE).
