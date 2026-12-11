"""Order layout and orientation are separately retained through production."""
from dataclasses import dataclass

from proofpress import plate as plate
from proofpress import trial as trial

from .face import Face


LAYOUTS = {'margin-left': (1, plate.REGISTER), 'margin-right': (plate.REGISTER, 5)}


@dataclass(frozen=True)
class Order:
    name: str
    run: str
    layout: str
    opening: Face = Face()

    @classmethod
    def prepare(cls, doc):
        trial.shape(doc, {'order', 'run', 'layout'}, 'input')
        return cls(trial.tag(doc['order'], 'order'), trial.tag(doc['run'], 'run'),
                   trial.one(doc['layout'], LAYOUTS, 'layout'))

    @classmethod
    def load(cls, doc):
        opening = Face.read(doc['opening'])
        initial = cls.prepare({key: doc[key] for key in ('order', 'run', 'layout')})
        return cls(initial.name, initial.run, initial.layout, opening)

    def expected(self):
        return LAYOUTS[self.layout]

    def expectation(self, face):
        return sorted(face.physical(position) for position in self.expected())

    def doc(self):
        return {'order': self.name, 'run': self.run, 'layout': self.layout, 'opening': self.opening.doc()}


def turn_request(doc):
    trial.shape(doc, {'order', 'revision'}, 'input')
    return trial.tag(doc['order'], 'order'), trial.number(doc['revision'], 0, 1, 'revision')


def docket(order, current, terminal, attempts):
    return {'order': order.doc(), 'face': current.doc(), 'status': 'accepted' if terminal else 'pending',
            'expected_physical_holes': order.expectation(current), 'attempts': attempts,
            'accepted_attempt': terminal}


def prepared_on(order, run):
    if order.run != run:
        raise trial.Bad(f'order {order.name} is assigned to run {order.run}')
    return order


def layout_card(layout):
    selected = trial.one(layout, LAYOUTS, 'layout')
    return {'layout': selected, 'logical_holes': list(LAYOUTS[selected]),
            'register': plate.REGISTER, 'width': plate.WIDTH}
