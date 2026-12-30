import http.client, json, os, secrets, sys, threading, time
from http.server import BaseHTTPRequestHandler
from urllib.parse import urlparse

sys.path.insert(0, os.path.dirname(__file__))
import _logic as game

URL = os.environ.get("KV_REST_API_URL") or os.environ.get("UPSTASH_REDIS_REST_URL")
TOKEN = os.environ.get("KV_REST_API_TOKEN") or os.environ.get("UPSTASH_REDIS_REST_TOKEN")
mutex, conn = threading.Lock(), None


def redis(*cmd):
    """เรียก Upstash Redis ผ่าน REST โดยใช้การเชื่อมต่อเดิมซ้ำ"""
    global conn
    for attempt in (1, 2):
        try:
            if conn is None:
                conn = http.client.HTTPSConnection(urlparse(URL).netloc, timeout=5)
            conn.request("POST", "/", json.dumps(cmd), {"Authorization": "Bearer " + TOKEN})
            reply = json.loads(conn.getresponse().read())
            if "error" in reply:
                raise RuntimeError(reply["error"])
            return reply["result"]
        except (OSError, http.client.HTTPException):
            conn = None
            if attempt == 2:
                raise


def run(data):
    path, room = str(data.pop("path", "")), str(data.pop("room", "main"))[:20]
    key, lock, mine = "lt:" + room, "lt:lock:" + room, secrets.token_hex(8)
    with mutex:
        for _ in range(40):
            if redis("SET", lock, mine, "NX", "PX", 3000):
                break
            time.sleep(0.05)
        else:
            raise RuntimeError("ห้องไม่ว่าง ลองใหม่")
        try:
            raw = redis("GET", key)
            st = json.loads(raw) if raw else {}
            game.players = st.get("players", {})
            game.playing, game.paused = st.get("playing", False), st.get("paused", False)
            game.map_on = st.get("map_on", False)
            game.score[:] = st.get("score", [0, 0])
            result = game.handle(path, data)
            redis("SET", key, json.dumps(dict(players=game.players, playing=game.playing, paused=game.paused,
                                              map_on=game.map_on, score=game.score)), "EX", 3600)
            return result
        finally:
            redis("EVAL", "if redis.call('get',KEYS[1])==ARGV[1] then return redis.call('del',KEYS[1]) end return 0",
                  1, lock, mine)


class handler(BaseHTTPRequestHandler):
    def reply(self, code, obj):
        body = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        if not (URL and TOKEN):
            return self.reply(200, {"error": "ยังไม่ได้เชื่อม Redis (ดู README) แล้ว Redeploy"})
        try:
            n = int(self.headers.get("Content-Length", 0))
            if not 0 <= n <= 2000:
                raise ValueError
            self.reply(200, run(json.loads(self.rfile.read(n))))
        except (ValueError, AttributeError, TypeError, KeyError):
            self.reply(400, {"error": "คำขอไม่ถูกต้อง"})
        except Exception as e:
            print("error:", repr(e))
            self.reply(500, {"error": "เซิร์ฟเวอร์ผิดพลาด"})
