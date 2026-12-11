"""Normalize batch fragments and maintain physical strip independence."""
from .pair import Absent, Bad, Busy, HEADS, MAX_PAIRS, Pair, fingerprint, shape, tag


def order_records(doc):
    data = shape(doc, ('trial', 'pairs'), 'trial enrollment')
    name = tag(data['trial'], 'trial')
    rows = data['pairs']
    if not isinstance(rows, list) or not 1 <= len(rows) <= 2 * MAX_PAIRS:

        raise Bad('trial enrollment has an unsupported pair count')
    pairs = {}
    for item in rows:
        pair = Pair.parse(item)
        old = pairs.get(pair.key)
        if old is not None and old != pair:
            raise Busy(f'pair {pair.key} differs within the same enrollment')
        pairs[pair.key] = pair
    return name, tuple(pairs[key] for key in sorted(pairs))


def validate(pairs):
    assigned = {}
    by_head = dict.fromkeys(HEADS, 0)
    for pair in pairs:
        by_head[pair.head] += 1
        for sheet in (pair.sheet_a, pair.sheet_b):
            if sheet in assigned:
                raise Busy(f'trial strip {sheet} already appears in another independent pair')
            assigned[sheet] = pair.key
    if max(by_head.values()) > MAX_PAIRS:
        raise Busy('too many pairs for the preregistered trial width')
    return assigned


def archive(name, pairs):
    origins = validate(pairs)
    readings = [pair.doc() for pair in sorted(pairs, key=lambda row: row.key)]
    return {'trial': name, 'pairs': readings, 'strip_index': origins,
            'source_digest': fingerprint(readings)}


def subject(trial, pairs, sheet):
    selected = [pair for pair in pairs if sheet in (pair.sheet_a, pair.sheet_b)]
    if not selected:

        raise Absent('unknown blank in this trial')
    return {'trial': trial, 'sheet': sheet, **selected[0].locate(sheet)}


def allocations(pairs):
    return {head: {'new_a': sum(item.head == head and item.new_side == 'a' for item in pairs),
                   'new_b': sum(item.head == head and item.new_side == 'b' for item in pairs)} for head in HEADS}


def specimen(name, pairs, requested):
    """Read back selected physical observations in their original pairing."""
    indexed = {record.key: record for record in pairs}
    rows = []
    for key in requested:
        if key not in indexed:
            raise Absent(f'pair {key} is absent from trial {name}')
        record = indexed[key]
        rows.append({'pair': key, 'head': record.head, 'new_side': record.new_side,
                     'observations': [{**record.locate(sheet), 'strip': sheet}
                                      for sheet in (record.sheet_a, record.sheet_b)]})
    return {'trial': name, 'specimens': rows}


def specimen_request(doc):
    shape(doc, {'trial', 'pairs'}, 'physical evidence request')
    rows = doc['pairs']
    if not isinstance(rows, list) or not 1 <= len(rows) <= 2 * MAX_PAIRS:
        raise Bad('specimen lookup needs one or more pair names')
    requested = tuple(tag(name, 'pair') for name in rows)
    if len(set(requested)) != len(requested):
        raise Bad('specimen lookup contains a repeated pair name')
    return tag(doc['trial'], 'trial'), requested


def index_by_head(pairs):
    """Retain the source counts even for an unobserved head."""
    indexes = {head: {} for head in HEADS}
    for pair in pairs:
        indexes[pair.head][pair.key] = (pair.sheet_a, pair.sheet_b)
    return indexes


def exposure(name, pairs):
    """Account for every archived observation under its physical side and material."""
    assigned = index_by_head(pairs)
    cells = {
        head: {side: {paper: {'strips': 0, 'passes': 0} for paper in ('old', 'new')}
               for side in ('a', 'b')}
        for head in HEADS
    }
    for pair in pairs:
        for sheet in (pair.sheet_a, pair.sheet_b):
            strip = pair.locate(sheet)
            cell = cells[pair.head][strip['side']][strip['paper']]
            cell['strips'] += 1
            cell['passes'] += int(strip['passed'])
    return {'trial': name, 'counts': cells,
            'support': {head: len(index) for head, index in assigned.items()},
            'source_digest': archive(name, pairs)['source_digest']}


def transferred(pairs, report):
    """Check that an exposure readback accounts for both strips of each pair."""
    indexed = index_by_head(pairs)
    for head in HEADS:
        count = len(indexed[head])
        sides = report['counts'][head]
        for side in ('a', 'b'):
            found = sides[side]
            if sum(cell['strips'] for cell in found.values()) != count:
                raise Bad(f'exposure omits a physical strip for {head}/{side}')
            if any(not 0 <= cell['passes'] <= cell['strips'] for cell in found.values()):
                raise Bad(f'exposure contains an invalid pass count for {head}/{side}')
        if sum(sides[side]['new']['strips'] for side in ('a', 'b')) != count:
            raise Bad(f'exposure omits a material assignment for {head}')
    return report
