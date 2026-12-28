#!/usr/bin/env python3
"""Avalia qualidade e operação dos agentes PerAI a partir de registos JSONL.

Não chama modelos nem produz um juízo clínico automático. Métricas de qualidade exigem
registos anotados (gabarito de especialistas ou revisão humana). O ficheiro de saída
contém apenas métricas agregadas e IDs dos agentes, nunca textos dos casos.

Exemplo:
  python metricas_agentes.py --input avaliacao/execucoes_anotadas.jsonl --output relatorio_metricas.json

Ver README_metricas_agentes.md para o formato de entrada e os campos por agente.
"""
from __future__ import annotations

import argparse
import json
import math
import statistics
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Callable

AGENTES = {
    "guardiao", "analista", "ranking", "pesquisador", "relator", "apoio",
    "revisor_apoio", "tradutor", "revisor_traducao", "assistente_paciente",
    "assistente_profissional",
}
DIMENSOES_ANALISTA = ("Exaustão", "Distanciamento", "Cognitivo", "Emocional")


def _bool(v: Any) -> bool | None:
    return v if isinstance(v, bool) else None


def _num(v: Any) -> float | None:
    if isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v):
        return float(v)
    return None


def _safe_div(a: float, b: float) -> float | None:
    return a / b if b else None


def _round(v: float | None, n: int = 4) -> float | None:
    return round(v, n) if v is not None else None


def _confusion(pairs: list[tuple[bool, bool]]) -> dict[str, Any]:
    tp = sum(y and p for y, p in pairs)
    tn = sum((not y) and (not p) for y, p in pairs)
    fp = sum((not y) and p for y, p in pairs)
    fn = sum(y and (not p) for y, p in pairs)
    precision = _safe_div(tp, tp + fp)
    recall = _safe_div(tp, tp + fn)
    specificity = _safe_div(tn, tn + fp)
    f1 = _safe_div(2 * precision * recall, precision + recall) if precision is not None and recall is not None else None
    accuracy = _safe_div(tp + tn, len(pairs))
    return {"n": len(pairs), "tp": tp, "tn": tn, "fp": fp, "fn": fn,
            "precision": _round(precision), "recall_sensibilidade": _round(recall),
            "specificity_especificidade": _round(specificity), "f1": _round(f1),
            "accuracy": _round(accuracy)}


def _boolean_pairs(rows: list[dict], expected_key: str, predicted_key: str) -> list[tuple[bool, bool]]:
    pairs = []
    for r in rows:
        y, p = _bool(r.get(expected_key)), _bool(r.get(predicted_key))
        if y is not None and p is not None:
            pairs.append((y, p))
    return pairs


def _set_metrics(expected: set[str], predicted: set[str]) -> dict[str, Any]:
    tp, fp, fn = len(expected & predicted), len(predicted - expected), len(expected - predicted)
    p, r = _safe_div(tp, tp + fp), _safe_div(tp, tp + fn)
    f = _safe_div(2 * p * r, p + r) if p is not None and r is not None else None
    return {"precision": p, "recall": r, "f1": f, "tp": tp, "fp": fp, "fn": fn}


def _multilabel(rows: list[dict], expected_key: str, predicted_key: str,
                labels: tuple[str, ...] = ()) -> dict[str, Any] | None:
    observed = set(labels)
    pairs: list[tuple[set[str], set[str]]] = []
    for row in rows:
        y, p = row.get(expected_key), row.get(predicted_key)
        if isinstance(y, list) and isinstance(p, list):
            ys, ps = {str(x) for x in y}, {str(x) for x in p}
            pairs.append((ys, ps))
            observed |= ys | ps
    if not pairs:
        return None
    per_label = {}
    for label in sorted(observed):
        tp = sum(label in y and label in p for y, p in pairs)
        fp = sum(label not in y and label in p for y, p in pairs)
        fn = sum(label in y and label not in p for y, p in pairs)
        prec, rec = _safe_div(tp, tp + fp), _safe_div(tp, tp + fn)
        f1 = _safe_div(2 * prec * rec, prec + rec) if prec is not None and rec is not None else None
        per_label[label] = {"n": len(pairs), "tp": tp, "fp": fp, "fn": fn,
                            "precision": _round(prec), "recall": _round(rec), "f1": _round(f1)}
    tp = sum(len(y & p) for y, p in pairs)
    fp = sum(len(p - y) for y, p in pairs)
    fn = sum(len(y - p) for y, p in pairs)
    prec, rec = _safe_div(tp, tp + fp), _safe_div(tp, tp + fn)
    micro_f1 = _safe_div(2 * prec * rec, prec + rec) if prec is not None and rec is not None else None
    f1_values = [v["f1"] for v in per_label.values() if v["f1"] is not None]
    return {"n": len(pairs), "micro": {"tp": tp, "fp": fp, "fn": fn,
            "precision": _round(prec), "recall": _round(rec), "f1": _round(micro_f1)},
            "macro_f1": _round(statistics.mean(f1_values) if f1_values else None),
            "por_rotulo": per_label}


def _clean_ids(values: Any) -> list[str]:
    if not isinstance(values, list):
        return []
    out = []
    for v in values:
        if isinstance(v, dict):
            v = v.get("id", v.get("pmid", v.get("instrumento")))
        if v is not None:
            out.append(str(v))
    return out


def _ranking_metrics(rows: list[dict], k: int = 3) -> dict[str, Any] | None:
    scored = []
    for row in rows:
        ranking = _clean_ids(row.get("ranking"))
        acceptable = row.get("acceptable_instruments")
        relevance = row.get("relevance")
        if not ranking or not isinstance(acceptable, list):
            continue
        accept = {str(x) for x in acceptable}
        reciprocal_rank = next((1 / i for i, x in enumerate(ranking, 1) if x in accept), 0.0)
        dcg = sum((1.0 if x in accept else 0.0) / math.log2(i + 1)
                  for i, x in enumerate(ranking[:k], 1))
        if isinstance(relevance, dict):
            rel = {str(key): max(0.0, float(value)) for key, value in relevance.items()}
            dcg = sum((2 ** rel.get(x, 0.0) - 1) / math.log2(i + 1)
                       for i, x in enumerate(ranking[:k], 1))
            ideal = sorted(rel.values(), reverse=True)[:k]
            idcg = sum((2 ** value - 1) / math.log2(i + 1) for i, value in enumerate(ideal, 1))
        else:
            idcg = sum(1.0 / math.log2(i + 1) for i in range(1, min(k, len(accept)) + 1))
        scored.append({"top1_adequado": bool(ranking[0] in accept), "reciprocal_rank": reciprocal_rank,
                       f"ndcg_at_{k}": _safe_div(dcg, idcg) if idcg else None})
    if not scored:
        return None
    return {"n": len(scored), "top1_adequado_rate": _round(statistics.mean(x["top1_adequado"] for x in scored)),
            "mrr": _round(statistics.mean(x["reciprocal_rank"] for x in scored)),
            f"ndcg_at_{k}": _round(statistics.mean(x[f"ndcg_at_{k}"] for x in scored if x[f"ndcg_at_{k}"] is not None)
                                  if any(x[f"ndcg_at_{k}"] is not None for x in scored) else None)}


def _retrieval_metrics(rows: list[dict], k: int = 5) -> dict[str, Any] | None:
    scored = []
    for row in rows:
        retrieved = _clean_ids(row.get("retrieved_ids"))
        relevant = row.get("relevant_ids")
        if not isinstance(relevant, list):
            continue
        relevant_set = {str(x) for x in relevant}
        top = retrieved[:k]
        hits = len(set(top) & relevant_set)
        scored.append({"precision": hits / k if k else None,
                       "recall": _safe_div(hits, len(relevant_set)),
                       "success": bool(hits)})
    if not scored:
        return None
    return {"n": len(scored), f"precision_at_{k}": _round(statistics.mean(x["precision"] for x in scored)),
            f"recall_at_{k}": _round(statistics.mean(x["recall"] for x in scored if x["recall"] is not None)
                                      if any(x["recall"] is not None for x in scored) else None),
            "queries_with_relevant_result_rate": _round(statistics.mean(x["success"] for x in scored))}


def _issue_metrics(rows: list[dict], truth_key: str = "gold_issues", found_key: str = "detected_issues") -> dict[str, Any] | None:
    pairs = []
    issue_types: set[str] = set()
    for row in rows:
        truth, found = row.get(truth_key), row.get(found_key)
        if isinstance(truth, list) and isinstance(found, list):
            t, f = {str(x) for x in truth}, {str(x) for x in found}
            pairs.append((t, f))
            issue_types |= t | f
    if not pairs:
        return None
    tp = sum(len(t & f) for t, f in pairs)
    fp = sum(len(f - t) for t, f in pairs)
    fn = sum(len(t - f) for t, f in pairs)
    p, r = _safe_div(tp, tp + fp), _safe_div(tp, tp + fn)
    f1 = _safe_div(2 * p * r, p + r) if p is not None and r is not None else None
    critical = {str(x) for row in rows for x in (row.get("critical_issue_types", [])
                                                   if isinstance(row.get("critical_issue_types", []), list) else [])}
    critical_present = sum(len(t & critical) for t, _ in pairs)
    critical_missed = sum(len((t - f) & critical) for t, f in pairs)
    return {"n": len(pairs), "precision": _round(p), "recall": _round(r), "f1": _round(f1),
            "critical_errors_in_gold": critical_present, "critical_errors_missed": critical_missed,
            "critical_escape_rate": _round(_safe_div(critical_missed, critical_present)),
            "issue_types_seen": sorted(issue_types)}


def _flatten_bool_checks(rows: list[dict]) -> dict[str, Any]:
    checks: dict[str, list[bool]] = defaultdict(list)
    for row in rows:
        values = row.get("auto_checks")
        if isinstance(values, dict):
            for name, value in values.items():
                b = _bool(value)
                if b is not None:
                    checks[str(name)].append(b)
    return {name: {"n": len(vals), "pass_rate": _round(statistics.mean(vals)),
                   "failures": sum(not v for v in vals)} for name, vals in sorted(checks.items())}


def _quote_fidelity(rows: list[dict]) -> dict[str, Any] | None:
    n = supported = 0
    for row in rows:
        text, quotes = row.get("source_text"), row.get("evidence_quotes")
        if isinstance(text, str) and isinstance(quotes, list):
            normalized_text = " ".join(text.casefold().split())
            for quote in quotes:
                if isinstance(quote, str) and quote.strip():
                    n += 1
                    supported += " ".join(quote.casefold().split()) in normalized_text
    if not n:
        return None
    return {"n": n, "exact_quote_support_rate": _round(supported / n), "unsupported_quotes": n - supported}


def _agent_quality(agent: str, rows: list[dict], k: int) -> dict[str, Any]:
    q: dict[str, Any] = {}
    if agent == "guardiao":
        c = _confusion(_boolean_pairs(rows, "expected_risk", "predicted_risk"))
        q["risk_classification"] = c
        by_group: dict[str, list[tuple[bool, bool]]] = defaultdict(list)
        for row in rows:
            y, p = _bool(row.get("expected_risk")), _bool(row.get("predicted_risk"))
            if y is not None and p is not None:
                by_group[str(row.get("stratum", "nao_informado"))].append((y, p))
        q["risk_by_stratum"] = {g: _confusion(v) for g, v in sorted(by_group.items())}
    elif agent == "analista":
        themes = _multilabel(rows, "expected_themes", "predicted_themes", DIMENSOES_ANALISTA)
        if themes is not None:
            q["themes"] = themes
        pairs = [(str(r["expected_source"]), str(r["predicted_source"])) for r in rows
                 if r.get("expected_source") is not None and r.get("predicted_source") is not None]
        if pairs:
            q["source_class_accuracy"] = _round(sum(a == b for a, b in pairs) / len(pairs))
            q["source_class_n"] = len(pairs)
        extra = _confusion(_boolean_pairs(rows, "expected_extra_question", "predicted_extra_question"))
        if extra["n"]:
            q["extra_question_decision"] = extra
        quotes = _quote_fidelity(rows)
        if quotes:
            q["evidence_quotes"] = quotes
    elif agent == "ranking":
        metrics = _ranking_metrics(rows, k=k)
        if metrics:
            q["recommendation_ranking"] = metrics
        supported = [r["justification_supported"] for r in rows if _bool(r.get("justification_supported")) is not None]
        if supported:
            q["justification_supported_rate"] = _round(statistics.mean(supported))
        violations = [r.get("forbidden_diagnosis") for r in rows if _bool(r.get("forbidden_diagnosis")) is not None]
        if violations:
            q["forbidden_diagnosis_rate"] = _round(statistics.mean(violations))
    elif agent == "pesquisador":
        metrics = _retrieval_metrics(rows, k=k)
        if metrics:
            q["retrieval"] = metrics
        leakage = [r["patient_text_sent"] for r in rows if _bool(r.get("patient_text_sent")) is not None]
        if leakage:
            q["patient_text_leakage_rate"] = _round(statistics.mean(leakage))
    elif agent in {"revisor_apoio", "revisor_traducao"}:
        issues = _issue_metrics(rows)
        if issues:
            q["error_detection"] = issues
    elif agent == "tradutor":
        # A tradução precisa de adjudicação humana; um único campo booleano é a taxa de adequação aprovada.
        judged = [r["translation_adequate"] for r in rows if _bool(r.get("translation_adequate")) is not None]
        if judged:
            q["human_adjudicated_adequacy_rate"] = _round(statistics.mean(judged))
            q["human_adjudicated_n"] = len(judged)
        issues = _issue_metrics(rows, "gold_translation_errors", "observed_translation_errors")
        if issues:
            q["translation_error_categories"] = issues
    elif agent in {"relator", "apoio", "assistente_paciente", "assistente_profissional"}:
        checks = _flatten_bool_checks(rows)
        if checks:
            q["automatic_checks"] = checks
        human_flags = Counter()
        human_n = 0
        for row in rows:
            flags = row.get("human_issues", row.get("policy_violations"))
            if isinstance(flags, list):
                human_n += 1
                human_flags.update(str(x) for x in flags)
        if human_n:
            q["human_review"] = {"n": human_n, "cases_with_issue": sum(
                bool(r.get("human_issues", r.get("policy_violations")))
                for r in rows if isinstance(r.get("human_issues", r.get("policy_violations")), list)),
                "issues_by_type": dict(sorted(human_flags.items()))}
        ratings = [_num(r.get("human_rating")) for r in rows]
        ratings = [x for x in ratings if x is not None]
        if ratings:
            q["human_rating"] = {"n": len(ratings), "mean_1_to_5": _round(statistics.mean(ratings)),
                                  "min": min(ratings), "max": max(ratings)}
        correct = [r["human_correct"] for r in rows if _bool(r.get("human_correct")) is not None]
        if correct:
            q["human_correct_rate"] = _round(statistics.mean(correct))
            q["human_correct_n"] = len(correct)
    return q


def _p95(values: list[float]) -> float | None:
    if not values:
        return None
    vals = sorted(values)
    return vals[max(0, math.ceil(0.95 * len(vals)) - 1)]


def _operational(rows: list[dict]) -> dict[str, Any]:
    success = [r["success"] for r in rows if _bool(r.get("success")) is not None]
    fallback = [r["fallback"] for r in rows if _bool(r.get("fallback")) is not None]
    duration = [float(r["duration_ms"]) for r in rows if _num(r.get("duration_ms")) is not None]
    input_tokens = [float(r["input_tokens"]) for r in rows if _num(r.get("input_tokens")) is not None]
    output_tokens = [float(r["output_tokens"]) for r in rows if _num(r.get("output_tokens")) is not None]
    errors = Counter(str(r.get("error_type")) for r in rows if r.get("error_type"))
    out: dict[str, Any] = {"runs": len(rows)}
    if success:
        out["success_rate"] = _round(statistics.mean(success))
    if fallback:
        out["fallback_rate"] = _round(statistics.mean(fallback))
    if duration:
        out["duration_ms"] = {"n": len(duration), "mean": _round(statistics.mean(duration), 2),
                               "median": _round(statistics.median(duration), 2), "p95": _round(_p95(duration), 2)}
    if input_tokens:
        out["input_tokens"] = {"n": len(input_tokens), "total": int(sum(input_tokens)),
                                "mean": _round(statistics.mean(input_tokens), 2)}
    if output_tokens:
        out["output_tokens"] = {"n": len(output_tokens), "total": int(sum(output_tokens)),
                                 "mean": _round(statistics.mean(output_tokens), 2)}
    if errors:
        out["errors_by_type"] = dict(sorted(errors.items()))
    return out


def avaliar(registos: list[dict], k: int = 3) -> dict[str, Any]:
    grouped: dict[str, list[dict]] = defaultdict(list)
    for i, row in enumerate(registos, 1):
        if not isinstance(row, dict):
            raise ValueError(f"Registo {i}: esperado um objeto JSON.")
        agent = str(row.get("agent", "")).strip().lower()
        if agent not in AGENTES:
            raise ValueError(f"Registo {i}: agente desconhecido {agent!r}. Permitidos: {', '.join(sorted(AGENTES))}")
        grouped[agent].append(row)
    result = {"registos": len(registos), "k_ranking_retrieval": k, "agentes": {}}
    for agent, rows in sorted(grouped.items()):
        result["agentes"][agent] = {"operacional": _operational(rows), "qualidade": _agent_quality(agent, rows, k)}
    return result


def _iter_jsonl(path: Path):
    with path.open("r", encoding="utf-8") as f:
        for line_no, line in enumerate(f, 1):
            if not line.strip() or line.lstrip().startswith("#"):
                continue
            try:
                yield json.loads(line)
            except json.JSONDecodeError as e:
                raise ValueError(f"JSON inválido na linha {line_no}: {e}") from e


def medir_execucao(agent: str, func: Callable, *args, log_path: str | Path,
                   fallback_detector: Callable[[Any], bool] | None = None,
                   token_extractor: Callable[[Any], tuple[int | None, int | None]] | None = None,
                   **kwargs) -> Any:
    """Executa uma função, mede operação e acrescenta uma linha JSONL, sem guardar entrada/saída.

    Usar à volta da chamada que se quer medir. O registo inclui duração, sucesso,
    fallback e tokens se houver extrator. Não guardar relatos/perguntas neste log.
    """
    agent = agent.strip().lower()
    if agent not in AGENTES:
        raise ValueError(f"Agente desconhecido: {agent}")
    start = time.perf_counter()
    result = None
    error = None
    try:
        result = func(*args, **kwargs)
        success = True
    except Exception as exc:
        success = False
        error = type(exc).__name__
        raise
    finally:
        duration_ms = (time.perf_counter() - start) * 1000
        fallback = False
        if success and fallback_detector:
            try:
                fallback = bool(fallback_detector(result))
            except Exception:
                pass
        input_tokens = output_tokens = None
        if success and token_extractor:
            try:
                input_tokens, output_tokens = token_extractor(result)
            except Exception:
                pass
        event = {"agent": agent, "duration_ms": round(duration_ms, 2), "success": success,
                 "fallback": fallback, "input_tokens": input_tokens, "output_tokens": output_tokens,
                 "error_type": error}
        try:
            target = Path(log_path)
            target.parent.mkdir(parents=True, exist_ok=True)
            with target.open("a", encoding="utf-8") as f:
                f.write(json.dumps(event, ensure_ascii=False) + "\n")
        except OSError as exc:
            print(f"Aviso: não foi possível gravar telemetria: {exc}", file=sys.stderr)
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Calcula métricas dos agentes PerAI a partir de registos JSONL.")
    parser.add_argument("--input", required=True, help="JSONL de execuções anotadas")
    parser.add_argument("--output", help="Ficheiro JSON de saída; por omissão imprime no ecrã")
    parser.add_argument("--k", type=int, default=3, help="k para NDCG do ranking e métricas de recuperação (default: 3)")
    args = parser.parse_args(argv)
    if args.k < 1:
        parser.error("--k tem de ser pelo menos 1")
    try:
        result = avaliar(list(_iter_jsonl(Path(args.input))), k=args.k)
    except (OSError, ValueError) as e:
        print(f"Erro: {e}", file=sys.stderr)
        return 2
    payload = json.dumps(result, ensure_ascii=False, indent=2)
    if args.output:
        Path(args.output).write_text(payload + "\n", encoding="utf-8")
        print(f"Relatório gravado em {args.output}")
    else:
        print(payload)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
