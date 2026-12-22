#!/usr/bin/env python3
"""Read Claude session logs and one Codex turn; write aggregate facts, never transcript bodies."""
import argparse
from datetime import datetime, timezone
import json
import re
from pathlib import Path


TOKEN_KEYS = ('input', 'cache_read', 'cache_write', 'output', 'reasoning')


def rows(path):
    with Path(path).open(encoding='utf-8-sig') as stream:
        for number, line in enumerate(stream, 1):
            if line.strip():
                try:
                    row = json.loads(line)
                except json.JSONDecodeError as exc:
                    raise ValueError(f'{path}:{number}: invalid JSONL') from exc
                if not isinstance(row, dict):
                    raise ValueError(f'{path}:{number}: expected a JSON object')
                yield number, row


def tokens(usage, provider):
    output = usage.get('output_tokens', 0)
    cache = usage.get('cache_read_input_tokens' if provider == 'claude' else 'cached_input_tokens', 0)
    reasoning = (usage.get('output_tokens_details') or {}).get('thinking_tokens', 0) if provider == 'claude' else usage.get('reasoning_output_tokens', 0)
    # Codex input includes cache; Claude's three input fields are disjoint.
    write = usage.get('cache_creation_input_tokens' if provider == 'claude' else 'cache_write_input_tokens', 0)
    return {'input': usage.get('input_tokens', 0) - (cache + write if provider == 'codex' else 0),
            'cache_read': cache,
            'cache_write': write,
            'output': output, 'reasoning': reasoning}


def finish_total(result):
    # Reasoning is already part of output; do not add it twice.
    result['total'] = sum(result[k] for k in ('input', 'cache_read', 'cache_write', 'output'))
    inputs = result['input'] + result['cache_read'] + result['cache_write']
    result['cache_ratio'] = result['cache_read'] / inputs if inputs else None
    return result


def total(items):
    return finish_total({k: sum(x.get(k, 0) for x in items) for k in TOKEN_KEYS})


def summarize_noninteger_requests(requests):
    # Retain Python's existing sum behavior for noninteger input (including
    # compensated float sums on newer Python versions).
    models = {}
    for item in requests.values():
        model = item['model']
        if not isinstance(model, str) or not model.strip():
            model = 'unknown'
        models.setdefault(model, []).append(item['tokens'])
    return {'requests': len(requests), 'tokens': total([x['tokens'] for x in requests.values()]),
            'models': [{'name': name, 'requests': len(items), 'tokens': total(items)['total']}
                       for name, items in sorted(models.items())]}


def summarize_requests(requests):
    models, overall = {}, dict.fromkeys(TOKEN_KEYS, 0)
    for item in requests.values():
        model = item['model']
        if not isinstance(model, str) or not model.strip():
            model = 'unknown'
        group = models.get(model)
        if group is None:
            group = models[model] = {'requests': 0, 'tokens': dict.fromkeys(TOKEN_KEYS, 0)}
        group['requests'] += 1
        for key in TOKEN_KEYS:
            count = item['tokens'].get(key, 0)
            if not isinstance(count, int):
                return summarize_noninteger_requests(requests)
            overall[key] += count
            group['tokens'][key] += count
    return {'requests': len(requests), 'tokens': finish_total(overall),
            'models': [{'name': name, 'requests': group['requests'],
                        'tokens': finish_total(group['tokens'])['total']}
                       for name, group in sorted(models.items())]}


def timestamp_instant(raw, *, require_offset=False):
    if not isinstance(raw, str):
        return None
    # fromisoformat on Python 3.8 only accepts three or six fractional digits.
    # Compare whole seconds and the fractional remainder independently to
    # preserve the ordering of even sub-microsecond timestamp spellings.
    fraction = re.search(r"(?<=\d{2}:\d{2}:\d{2})[.,]([0-9]+)(?=Z$|[+-]\d{2}:?\d{2}$|$)", raw)
    digits = fraction[1].rstrip('0') if fraction else ''
    if fraction:
        raw = raw[:fraction.start()] + raw[fraction.end():]
    try:
        stamp = datetime.fromisoformat(raw[:-1] + '+00:00' if raw.endswith('Z') else raw)
    except ValueError:
        return None
    if require_offset and stamp.tzinfo is None:
        return None
    return (stamp if stamp.tzinfo is not None else stamp.replace(tzinfo=timezone.utc), digits)


def claude_session(path):
    path = Path(path).resolve()
    children = sorted(log for log in path.with_suffix('').joinpath('subagents').glob('*.jsonl')
                      if log.is_file())
    requests, missing_usage, raw_usage = {}, set(), 0
    first = last = None
    for log in [path, *children]:
        for line, row in rows(log):
            kind, message = row.get('type'), row.get('message') or {}
            if log == path and kind in ('user', 'assistant', 'system'):
                raw = row.get('timestamp')
                stamp = timestamp_instant(raw)
                if stamp is not None:
                    if first is None or stamp < first[0]:
                        first = (stamp, raw)
                    if last is None or stamp > last[0]:
                        last = (stamp, raw)
            if kind != 'assistant' or message.get('model') == '<synthetic>':
                continue
            key, usage = message.get('id'), message.get('usage')
            if key and usage:
                raw_usage += 1
                model = message.get('model')
                if not isinstance(model, str) or not model.strip():
                    model = requests.get(key, {}).get('model', 'unknown')
                requests[key] = {'model': model, 'tokens': tokens(usage, 'claude')}
            elif key:
                missing_usage.add(key)
    return {'provider': 'Claude Code', 'session_id': path.stem, 'source': str(path),
            'start': first[1] if first else None, 'end': last[1] if last else None,
            'subagents': len(children), 'usage_available': bool(requests),
            'raw_usage_rows': raw_usage, 'duplicate_usage_rows': raw_usage - len(requests),
            'missing_usage_requests': len(missing_usage - requests.keys()), **summarize_requests(requests)}


def codex_turn(path, turn_id):
    requests = {}
    active, model, started, ended = False, 'unknown', None, None
    last_stamp, token_count_rows, completed, raw_usage = None, 0, False, 0
    cumulative = None
    saw_start = False
    for line, row in rows(path):
        kind, data, stamp = row.get('type'), row.get('payload') or {}, row.get('timestamp')
        event = data.get('type')
        if kind == 'turn_context':
            active = data.get('turn_id') == turn_id
            if active:
                label = data.get('model')
                if isinstance(label, str) and label.strip():
                    model = label
        if kind == 'event_msg' and event == 'task_started':
            active = data.get('turn_id') == turn_id
            if active:
                started = stamp or None
                saw_start = True
        if active and stamp:
            last_stamp = stamp
        if kind == 'token_usage_record' and data.get('turn_id') == turn_id:
            key = data.get('response_id')
            if key and data.get('usage'):
                raw_usage += 1
                # A late usage update belongs to the original response, not the newer model context.
                prior_model = requests.get(key, {}).get('model', 'unknown')
                response_model = prior_model if prior_model != 'unknown' else model
                requests[key] = {'model': response_model, 'tokens': tokens(data['usage'], 'codex'), 'line': line}
                counter = (data.get('turn_token_usage') or {}).get('total_tokens')
                if counter is not None:
                    cumulative = counter
        if not active:
            continue
        if kind == 'event_msg' and event == 'token_count':
            token_count_rows += 1  # display coverage; never add the cumulative counter
        if kind == 'event_msg' and event == 'task_complete' and data.get('turn_id') == turn_id:
            ended, completed = stamp, True
            active = False
    if not saw_start:
        raise ValueError(f'turn {turn_id} has no task_started boundary in {path}')
    result = summarize_requests(requests)
    return {'provider': 'Codex', 'source': str(Path(path).resolve()), 'turn_id': turn_id,
            'start': started, 'end': ended or last_stamp, 'complete': completed,
            'raw_usage_rows': raw_usage,
            'duplicate_usage_rows': raw_usage - len(requests), 'ignored_cumulative_rows': token_count_rows,
            'turn_counter_total': cumulative,
            'counter_matches': result['tokens']['total'] == cumulative if cumulative is not None else None,
            'usage_available': bool(requests), **result}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', required=True, help='Original Claude JSONL; includes its subagents directory')
    parser.add_argument('--run', required=True, help='Codex JSONL for the map generation')
    parser.add_argument('--turn', required=True, help='Exact Codex turn ID; never the whole thread')
    parser.add_argument('--out', required=True, help='Output JSON inside the map output directory')
    args = parser.parse_args()
    report = {'generated_at': datetime.now(timezone.utc).isoformat(),
              'original': claude_session(args.source), 'skill_run': codex_turn(args.run, args.turn),
              'notes': ['总量包含缓存读取；推理 Token 已计入输出，不重复相加。',
                        '原始会话包含其保留的子任务日志，按消息 ID 去重。',
                        '本轮 Skill 使用包含该调用回合的读取、分析、绘图与校验；不含 Skill 自身的开发迭代。',
                        '数字来自日志中的逐请求用量，不是账单；缺失用量不作估算。']}

    destination = Path(args.out)
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({k: {'tokens': v['tokens']['total'], 'requests': v['requests']} for k, v in report.items() if k in ('original', 'skill_run')}, ensure_ascii=False))


if __name__ == '__main__':
    main()
