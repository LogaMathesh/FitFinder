"""Outfit of the Day: picking rules and the /outfits/daily endpoints."""
import json

import pytest

from services import daily_outfit as d


def piece(id, position, description='', season=None, favorite=False, style='casual', color='black'):
    return {'id': id, 'position': position, 'style': style, 'color': color, 'favorite': favorite,
            'meta': {'description': description, 'season': season or []}}


BASIC = [
    piece(1, 'upper', 'white cotton tee', ['summer']),
    piece(2, 'lower', 'blue denim jeans', ['all']),
    piece(3, 'shoes', 'white sneakers'),
    piece(4, 'upper', 'grey wool coat', ['winter']),
]


# --- rules ---------------------------------------------------------------------------
@pytest.mark.parametrize('temp,climate,band', [
    (32, None, 'hot'), (27, None, 'hot'), (22, None, 'warm'), (12, None, 'cool'), (3, None, 'cold'),
    (None, 'hot', 'hot'), (None, 'mild', 'warm'), (None, 'cold', 'cold'), (None, 'mixed', 'cool'),
    (None, None, 'warm'),
])
def test_band_for(temp, climate, band):
    assert d.band_for(temp, climate) == band


def test_readiness_names_what_is_missing():
    assert d.readiness([]) == (False, ['top', 'bottom'])
    assert d.readiness([piece(1, 'upper'), piece(2, 'shoes'), piece(3, 'shoes')]) == (False, ['bottom'])
    assert d.readiness([piece(1, 'full'), piece(2, 'shoes')]) == (False, [])  # too few pieces
    assert d.readiness([piece(1, 'full'), piece(2, 'shoes'), piece(3, 'accessories')]) == (True, [])


def test_pick_is_deterministic_for_a_seed():
    first = d.pick_outfit(BASIC, 'warm', seed='alice:2026-05-10:0')
    again = d.pick_outfit(BASIC, 'warm', seed='alice:2026-05-10:0')

    assert first == again
    assert [item['slot'] for item in first] == ['top', 'bottom', 'shoes']


def test_hot_day_never_uses_a_coat_as_the_top():
    for n in range(20):
        outfit = d.pick_outfit(BASIC, 'hot', seed=f's{n}')
        assert {'slot': 'top', 'id': 1} in outfit
        assert not any(item['slot'] == 'layer' for item in outfit)


def test_cold_day_adds_a_layer():
    outfit = d.pick_outfit(BASIC, 'cold', seed='x')

    assert {'slot': 'layer', 'id': 4} in outfit
    assert {'slot': 'top', 'id': 1} in outfit


def test_not_ready_wardrobe_gives_nothing():
    assert d.pick_outfit([piece(1, 'upper'), piece(2, 'shoes'), piece(3, 'shoes')], 'warm', seed='x') == []


def test_note_mentions_weather_and_archetype():
    note = d.make_note('cool', 14.4, 'rain', 'Minimal Modernist')

    assert note.startswith('14°C and rainy: a light layer')
    assert 'Minimal Modernist' in note
    assert note.endswith('Grab an umbrella!')
    assert d.make_note('hot').startswith('A hot day: keep it light')


# --- endpoints -----------------------------------------------------------------------
def add(db, username, position, description, season=None, n=[0]):
    n[0] += 1
    upload_id = db.create_upload(username, f'https://res.cloudinary.com/demo/image/upload/{username}{n[0]}.jpg',
                                 position=position)
    db.query("UPDATE uploads SET gemini_metadata = %s WHERE id = %s",
             (json.dumps({'description': description, 'season': season or []}), upload_id))
    return upload_id


@pytest.fixture
def closet(db, alice):
    return {
        'tee': add(db, 'alice', 'upper', 'white tee', ['summer']),
        'shirt': add(db, 'alice', 'upper', 'linen shirt', ['summer']),
        'jeans': add(db, 'alice', 'lower', 'jeans', ['all']),
        'chinos': add(db, 'alice', 'lower', 'chinos', ['all']),
        'sneakers': add(db, 'alice', 'shoes', 'sneakers'),
        'boots': add(db, 'alice', 'shoes', 'boots', ['winter']),
    }


def daily(client, user, **body):
    return client.post('/outfits/daily', headers=user.headers, json=body)


def test_small_wardrobe_is_not_ready(client, db, alice):
    add(db, 'alice', 'upper', 'tee')

    data = daily(client, alice).get_json()

    assert data['ready'] is False
    assert data['missing'] == ['bottom']
    assert data['wardrobe_count'] == 1
    assert data['needed'] == 3


def test_daily_outfit_is_stable_within_the_day(client, alice, closet):
    first = daily(client, alice, temp_c=24, condition='clear').get_json()
    second = daily(client, alice).get_json()

    assert first['ready'] is True
    assert [i['slot'] for i in first['items']] == ['top', 'bottom', 'shoes']
    assert first['items'] == second['items']
    assert first['weather'] == {'temp_c': 24.0, 'condition': 'clear', 'band': 'warm'}
    assert first['note'].startswith('24°C and clear skies')
    assert first['shuffles_left'] == 3
    assert first['worn'] is False


def test_shuffle_changes_the_pick_and_is_limited(client, alice, closet):
    original = daily(client, alice, temp_c=24).get_json()['items']

    picks = []
    for left in (2, 1, 0):
        data = daily(client, alice, temp_c=24, shuffle=True).get_json()
        assert data['shuffles_left'] == left
        picks.append(data['items'])

    assert picks[0] != original
    blocked = daily(client, alice, temp_c=24, shuffle=True)
    assert blocked.status_code == 400
    assert blocked.get_json()['shuffles_left'] == 0
    assert daily(client, alice).get_json()['items'] == picks[-1]


def test_wearing_awards_xp_once_and_stops_shuffles(client, alice, closet):
    daily(client, alice)

    first = client.post('/outfits/daily/wear', headers=alice.headers).get_json()
    second = client.post('/outfits/daily/wear', headers=alice.headers).get_json()

    assert {'type': 'xp', 'xp': 15, 'label': 'Outfit worn'} in first['awards']
    assert second['awards'] == []
    assert daily(client, alice).get_json()['worn'] is True
    assert daily(client, alice, shuffle=True).status_code == 400


def test_wear_without_a_pick_is_404(client, alice):
    assert client.post('/outfits/daily/wear', headers=alice.headers).status_code == 404


def test_deleted_piece_triggers_a_new_pick(client, alice, closet):
    items = daily(client, alice).get_json()['items']
    gone = items[0]['upload_id']
    client.post('/delete_upload', headers=alice.headers, json={'upload_id': gone})

    again = daily(client, alice).get_json()

    assert again['ready'] is True
    assert gone not in [i['upload_id'] for i in again['items']]
    assert len(again['items']) == 3


def test_climate_answer_is_the_fallback(client, alice, closet):
    client.post('/profile/quiz', headers=alice.headers, json={'answers': {'climate': 'cold'}, 'complete': False})

    data = daily(client, alice).get_json()

    assert data['weather'] == {'temp_c': None, 'condition': None, 'band': 'cold'}
    assert data['note'].startswith('A cold day')


def test_live_weather_arriving_later_updates_the_pick_without_a_shuffle(client, alice, closet):
    daily(client, alice)

    data = daily(client, alice, temp_c=2, condition='snow').get_json()
    same = daily(client, alice, temp_c=30).get_json()

    assert data['weather']['band'] == 'cold'
    assert data['shuffles_left'] == 3
    assert same['weather']['band'] == 'cold'  # weather is fixed once known


@pytest.mark.parametrize('body', [
    {'temp_c': 'warm'}, {'temp_c': 99}, {'temp_c': True}, {'condition': 'volcanic'},
])
def test_invalid_weather_is_400(client, alice, closet, body):
    assert daily(client, alice, **body).status_code == 400


def test_daily_outfit_is_per_user(client, db, alice, bob, closet):
    daily(client, alice)

    data = daily(client, bob).get_json()

    assert data['ready'] is False
    assert data['wardrobe_count'] == 0


def test_daily_requires_auth(client):
    assert client.post('/outfits/daily', json={}).status_code == 401
