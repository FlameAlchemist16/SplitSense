from db.crud import (
    compute_nets,
    init_db,
    insert_bill,
    insert_people,
    insert_settlement,
    insert_splits,
)
from db.models import People


def test_compute_nets_scoped_to_guild_channel_excludes_global_people():
    session = init_db("sqlite:///:memory:")()
    dummy = People(name="user1", diet_pref="veg", drinks_alcohol=False)
    real = People(name="Mridul", diet_pref="veg", drinks_alcohol=False)
    friend = People(name="Alex", diet_pref="veg", drinks_alcohol=False)
    insert_people(session, dummy, quiet=True)
    insert_people(session, real, quiet=True)
    insert_people(session, friend, quiet=True)

    insert_bill(
        session,
        image_url="cli.jpg",
        total=100.0,
        paid_by_id=dummy.id,
        raw_json="{}",
    )
    insert_splits(
        session,
        1,
        [
            {"id": dummy.id, "amount_owed": 50.0},
            {"id": real.id, "amount_owed": 50.0},
        ],
    )

    bill2 = insert_bill(
        session,
        image_url="discord.jpg",
        total=200.0,
        paid_by_id=real.id,
        raw_json="{}",
        guild_id="guildA",
        channel_id="chan1",
    )
    insert_splits(
        session,
        bill2.id,
        [
            {"id": real.id, "amount_owed": 120.0},
            {"id": friend.id, "amount_owed": 80.0},
        ],
    )

    global_nets = {r["name"] for r in compute_nets(session)}
    assert global_nets == {"user1", "Mridul", "Alex"}

    channel_nets = {r["name"]: r["net"] for r in compute_nets(session, guild_id="guildA", channel_id="chan1")}
    assert set(channel_nets) == {"Mridul", "Alex"}
    assert "user1" not in channel_nets

    insert_settlement(
        session,
        friend.id,
        real.id,
        80.0,
        guild_id="guildA",
        channel_id="chan1",
    )
    channel_nets = {r["name"]: r["net"] for r in compute_nets(session, guild_id="guildA", channel_id="chan1")}
    assert channel_nets["Mridul"] == 0.0
    assert channel_nets["Alex"] == 0.0
    session.close()