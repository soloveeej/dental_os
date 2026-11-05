# dental-ct: схеми фази 2

- `../../src/dentalct/schemas/` — `ct_result.v3`, `planner_export.v2`, `run_manifest.v1` (JSON Schema draft 2020-12).
- `make_schemas.py` будує схеми зі словника причин (`reasons.py`) і карти покриття фази 1 (`coverage_rows.py`);
  `examples.py` будує позитивні й негативні приклади й перевіряє їх (потрібні jsonschema ≥ 4.18 і referencing).
  Обидва пишуть поруч із собою, тож запускайте їх у копії теки (з `packages/dental-ct`):

  ```bash
  rm -rf /tmp/p2 && cp -r tools/schemas /tmp/p2
  uv run python -I /tmp/p2/make_schemas.py /tmp/p2 /tmp/p2     # -> /tmp/p2/schemas/*.json
  uv run python -I /tmp/p2/examples.py /tmp/p2                  # -> /tmp/p2/examples/, /tmp/p2/out/examples_report.json
  cp /tmp/p2/schemas/*.json src/dentalct/schemas/               # лише після зміни reasons.py чи coverage_rows.py
  ```

Позитивні приклади мають проходити, негативні — падати в очікуваному місці (JSON-шлях). Значення синтетичні й
лише показують структуру. `tests/test_schemas.py` робить те саме в тимчасовій теці: схеми в пакеті мають збігатися
з тим, що будує генератор, а приклади — поводитися як очікується.
