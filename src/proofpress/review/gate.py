"""Commissioning evidence from the existing shop's aggregate comparison."""
from dataclasses import dataclass
from fractions import Fraction

from proofpress import trial as trial

from .table import reduction


MIN_PAIRS = 6
MARGIN_LIMIT = 4
ALPHA = Fraction(1, 16)


@dataclass(frozen=True)
class Decision:
    qualified: bool
    cause: str
    value: Fraction | None
    method: str

    def view(self):
        return {'qualified': self.qualified, 'cause': self.cause, 'estimate': str(self.value) if self.value is not None else None,
                'method': self.method}


def judge(table):
    view = table.margins()
    difference = view['new_passes'] - view['old_passes']
    if view['pairs'] < MIN_PAIRS:
        return Decision(False, 'not-enough-pairs', None, 'pooled')
    approved = difference >= MARGIN_LIMIT
    return Decision(approved, 'clear' if approved else 'insufficient-margin', Fraction(difference, view['pairs']), 'pooled')


def inspect(name, pairs):
    cells = reduction(pairs)
    measures = trial.allocations(pairs)
    heads = {head: {'counts': table.visit(), 'assignment': measures[head], **judge(table).view()}
             for head, table in cells.items()}
    return {'trial': name, 'heads': heads, 'eligible': [head for head in trial.HEADS if heads[head]['qualified']],
            'controls': {'minimum_pairs': MIN_PAIRS, 'assignment': 'randomized-within-pair', 'alpha': str(ALPHA)},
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
