from db.crud import (
    delete_group,
    get_or_create_group,
    init_db,
    list_groups,
    remove_group_member,
)
from db.models import People
from db.crud import insert_people


def test_group_add_remove_delete():
    session = init_db("sqlite:///:memory:")()
    a = People(name="A", diet_pref="veg", drinks_alcohol=False)
    b = People(name="B", diet_pref="veg", drinks_alcohol=False)
    insert_people(session, a, quiet=True)
    insert_people(session, b, quiet=True)
    gid = "999"
    get_or_create_group(session, "Trip", [a.id], guild_id=gid)
    get_or_create_group(session, "Trip", [b.id], guild_id=gid)
    names = list_groups(session, guild_id=gid)[0]["member_names"]
    assert set(names) == {"A", "B"}
    remove_group_member(session, "Trip", a.id, guild_id=gid)
    assert list_groups(session, guild_id=gid)[0]["member_names"] == ["B"]
    delete_group(session, "Trip", guild_id=gid)
    assert list_groups(session, guild_id=gid) == []
    session.close()