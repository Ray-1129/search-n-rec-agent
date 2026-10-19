"""Paired benchmark scoring and conservative, cache-aware CNY cost accounting."""
import math
import random
from datetime import datetime, timezone, timedelta
from statistics import mean

from agent.query_enhancement import Intent
from retrieval.attribute_filter import rejection_reasons


def normalized(value):
    if isinstance(value, str):
        return value.strip().casefold()
    if isinstance(value, list):
        return sorted(normalized(v) for v in value)
    return value


def field_equal(actual, expected):
    # Do not equate bools with numeric 0/1, or missing values with empty lists.
    if type(actual) is bool or type(expected) is bool:
        return type(actual) is type(expected) and actual == expected
    return normalized(actual) == normalized(expected)


def retrieval_metrics(ids, grades, k):
    relevant = {pid for pid, grade in grades.items() if grade > 0}
    if not relevant:
        return None
    ids = list(dict.fromkeys(ids))[:k]
    hits = len(set(ids) & relevant)
    dcg = sum((2 ** grades.get(pid, 0) - 1) / math.log2(i + 2) for i, pid in enumerate(ids))
    ideal = sum((2 ** grade - 1) / math.log2(i + 2)
                for i, grade in enumerate(sorted(grades.values(), reverse=True)[:k]))
    return {f'recall@{k}': hits / len(relevant), f'ndcg@{k}': dcg / ideal,
            f'hit@{k}': int(hits > 0)}


def score_trial(question, record, grades, products):
    gold = question['expected']
    actual = record.get('intent') or {}
    fields = {}
    for field in question['check_fields']:
        values = [gold[field]] + question.get('acceptable_values', {}).get(field, [])
        fields[field] = field in actual and any(field_equal(actual[field], v) for v in values)
    success = record.get('status') in ('completed', 'clarify', 'out_of_scope')
    intent_correct = bool(success and all(fields.values()))
    ids = record.get('result_ids', []) if record.get('status') == 'completed' else []
    violations = []
    if gold['status'] == 'ready':
        intent = Intent.model_validate(gold)
        for pid in ids:
            reasons = rejection_reasons(products[pid], intent) if pid in products else ['unknown_product']
            if reasons:
                violations.append({'product_id': pid, 'reasons': reasons})
    score = dict(intent_correct=int(intent_correct), status_correct=int(success and actual.get('status') == gold['status']),
                 fields=fields, failed=int(not success),
                 wrong_clarify=int(gold['status'] == 'ready' and record.get('status') == 'clarify'),
                 wrong_recommendation=int(gold['status'] != 'ready' and bool(record.get('result_ids'))),
                 hard_violation=int(bool(violations)), violations=violations)
    if gold['status'] == 'ready':
        for k in (5, 10):
            metrics = retrieval_metrics(ids, grades, k)
            if metrics is not None:
                score.update(metrics)
        if not any(g > 0 for g in grades.values()):
            score['correct_empty'] = int(record.get('status') == 'completed' and not ids)
    return score


def percentile(values, fraction):
    if not values:
        return None
    values = sorted(values)
    position = (len(values) - 1) * fraction
    low, high = math.floor(position), math.ceil(position)
    return values[low] + (values[high] - values[low]) * (position - low)


def paired_bootstrap(a, b, repeats=2000, seed=20261010):
    if not a or len(a) != len(b):
        return None
    delta = [y - x for x, y in zip(a, b)]
    rng = random.Random(seed)
    samples = [mean(delta[rng.randrange(len(delta))] for _ in delta) for _ in range(repeats)]
    return {'direction': 'qwen_plus - default', 'pairs': len(delta), 'delta': mean(delta),
            'ci95': [percentile(samples, .025), percentile(samples, .975)], 'seed': seed, 'repeats': repeats}


def integer(value):
    return value if type(value) is int and value >= 0 else None


def normalize_usage(response):
    usage = response.get('usage') if isinstance(response, dict) else None
    usage = usage if isinstance(usage, dict) else {}
    prompt = integer(usage.get('prompt_tokens'))
    completion = integer(usage.get('completion_tokens'))
    details = usage.get('prompt_tokens_details')
    details = details if isinstance(details, dict) else {}
    hit = integer(usage.get('prompt_cache_hit_tokens', details.get('cached_tokens')))
    miss = integer(usage.get('prompt_cache_miss_tokens'))
    invalid = False
    if prompt is not None:
        if hit is not None and (hit > prompt or (miss is not None and hit + miss != prompt)):
            hit, miss, invalid = None, None, True
        elif miss is not None and miss > prompt:
            hit, miss, invalid = None, None, True
        elif hit is not None and miss is None:
            miss = prompt - hit
        elif miss is not None and hit is None:
            hit = prompt - miss
    else:
        hit, miss = None, None
    return dict(input_tokens=prompt, output_tokens=completion, cache_hit_tokens=hit,
                cache_miss_tokens=miss, invalid_cache_usage=invalid)


def request_cost(event, card):
    """Never silently count missing usage, cache data, unknown regions or failures as zero."""
    tokens = event.get('usage', {})
    prompt, completion = tokens.get('input_tokens'), tokens.get('output_tokens')
    if not card or not card.get('verified') or prompt is None or completion is None:
        return {'exact_cny': None, 'lower_cny': None, 'upper_cny': None, 'reason': 'unknown_price_or_usage'}
    if prompt > card.get('max_input_tokens', 0):
        return {'exact_cny': None, 'lower_cny': None, 'upper_cny': None, 'reason': 'unpriced_input_tier'}
    if event.get('requested_model') != card.get('model_id'):
        return {'exact_cny': None, 'lower_cny': None, 'upper_cny': None, 'reason': 'model_price_mismatch'}
    # Official DeepSeek pricing is based on UTC+8 weekdays/hours, not the user's UI timezone.
    rates = [card['rates']]
    reason = 'cache_usage_missing' if tokens.get('cache_hit_tokens') is None else None
    if card.get('peak_rates'):
        at = datetime.fromtimestamp(event['started_at'], timezone.utc).astimezone(timezone(timedelta(hours=8)))
        hour = at.hour + at.minute / 60
        peak = at.weekday() < 5 and (9 <= hour < 12 or 14 <= hour < 18)
        if peak and at.date().isoformat() not in card.get('holidays', []):
            if card.get('holiday_calendar_complete'):
                rates = [card['peak_rates']]
            else:
                rates.append(card['peak_rates'])
                reason = 'holiday_calendar_unverified'
    costs = []
    hit = tokens.get('cache_hit_tokens')
    for rate in rates:
        for cached in ([hit] if hit is not None else [0, prompt]):
            costs.append(((prompt - cached) * rate['input'] + cached * rate['cached_input'] +
                          completion * rate['output']) / 1_000_000)
    exact = costs[0] if reason is None else None
    return {'exact_cny': exact, 'lower_cny': min(costs), 'upper_cny': max(costs), 'reason': reason}


def aggregate_cost(events, card):
    requests = [e for e in events if e.get('event') == 'request']
    costs = [request_cost(e, card) for e in requests]
    # A crash between start and completion may include a billed request with no received event.
    incomplete = any(e.get('event') == 'interrupted' for e in events)
    fully_known = bool(requests) and not incomplete and all(c['exact_cny'] is not None for c in costs)
    def total(field):
        values = [e['usage'].get(field) for e in requests]
        known = [v for v in values if v is not None]
        return {'known_sum': sum(known), 'unknown_requests': sum(v is None for v in values),
                'total': sum(known) if values and len(known) == len(values) and not incomplete else None}
    return dict(requests=len(requests), retries=sum(e.get('attempt', 1) > 1 for e in requests),
                input_tokens=total('input_tokens'), output_tokens=total('output_tokens'),
                cache_hit_tokens=total('cache_hit_tokens'),
                total_cny=sum(c['exact_cny'] for c in costs) if fully_known else None,
                known_cny=sum(c['exact_cny'] for c in costs if c['exact_cny'] is not None),
                priced_lower_cny=sum(c['lower_cny'] for c in costs if c['lower_cny'] is not None),
                priced_upper_cny=sum(c['upper_cny'] for c in costs if c['upper_cny'] is not None),
                unknown_requests=sum(c['exact_cny'] is None for c in costs), interrupted=incomplete,
                complete=fully_known,
                average_request_cny=(sum(c['exact_cny'] for c in costs) / len(requests)) if fully_known else None)
