"""Lookbook outfits: create, list, edit, delete, wear, ownership."""
import pytest


@pytest.fixture
def wardrobe(db, alice):
    """Three of Alice's pieces: top, bottom, shoes."""
    return {
        'top': db.create_upload('alice', 'https://res.cloudinary.com/demo/image/upload/top.jpg', position='upper'),
        'bottom': db.create_upload('alice', 'https://res.cloudinary.com/demo/image/upload/jeans.jpg', position='lower'),
        'shoes': db.create_upload('alice', 'https://res.cloudinary.com/demo/image/upload/kicks.jpg', position='shoes'),
    }


def create(client, user, **body):
    return client.post('/outfits', headers=user.headers, json=body)


def test_create_and_list_an_outfit(client, alice, wardrobe):
    res = create(client, alice, name='  Campus Monday ', occasion='campus', items=wardrobe)

    assert res.status_code == 201
    outfit = res.get_json()['outfit']
    assert outfit['name'] == 'Campus Monday'
    assert outfit['occasion'] == 'campus'
    assert [item['slot'] for item in outfit['items']] == ['top', 'bottom', 'shoes']
    assert outfit['items'][0]['image_url'].endswith('top.jpg')
    assert outfit['wear_count'] == 0

    listed = client.get('/outfits', headers=alice.headers).get_json()
    assert [o['id'] for o in listed['outfits']] == [outfit['id']]
    assert listed['calendar'] == []
    assert listed['slots'][0] == 'top'


def test_saving_an_outfit_awards_xp(client, alice, wardrobe):
    awards = create(client, alice, items=wardrobe).get_json()['awards']

    assert {'type': 'xp', 'xp': 20, 'label': 'Outfit saved'} in awards


def test_name_defaults_and_occasion_is_optional(client, alice, wardrobe):
    outfit = create(client, alice, items={'top': wardrobe['top']}).get_json()['outfit']

    assert outfit['name'] == 'My outfit'
    assert outfit['occasion'] is None


@pytest.mark.parametrize('body,message', [
    ({'items': {}}, 'Add at least one piece'),
    ({'items': {'hat': 1}}, 'Unknown slot'),
    ({'items': {'top': 'abc'}}, 'must be a piece id'),
    ({'items': {'top': 1}, 'occasion': 'moon_landing'}, 'occasion'),
    ({'items': {'top': 1}, 'name': 'x' * 101}, 'at most 100'),
    ({'items': {'top': 1}, 'name': 5}, 'must be a string'),
])
def test_invalid_outfits_are_400(client, alice, wardrobe, body, message):
    res = create(client, alice, **body)

    assert res.status_code == 400
    assert message in res.get_json()['error']


def test_same_piece_twice_is_400(client, alice, wardrobe):
    res = create(client, alice, items={'top': wardrobe['top'], 'layer': wardrobe['top']})

    assert res.status_code == 400


def test_cannot_use_another_users_piece(client, db, alice, bob, wardrobe):
    bobs = db.create_upload('bob', 'https://res.cloudinary.com/demo/image/upload/bob.jpg')

    res = create(client, alice, items={'top': bobs})

    assert res.status_code == 400
    assert db.query('SELECT count(*) FROM outfits')[0][0] == 0


def test_outfits_are_private(client, alice, bob, wardrobe):
    outfit_id = create(client, alice, items=wardrobe).get_json()['outfit']['id']

    assert client.get('/outfits', headers=bob.headers).get_json()['outfits'] == []
    assert client.patch(f'/outfits/{outfit_id}', headers=bob.headers, json={'name': 'mine'}).status_code == 404
    assert client.delete(f'/outfits/{outfit_id}', headers=bob.headers).status_code == 404
    assert client.post(f'/outfits/{outfit_id}/wear', headers=bob.headers).status_code == 404
    assert client.get('/outfits', headers=alice.headers).get_json()['outfits'][0]['name'] == 'My outfit'


def test_outfit_endpoints_require_auth(client):
    assert client.get('/outfits').status_code == 401
    assert client.post('/outfits', json={}).status_code == 401
    assert client.delete('/outfits/1').status_code == 401


def test_patch_renames_and_replaces_items(client, alice, wardrobe):
    outfit_id = create(client, alice, items=wardrobe).get_json()['outfit']['id']

    res = client.patch(f'/outfits/{outfit_id}', headers=alice.headers,
                       json={'name': 'Gym day', 'occasion': 'gym', 'items': {'shoes': wardrobe['shoes']}})

    assert res.status_code == 200
    outfit = res.get_json()['outfit']
    assert outfit['name'] == 'Gym day'
    assert outfit['occasion'] == 'gym'
    assert [item['slot'] for item in outfit['items']] == ['shoes']


def test_patch_with_bad_items_changes_nothing(client, alice, wardrobe):
    outfit_id = create(client, alice, name='Keep', items=wardrobe).get_json()['outfit']['id']

    res = client.patch(f'/outfits/{outfit_id}', headers=alice.headers,
                       json={'name': 'Changed', 'items': {'top': 999999}})

    assert res.status_code == 400
    outfit = client.get('/outfits', headers=alice.headers).get_json()['outfits'][0]
    assert outfit['name'] == 'Keep'
    assert len(outfit['items']) == 3


def test_delete_outfit(client, alice, wardrobe):
    outfit_id = create(client, alice, items=wardrobe).get_json()['outfit']['id']

    assert client.delete(f'/outfits/{outfit_id}', headers=alice.headers).status_code == 200
    assert client.get('/outfits', headers=alice.headers).get_json()['outfits'] == []
    assert client.delete(f'/outfits/{outfit_id}', headers=alice.headers).status_code == 404


def test_wear_once_per_day(client, alice, wardrobe):
    outfit_id = create(client, alice, items=wardrobe).get_json()['outfit']['id']

    first = client.post(f'/outfits/{outfit_id}/wear', headers=alice.headers).get_json()
    second = client.post(f'/outfits/{outfit_id}/wear', headers=alice.headers).get_json()

    assert first['already_logged'] is False
    assert {'type': 'xp', 'xp': 15, 'label': 'Outfit worn'} in first['awards']
    assert first['outfit']['worn_today'] is True
    assert first['outfit']['wear_count'] == 1
    assert second['already_logged'] is True
    assert second['awards'] == []

    listed = client.get('/outfits', headers=alice.headers).get_json()
    assert listed['calendar'] == [{'date': first['worn_on'], 'outfit_id': outfit_id}]


def test_deleting_a_piece_removes_it_from_outfits(client, alice, wardrobe):
    outfit_id = create(client, alice, items=wardrobe).get_json()['outfit']['id']

    client.post('/delete_upload', headers=alice.headers, json={'upload_id': wardrobe['top']})

    outfit = client.get('/outfits', headers=alice.headers).get_json()['outfits'][0]
    assert outfit['id'] == outfit_id
    assert [item['slot'] for item in outfit['items']] == ['bottom', 'shoes']


def test_lookbook_lover_badge_after_five_outfits(client, alice, wardrobe):
    badges = []
    for n in range(5):
        awards = create(client, alice, name=f'Look {n}', items={'top': wardrobe['top']}).get_json()['awards']
        badges += [a['badge'] for a in awards if a['type'] == 'badge']

    assert badges.count('lookbook_lover') == 1
    assert badges[-1] == 'lookbook_lover'
