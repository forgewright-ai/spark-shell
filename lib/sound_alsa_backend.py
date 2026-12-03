"""ALSA domain operations owned by one continuously observed audio session."""
from pathlib import Path
import re

from sound import Refused, digest, text
from sound_alsa import Card, Failed, Library
from sound_alsa_config import Configuration
from sound_alsa_mixer import Mixer, Unavailable
from sound_alsa_recovery import Receipt


class Audio:
    def __init__(self, locator, folder):
        if not isinstance(locator, str) or not re.fullmatch(r'[0-9a-f]{32}', locator):
            raise Refused('the sound observation identity is invalid')
        self.locator, self.folder = locator, Path(folder)
        self.library, self.cards = None, {}

    def discover(self):
        return sorted(int(path.name[4:]) for path in Path('/sys/class/sound').glob('card*')
                      if re.fullmatch(r'card(?:0|[1-9][0-9]{0,2})', path.name)
                      and int(path.name[4:]) <= 255)

    def open(self, index):
        card = Card(self.library, index)
        try:
            return card, Mixer(card)
        except BaseException:
            card.close()
            raise

    def route(self, direction):
        with Configuration(self.library) as configuration:
            return configuration.route('pcm', direction)

    def poll(self):
        # Drain the subscribed hardware handles without opening a new device.
        # Lost observation closes that epoch; discovery may offer a new one.
        for index, (card, _) in list(self.cards.items()):
            try:
                card.check()
                card.events()
            except (Failed, OSError):
                del self.cards[index]
                card.close()

    def snapshot(self, direction, check=lambda: None, *, exact=False):
        if direction not in ('out', 'mic'):
            raise Refused('choose output or microphone audio')
        if self.library is None:
            self.library = Library()
        check()
        self.poll()
        route = self.route(direction)
        check()
        rows, incomplete = [], False
        indices = self.discover()
        for index in indices:
            check()
            try:
                if index not in self.cards:
                    self.cards[index] = self.open(index)
                card, mixer = self.cards[index]
                information = card.check()
                state = mixer.inspect(direction)
                if card.check() != information:
                    raise Failed('native card information changed during discovery')
                if not state['group']['active'] or not state['group']['channels']:
                    continue
                server = digest([card.identity, card.epoch])
                target = {'backend': 'alsa', 'server': server, 'direction': direction,
                          'native_id': index, 'serial': card.epoch}
                target['ref'] = 'audio:' + self.locator + ':' + digest([target, state['group']])
                default = route['kind'] == 'hardware' and route['card'] in (index, str(index), information['id'])
                rows.append({**target, 'name': text(information['name']) or 'Audio device',
                             'default': default, 'alsa': state, 'route': route, 'card_id': information['id']})
            except Unavailable:
                continue  # Successful native enumeration confirmed no mixer.
            except (Failed, OSError):
                incomplete = True
        if indices != self.discover() or route != self.route(direction):
            raise Refused('the native audio route changed during discovery; refresh it')
        check()
        if incomplete and not exact:
            raise Refused('audio discovery is incomplete; device names cannot be resolved safely', 'unconfirmed')
        return rows

    def choose(self, direction, target, check=lambda: None):
        exact = isinstance(target, str) and bool(re.fullmatch(r'audio:' + self.locator + r':[0-9a-f]{64}', target))
        rows = self.snapshot(direction, check, exact=exact)
        if target == '@default':
            matches = [row for row in rows if row['default']]
        elif isinstance(target, str) and target.casefold().startswith(('audio:', 'id:')):
            matches = [row for row in rows if row['ref'] == target]
        elif isinstance(target, str) and target:
            matches = [row for row in rows if row['name'].casefold() == target.casefold()]
        else:
            matches = []
        if len(matches) != 1:
            raise Refused('the audio selection is missing, stale or ambiguous; refresh the devices')
        return matches[0]

    @staticmethod
    def target(row):
        return {key: row[key] for key in ('ref', 'backend', 'server', 'direction', 'native_id', 'serial')}

    @staticmethod
    def state(native):
        group = native['group']
        level = None
        if group['volume'] and native['volume']:
            low, high = group['range']
            level = round(100 * (native['volume'][0] - low) / (high - low))
        return {'level': level, 'muted': int(not any(native['switch'])) if group['switch'] else 0,
                'can_volume': group['volume'], 'can_mute': group['switch']}

    def read_row(self, row):
        return {'target': self.target(row), 'name': row['name'], 'default': row['default'],
                'state': self.state(row['alsa']), 'revision': digest(row['alsa']), 'routing': digest(row['route'])}

    def read(self, direction, target, check=lambda: None):
        return self.read_row(self.choose(direction, target, check))

    def expected(self, native, operation, value):
        state, group = self.state(native), native['group']
        if operation == 'adjust' and type(value) is int and -100 <= value <= 100 and state['level'] is not None:
            operation, value = 'level', max(0, min(100, state['level'] + value))
        if operation == 'toggle' and value is None:
            operation, value = 'muted', 1 - state['muted']
        if operation == 'level' and type(value) is int and 0 <= value <= 100 and group['volume']:
            low, high = group['range']
            return 'volume', [low + round(value * (high - low) / 100)] * len(group['channels'])
        if operation == 'muted' and type(value) is int and value in (0, 1) and group['switch']:
            return 'switch', [1 - value] * len(group['channels'])
        raise Refused('the selected native mixer does not support the requested volume or mute operation')

    def prepare(self, direction, target, operation, value, check=lambda: None):
        row = self.choose(direction, target, check)
        field, wanted = self.expected(row['alsa'], operation, value)
        return {'before': self.read_row(row), 'field': field, 'expected': wanted}

    def change(self, direction, target, operation, value, expected, check=lambda: None):
        if not isinstance(target, str) or not re.fullmatch(r'audio:' + self.locator + r':[0-9a-f]{64}', target):
            raise Refused('select an exact device from this sound observation')
        row = self.choose(direction, target, check)
        before = self.read_row(row)
        if (not isinstance(expected, dict)
                or any(expected.get(key) != before[key] for key in ('target', 'state', 'default', 'revision', 'routing'))):
            raise Refused('sound changed before apply; refresh the device')
        field, wanted = self.expected(row['alsa'], operation, value)
        receipt = Receipt(self.folder)
        def current():
            check()
            if (self.route(direction) != row['route']
                    or self.cards[row['native_id']][0].check()['id'] != row['card_id']):
                raise Refused('the native audio route changed before apply; refresh it')
            check()
        state = receipt.apply(self.cards[row['native_id']][1], self.target(row), row['alsa'], field, wanted, current)
        return {'status': 'succeeded', 'target': self.target(row), 'name': row['name'],
                'state': self.state(state), 'recovery': receipt.token, 'changed': bool(receipt.record['native']['owned'])}

    def restore(self, direction, token, check=lambda: None):
        receipt = Receipt(self.folder, token)
        if receipt.record['kind'] != 'sound:' + direction:
            raise Refused('choose a recovery receipt for this sound direction')
        row = self.choose(direction, receipt.record['target'].get('ref'), check)
        state = receipt.restore(self.cards[row['native_id']][1], self.target(row), row['alsa'], check)
        return {'status': 'succeeded', 'target': self.target(row), 'name': row['name'],
                'state': self.state(state), 'recovery': token, 'changed': False}

    def close(self):
        cards, self.cards = self.cards, {}
        for card, _ in cards.values():
            card.close()
