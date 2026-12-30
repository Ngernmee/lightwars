import json, math, secrets, threading, time

PORT = 8443
MAX_PLAYERS, MAG, RELOAD, RESPAWN, COOLDOWN = 4, 17, 1.8, 3.0, 0.18
GUNS = {"glock": (34, 17, 1.8, 0.18), "ak": (25, 30, 2.2, 0.1),
        "awp": (100, 5, 2.6, 1.2), "shotgun": (60, 8, 2.2, 0.8), "draco": (22, 30, 2.2, 0.09)}
MAX_HP, RANGE = 300, 150  # เลือดสูงสุด, ระยะยิง (เมตร)
players, lock, playing = {}, threading.Lock(), False
paused = False
map_on = False

def map_file():
    return "map.glb"  # อยู่ใน public/



def set_sensors(me, data, now):
    pos, hdg = data.get("pos"), data.get("hdg")
    ok = (isinstance(pos, list) and len(pos) == 3
          and all(isinstance(v, (int, float)) and math.isfinite(v) for v in pos))
    me["pos"], me["pos_at"] = (pos, now) if ok else (None, 0)
    me["onman"] = data.get("onman") is True
    p3 = data.get("p3")
    me["p3"] = p3 if (isinstance(p3, list) and len(p3) == 4
                      and all(isinstance(v, (int, float)) and math.isfinite(v) for v in p3)) else None
    me["target"] = data.get("target")
    me["hdg"] = hdg if isinstance(hdg, (int, float)) and math.isfinite(hdg) else None

def sharing(p, now):
    return bool(p.get("pos")) and now - p["pos_at"] < 5

def bearing(a, b):
    """ระยะ (เมตร) และทิศ (องศาจากเหนือ) จากจุด a ไป b"""
    north = (b[0] - a[0]) * 111320
    east = (b[1] - a[1]) * 111320 * math.cos(math.radians(a[0]))
    return math.hypot(north, east), math.degrees(math.atan2(east, north)) % 360

def foes(me, now):
    """ศัตรูที่แชร์ตำแหน่งอยู่: (มุมที่ต้องหันเพิ่ม, ระยะ, ผู้เล่น)"""
    if not sharing(me, now):
        return
    for p in players.values():
        if p["team"] != me["team"] and not p["dead_until"] and sharing(p, now):
            dist, direction = bearing(me["pos"], p["pos"])
            if dist <= RANGE:
                turn = 0 if me.get("hdg") is None else (direction - me["hdg"] + 180) % 360 - 180
                yield turn, dist, p

def aim(me, now):
    if map_on:  # โหมดแมพ: เครื่องผู้ยิงเช็กเป้าและกำแพงมาให้
        for p in players.values():
            if p["id"] == me.get("target") and p["team"] != me["team"] and not p["dead_until"]:
                d = math.dist(me["p3"][:3], p["p3"][:3]) if me.get("p3") and p.get("p3") else None
                return 0, d, p
        return None
    if not me.get("onman"):  # กล้องต้องเห็นคนถือมือถือตรงกากบาท
        return None
    located = [(abs(t), d, p) for t, d, p in foes(me, now)]
    if located:
        return min(located, key=lambda f: f[0])
    return next(((0, None, p) for p in players.values()
                 if p["team"] != me["team"] and not p["dead_until"]), None)

def damage(me, dmg, now):
    found = aim(me, now)
    if not found:
        return {"hit": None}
    p = found[2]
    dealt = min(dmg, p["hp"])
    p["hp"] -= dealt
    result = {"hit": None, "dmg": dealt, "to": p["name"], "left": p["hp"]}
    if p["hp"] <= 0:
        p.update(dead_until=now + RESPAWN, by=me["name"])
        p["deaths"] += 1
        me["kills"] += 1
        score[me["team"]] += 1
        result["hit"] = p["name"]
    return result

score = [0, 0]

def handle(path, data):
    global playing, paused, map_on
    now = time.time()
    with lock:
        for t in [t for t, p in players.items() if now - p["seen"] > 30]:
            del players[t]
        if len(players) < 2:
            playing = paused = False
        if path == "/join":
            tok = data.get("token")
            if tok in players:
                players[tok]["seen"] = now
                return {"token": tok, "id": players[tok]["id"]}
            if len(players) >= MAX_PLAYERS:
                return {"error": "ห้องเต็ม"}
            token, pid = secrets.token_hex(8), secrets.token_hex(3)
            base = str(data.get("name", ""))[:12] or "ผู้เล่น"
            names, name, n = {p["name"] for p in players.values()}, base, 2
            while name in names:
                name, n = f"{base}{n}", n + 1
            used = {p["color"] for p in players.values()}
            color = next(c for c in ("red", "green", "blue", "pink") if c not in used)
            team = int(sum(p["team"] == 0 for p in players.values()) > sum(p["team"] == 1 for p in players.values()))
            players[token] = dict(team=team, gun="glock", color=color, hp=MAX_HP, id=pid, name=name, ammo=17, kills=0, deaths=0, dead_until=0,
                                  reload_at=0, last=0, seen=now, by="")
            print("เข้าร่วม:", name)
            return {"token": token, "id": pid}
        me = players.get(data.get("token"))
        if not me:
            return {"error": "rejoin"}
        me["seen"] = now
        set_sensors(me, data, now)
        for p in players.values():
            if p["reload_at"] and now >= p["reload_at"]:
                p.update(ammo=GUNS[p["gun"]][1], reload_at=0)
            if p["dead_until"] and now >= p["dead_until"]:
                p.update(hp=MAX_HP, ammo=GUNS[p["gun"]][1], dead_until=0, reload_at=0)
        ids = {p["id"] for p in players.values()}
        ready = lambda p: len(ids) > 1
        can_start = {p["team"] for p in players.values()} == {0, 1}
        if path == "/calibrate":
            near = min(foes(me, now), key=lambda f: abs(f[0]), default=None)
            return {"turn": near[0], "name": near[2]["name"]} if near else {}
        if path == "/leave":
            del players[data["token"]]
            return {}
        if path == "/pause":
            paused = playing and data.get("on") is True
            return {}
        if paused and path in ("/fire", "/nade", "/boom"):
            return {"shot": False, "ok": False, "hit": None}
        if path == "/vote":
            if not playing:
                me["vote"] = data.get("v") is True
            return {}
        if map_file() and any(p.get("vote") is None for p in players.values()):
            can_start = False
        yes = sum(p.get("vote") is True for p in players.values())
        no = sum(p.get("vote") is False for p in players.values())
        if path == "/start":
            if can_start and not playing:
                map_on = bool(map_file()) and yes > no
            if can_start and not playing:
                playing = True
                score[:] = [0, 0]
                for p in players.values():
                    p.update(hp=MAX_HP, ammo=GUNS[p["gun"]][1], kills=0, deaths=0, dead_until=0, reload_at=0)
            return {}
        if path == "/gun":
            if not playing and data.get("gun") in GUNS:
                me["gun"] = data["gun"]
                me["ammo"] = GUNS[me["gun"]][1]
            return {}
        if path == "/reload":
            if not me["reload_at"] and me["ammo"] < GUNS[me["gun"]][1]:
                me["reload_at"] = now + GUNS[me["gun"]][2]
            return {}
        if path == "/fire":
            if (not playing or me["dead_until"] or me["reload_at"] or me["ammo"] <= 0
                    or now - me["last"] < GUNS[me["gun"]][3] - 0.04):
                return {"shot": False}
            me["ammo"] -= 1
            me["last"] = now
            if me["ammo"] == 0:
                me["reload_at"] = now + GUNS[me["gun"]][2]
            return {"shot": True, **damage(me, GUNS[me["gun"]][0], now)}
        if path == "/nade":
            if not playing or me["dead_until"] or now < me.get("nade_next", 0):
                return {"ok": False}
            me.update(nade_next=now + 8, boom=now)
            return {"ok": True}
        if path == "/boom":
            thrown = me.pop("boom", 0)
            if playing and 1 <= now - thrown <= 4:
                return damage(me, 70, now)
            return {"hit": None}
        dead = lambda p: max(0, int(p["dead_until"] - now) + 1) if p["dead_until"] else 0
        found = aim(me, now) if playing and not me["dead_until"] else None
        return {
            "aim": found and dict(id=found[2]["id"], name=found[2]["name"], hp=found[2]["hp"], dist=None if found[1] is None else round(found[1])),
            "playing": playing, "paused": paused, "map": map_on, "has_map": bool(map_file()), "votes": [yes, no], "score": score,
            "can_start": can_start,
            "me": dict(vote=me.get("vote"), team=me["team"], nade=max(0, int(me.get("nade_next", 0) - now + 0.9)), gun=me["gun"], color=me["color"], name=me["name"], hp=me["hp"], kills=me["kills"], ammo=me["ammo"], reloading=bool(me["reload_at"]),
                       dead=dead(me), by=me["by"]),
            "players": [dict(team=p["team"], color=p["color"], hp=p["hp"], id=p["id"], name=p["name"], kills=p["kills"], deaths=p["deaths"],
                             dead=dead(p), ready=ready(p), sharing=sharing(p, now), p3=p.get("p3")) for p in players.values()],
        }

