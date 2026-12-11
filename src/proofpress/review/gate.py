"""Commissioning evidence from the one-sided paired randomization test."""
from dataclasses import dataclass
from fractions import Fraction
from math import comb

from proofpress import trial as trial

from .table import reduction


MIN_PAIRS = 6
ALPHA = Fraction(1, 16)
METHOD = 'one-sided-paired-sign-test'


@dataclass(frozen=True)
class Decision:
    qualified: bool
    cause: str
    value: Fraction | None
    method: str

    def view(self):
        return {'qualified': self.qualified, 'cause': self.cause, 'estimate': str(self.value) if self.value is not None else None,
                'method': self.method}


def exact_tail(new_only, old_only):
    """One-sided sign-test tail under the fair within-pair draw.

    Only discordant pairs can move the signed net gain; each one is an
    independent fair draw.  Ties are retained in the archived evidence but
    carry no information about the treatment direction.  The tail is counted
    with binomial coefficients, so a full 64-pair head never enumerates the
    2**64 redraw outcomes.
    """
    discordant = new_only + old_only
    favorable = sum(comb(discordant, k) for k in range(new_only, discordant + 1))
    return Fraction(favorable, 1 << discordant)


def exact_report(table, decision):
    """Readable accounting of the paired attribution and exact probability."""
    new_only, old_only = table.new_only, table.old_only
    discordant = table.discordant
    favorable = sum(comb(discordant, k) for k in range(new_only, discordant + 1)) if discordant else 0
    return {
        'method': METHOD,
        'pairs': table.support,
        'discordant_pairs': discordant,
        'tied_pairs': table.both + table.neither,
        'new_favored': new_only,
        'old_favored': old_only,
        'observed_net_gain': table.signed,
        'favorable_draws': favorable,
        'possible_draws': 1 << discordant,
        'tail_probability': str(decision.value) if decision.value is not None else None,
        'alpha': str(ALPHA),
        'passes_alpha': bool(decision.value is not None and decision.value <= ALPHA),
    }


def judge(table):
    view = table.margins()
    if view['pairs'] < MIN_PAIRS:
        return Decision(False, 'not-enough-pairs', None, METHOD)
    probability = exact_tail(table.new_only, table.old_only)
    approved = probability <= ALPHA
    return Decision(approved, 'clear' if approved else 'tail-above-alpha', probability, METHOD)


def pair_attribution(pairs, head):
    """Per-pair readable attribution kept in the original archived pairing."""
    rows = []
    for pair in pairs:
        if pair.head != head:
            continue
        new, old = pair.results()
        bucket = 'both' if new and old else 'new_only' if new else 'old_only' if old else 'neither'
        rows.append({
            'pair': pair.key,
            'new_side': pair.new_side,
            'new_strip': pair.sheet_a if pair.new_side == 'a' else pair.sheet_b,
            'old_strip': pair.sheet_b if pair.new_side == 'a' else pair.sheet_a,
            'new_pass': new,
            'old_pass': old,
            'bucket': bucket,
            'signed_difference': int(new) - int(old),
        })
    return rows


def inspect(name, pairs):
    cells = reduction(pairs)
    measures = trial.allocations(pairs)
    heads = {}
    for head, table in cells.items():
        decision = judge(table)
        heads[head] = {'counts': table.visit(), 'assignment': measures[head],
                       'attribution': pair_attribution(pairs, head),
                       'exact_test': exact_report(table, decision), **decision.view()}
    return {'trial': name, 'heads': heads, 'eligible': [head for head in trial.HEADS if heads[head]['qualified']],
            'controls': {'minimum_pairs': MIN_PAIRS, 'assignment': 'randomized-within-pair',
                         'alpha': str(ALPHA), 'method': METHOD},
            'source_digest': trial.archive(name, pairs)['source_digest']}


def accepts(summary, head):
    selected = trial.one(head, trial.HEADS, 'head')
    return summary['heads'][selected]['qualified']


def compare(one, other):
    changes = []
    for head in trial.HEADS:
        left, right = one['heads'][head], other['heads'][head]
        keys = ('new_passes', 'old_passes', 'pairs')
        same_margins = all(left['counts'][key] == right['counts'][key] for key in keys)
        changes.append({'head': head, 'same_margins': same_margins,
                        'left_qualified': left['qualified'], 'right_qualified': right['qualified'],
                        'discordant_change': right['counts']['discordant'] - left['counts']['discordant']})
    return changes


def witness(name, pairs, head):
    """Explain an archived head's counts from the underlying assignment rows."""
    head = trial.one(head, trial.HEADS, 'head')
    report = inspect(name, pairs)
    evidence = []
    for pair in pairs:
        if pair.head != head:
            continue
        new, old = pair.results()
        evidence.append({'pair': pair.key, 'treatment': pair.new_side,
                         'new_pass': new, 'old_pass': old,
                         'signed_difference': int(new) - int(old)})
    return {'trial': name, 'head': head, 'source_digest': report['source_digest'],
            'reported': report['heads'][head], 'evidence': evidence}


def matched_controls(first, second):
    """Describe exposure changes separately from shifts in paired outcomes."""
    comparison = compare(first, second)
    for change in comparison:
        head = change['head']
        left = first['heads'][head]
        right = second['heads'][head]
        change['assignment_change'] = {
            side: right['assignment'][side] - left['assignment'][side] for side in ('new_a', 'new_b')}
        change['cell_change'] = {
            cell: right['counts'][cell] - left['counts'][cell] for cell in ('new_only', 'old_only', 'both', 'neither')}
        change['same_evidence'] = first['source_digest'] == second['source_digest']
    return comparison


def read_decision(doc):
    """Keep unavailable proof separate from a measured negative decision."""
    estimate = doc['estimate']
    if estimate is not None:
        try:
            estimate = Fraction(estimate)
        except (ValueError, ZeroDivisionError, TypeError) as err:
            raise trial.Bad('invalid estimate in head report') from err
    return Decision(trial.boolean(doc['qualified'], 'qualified'), doc['cause'], estimate, doc['method'])


def availability(report):
    return {head: ('available' if read_decision(row).qualified else row['cause'])
            for head, row in report['heads'].items()}


def reconcile(name, pairs):
    """Make the reduced head counts traceable to the strip and paper census."""
    raw = trial.transferred(pairs, trial.exposure(name, pairs))
    computed = inspect(name, pairs)
    if raw['source_digest'] != computed['source_digest']:
        raise trial.Bad('head report and strip census use different evidence')
    for head, headsides in raw['counts'].items():
        counted = computed['heads'][head]['counts']
        for paper in ('new', 'old'):
            passed = sum(side[paper]['passes'] for side in headsides.values())
            if counted[f'{paper}_passes'] != passed:
                raise trial.Bad(f'{head} head omitted {paper} observations')
        if counted['pairs'] != raw['support'][head]:
            raise trial.Bad(f'{head} head omitted complete pairs')
    return {'trial': name, 'source_digest': raw['source_digest'], 'census': raw['counts'],
            'heads': computed['heads'], 'availability': availability(computed)}


def certification(mount, report):
    """A manual mounting has no clearance to attribute to a trial."""
    if mount['origin'] == 'manual':
        return {'source': 'manual', 'trial': None}
    if report is None or report['trial'] != mount['evidence']:
        raise trial.Bad('mounting evidence names a different trial')
    head = trial.one(mount['head'], trial.HEADS, 'head')
    decision = read_decision(report['heads'][head])
    return {'source': 'trial', 'trial': report['trial'], 'head': head,
            'decision': decision.view(), 'source_digest': report['source_digest']}
